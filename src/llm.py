"""Ask Mistral to judge each changed sentence, then check and clean its answer.

The LLM only judges. It never sees whole statements, only the sentences that changed
(one call per meeting), and everything it returns is validated in Python before we use it.
"""
import hashlib
import json
import time
from pathlib import Path

import requests

API_URL = "https://api.mistral.ai/v1/chat/completions"
MODEL = "mistral-small-latest"
CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "llm_cache"

TOPICS = ["inflation", "labor", "growth", "policy path", "balance sheet", "risks", "other"]

SYSTEM_PROMPT = """You are a rates strategist reading changes to Federal Reserve FOMC policy statements.
You are shown the EDITS between a statement and the previous one: sentences that were added,
removed, or reworded. Unchanged sentences are not shown. Judge what each edit signals about
the future path of US monetary policy.

Read all the edits first. A message removed in one place often reappears reworded in another.
If a removed sentence's message is carried into another edit, score the removal 0 and judge
the message where it now appears, so nothing is counted twice. Two examples:
- "expects it will soon be appropriate to raise rates" is REMOVED and the same statement
  delivers the hike: the removal scores 0, the hike scores +2.
- "there has been further progress on inflation" is REMOVED and a REWORDED sentence now says
  "inflation has made further progress": the removal scores 0, the reworded sentence -1.

Score the EDIT, not the sentence on its own:
- ADDED: what does adding it signal?
- REMOVED: what does dropping it signal? (Dropping hawkish language is dovish, and vice versa.)
- REWORDED: what does the shift from OLD to NEW wording signal?

Scoring rubric (positive = hawkish = tighter policy or higher rates ahead):
+2 strongly hawkish: delivers or signals tightening (a rate hike, a larger hike, more hikes
   ahead, faster balance sheet runoff), or clearly stronger concern that inflation is too high.
+1 mildly hawkish: firmer view of growth, jobs or inflation pressure, less confidence that
   inflation is falling, or more cautious language about future cuts.
 0 neutral: editorial or procedural wording, date or vote updates, restating the mandate,
   or changes with no clear policy implication.
-1 mildly dovish: softer view of growth or jobs, more confidence that inflation is falling,
   or more openness to easing.
-2 strongly dovish: delivers or signals easing (a rate cut, a larger cut, ending hikes,
   slowing or stopping balance sheet runoff), or clearly stronger concern about weakness.

Topic is one of: inflation, labor, growth, policy path, balance sheet, risks, other.

Reply with a JSON object only, with one judgement per edit, in this shape:
{"judgements": [
  {"id": the edit number,
   "stance": "hawkish" | "dovish" | "neutral",
   "score": integer from -2 to 2,
   "topic": one of the topics above,
   "explanation": one short sentence on why the wording matters for rates,
   "quote": the sentence you are judging, copied exactly (the NEW sentence for a
            reworded edit, the REMOVED sentence for a removal)}
]}"""


class LLMAuthError(RuntimeError):
    """Key missing, rejected (401) or out of credit (402). No point calling again."""


def build_prompt(edits, meeting_date):
    """The user message for one meeting: its numbered edits, and nothing else."""
    lines = [f"FOMC statement of {meeting_date}, compared with the previous statement.", ""]
    for number, edit in enumerate(edits, start=1):
        if edit["kind"] == "added":
            lines.append(f"Edit {number} (ADDED):\n{edit['new']}")
        elif edit["kind"] == "removed":
            lines.append(f"Edit {number} (REMOVED):\n{edit['old']}")
        else:
            lines.append(f"Edit {number} (REWORDED):\nOLD: {edit['old']}\nNEW: {edit['new']}")
        lines.append("")
    return "\n".join(lines).strip()


def call_mistral(user_prompt, api_key, max_retries=4):
    """One chat completion over plain HTTP. Returns the model's reply text."""
    payload = {
        "model": MODEL,
        "temperature": 0,
        "response_format": {"type": "json_object"},  # Mistral's JSON mode
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    for attempt in range(max_retries + 1):
        try:
            response = requests.post(API_URL, json=payload, headers=headers, timeout=60)
        except requests.RequestException as error:
            if attempt == max_retries:
                raise RuntimeError(f"Could not reach Mistral: {error}") from error
            time.sleep(2 ** attempt)
            continue

        if response.status_code in (401, 402):
            raise LLMAuthError(
                f"Mistral returned {response.status_code} ({response.text[:200]}). "
                "Check MISTRAL_API_KEY in .env and that billing is enabled."
            )
        # 429 = rate limited, 5xx = server problem: wait 1, 2, 4, 8 seconds and retry.
        if (response.status_code == 429 or response.status_code >= 500) and attempt < max_retries:
            time.sleep(2 ** attempt)
            continue
        if response.status_code != 200:
            raise RuntimeError(f"Mistral returned {response.status_code}: {response.text[:200]}")
        return response.json()["choices"][0]["message"]["content"]


def cache_path(user_prompt):
    """Same model + same prompts = same file. Changing the rubric changes every key."""
    key = hashlib.sha256((MODEL + SYSTEM_PROMPT + user_prompt).encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.json"


def cached_completion(user_prompt, api_key, allow_call=True):
    """Reply text from the cache, or from Mistral if allowed. None if not available."""
    path = cache_path(user_prompt)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["reply"]
    if not allow_call:
        return None
    if not api_key:
        raise LLMAuthError("MISTRAL_API_KEY is not set. Add it to .env to score new meetings.")
    reply = call_mistral(user_prompt, api_key)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    record = {"model": MODEL, "prompt": user_prompt, "reply": reply}
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return reply


def clamp_score(value):
    """Any reply becomes an integer from -2 to 2. Unreadable values become 0."""
    try:
        score = round(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(-2, min(2, score))


def stance_from_score(score):
    if score > 0:
        return "hawkish"
    if score < 0:
        return "dovish"
    return "neutral"


def clean_judgement(item):
    """Validate one judgement from the model. Never trust the raw values."""
    problems = []
    score = clamp_score(item.get("score"))
    if score != item.get("score"):
        problems.append(f"score {item.get('score')!r} clamped to {score}")

    # The score is the source of truth; the stance must agree with its sign.
    stance = stance_from_score(score)
    if item.get("stance") != stance:
        problems.append(f"stance {item.get('stance')!r} did not match score")

    topic = item.get("topic")
    if topic not in TOPICS:
        problems.append(f"unknown topic {topic!r}")
        topic = "other"

    return {
        "score": score,
        "stance": stance,
        "topic": topic,
        "explanation": str(item.get("explanation", "")).strip()[:300],
        "quote": str(item.get("quote", "")).strip(),
        "problems": problems,
    }


def parse_reply(reply, number_of_edits):
    """One cleaned judgement per edit, in edit order. None where the model gave none."""
    try:
        data = json.loads(reply)
    except (json.JSONDecodeError, TypeError):
        return [None] * number_of_edits
    items = data.get("judgements") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [None] * number_of_edits

    judgements = [None] * number_of_edits
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("id")) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= index < number_of_edits and judgements[index] is None:
            judgements[index] = clean_judgement(item)
    return judgements


def normalise(text):
    return " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split())


def quote_in_statement(quote, statement_sentences):
    """True if the quote appears word for word in the statement."""
    quote = normalise(quote)
    return len(quote) >= 10 and quote in normalise(" ".join(statement_sentences))


def score_edits(edits, meeting_date, old_sentences, new_sentences, api_key, allow_call=True):
    """Judge all edits of one meeting in one call.

    Returns a list with one judgement (or None) per edit, or None if the meeting is not
    cached and calls are not allowed.
    """
    if not edits:
        return []
    reply = cached_completion(build_prompt(edits, meeting_date), api_key, allow_call)
    if reply is None:
        return None
    judgements = parse_reply(reply, len(edits))
    for edit, judgement in zip(edits, judgements):
        if judgement is None:
            continue
        # A removed sentence lives in the old statement; everything else in the new one.
        source = old_sentences if edit["kind"] == "removed" else new_sentences
        judgement["quote_found"] = quote_in_statement(judgement["quote"], source)
        if not judgement["quote_found"]:
            judgement["problems"].append("quote not found in statement")
    return judgements
