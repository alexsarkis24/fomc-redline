"""Glue: statements -> sentences -> diff -> LLM judgements -> net score and yield move."""
from datetime import datetime

import pandas as pd

from src.diff import diff_sentences
from src.fetch import get_dgs2_csv, get_statement_html, list_meetings
from src.llm import LLMAuthError, score_edits
from src.market import load_yields, move_since_previous_meeting, statement_day_move
from src.parse import statement_sentences

# December 2021 is the baseline, so the first scored meeting is January 2022
# (which covers the whole 2022-23 hiking cycle).
FIRST_MEETING = "20211215"


def pretty_date(date):
    return datetime.strptime(date, "%Y%m%d").strftime("%d %b %Y")


def meeting_pairs(refresh=False):
    """[(meeting, previous meeting), ...], newest first."""
    dates = [d for d in list_meetings(refresh) if d >= FIRST_MEETING]
    return [(dates[i], dates[i - 1]) for i in range(len(dates) - 1, 0, -1)]


def net_score(edits):
    """Sum of the edit scores. None unless every edit has been scored.

    Each edit is already scored as a change (a removed hawkish sentence scores
    negative), so the net is a plain sum.
    """
    if any(edit.get("judgement") is None for edit in edits):
        return None
    return sum(edit["judgement"]["score"] for edit in edits)


def analyze_meeting(date, previous, api_key, allow_llm=True, yields=None):
    old = statement_sentences(get_statement_html(previous))
    new = statement_sentences(get_statement_html(date))
    rows = diff_sentences(old, new)
    edits = [row for row in rows if row["kind"] != "same"]

    llm_error, auth_failed = None, False
    try:
        judgements = score_edits(edits, pretty_date(date), old, new, api_key, allow_llm)
    except LLMAuthError as error:  # bad key or no credit: the caller should stop calling
        judgements, llm_error, auth_failed = None, str(error), True
    except RuntimeError as error:  # network or server problem for this meeting only
        judgements, llm_error = None, str(error)
    for i, edit in enumerate(edits):
        edit["judgement"] = judgements[i] if judgements else None

    if yields is None:
        yields = load_yields(get_dgs2_csv())
    return {
        "date": date,
        "previous": previous,
        "rows": rows,
        "edits": edits,
        "net_score": net_score(edits),
        "move_bp": statement_day_move(yields, date),
        "llm_error": llm_error,
        "auth_failed": auth_failed,
    }


def build_timeline(api_key, allow_llm=False, refresh=False):
    """One row per meeting. By default uses cached judgements only (no API calls).

    Stops calling the API after the first auth or billing error, but keeps going
    with cached meetings.
    """
    yields = load_yields(get_dgs2_csv(refresh))
    records = []
    for date, previous in meeting_pairs(refresh):
        result = analyze_meeting(date, previous, api_key, allow_llm, yields)
        if result["auth_failed"]:
            allow_llm = False
        day = pd.Timestamp(date)
        records.append({
            "date": day,
            "meeting": pretty_date(date),
            "net_score": result["net_score"],
            "edits": len(result["edits"]),
            "move_bp": result["move_bp"],
            "move_since_last_bp": move_since_previous_meeting(yields, previous, date),
            "yield_close": yields.get(day),
        })
    return pd.DataFrame(records).sort_values("date").reset_index(drop=True)


def meeting_memo(result):
    """A short Markdown memo for one meeting, for download."""
    move = result["move_bp"]
    net = result["net_score"]
    lines = [
        f"# FOMC statement of {pretty_date(result['date'])}",
        f"Compared with {pretty_date(result['previous'])}.",
        "",
        f"- Net wording score: {net if net is not None else 'not scored'} (positive = hawkish)",
        f"- 2-year Treasury yield on statement day: {f'{move:+.1f} bp' if move is not None else 'n/a'}",
        f"- Changed sentences: {len(result['edits'])}",
        "",
        "## Changes",
        "",
    ]
    for edit in result["edits"]:
        judgement = edit.get("judgement")
        if judgement:
            lines.append(f"**{edit['kind'].capitalize()}, {judgement['stance']} ({judgement['score']:+d}), "
                         f"{judgement['topic']}.** {judgement['explanation']}")
        else:
            lines.append(f"**{edit['kind'].capitalize()}, not scored.**")
        if edit["old"]:
            lines.append(f"> Before: {edit['old']}")
        if edit["new"]:
            lines.append(f"> After: {edit['new']}")
        if judgement and judgement["problems"]:
            lines.append(f"Checks: {'; '.join(judgement['problems'])}")
        lines.append("")
    lines.append("Scores by Mistral (mistral-small-latest). Daily yield data also reflects the press "
                 "conference and any other news that day.")
    return "\n".join(lines)
