import json

import pytest

from src import llm

EDITS = [
    {"kind": "removed", "old": "The Committee expects it will soon be appropriate to raise rates.", "new": None},
    {"kind": "changed", "old": "The Committee decided to keep the target range.", "new": "The Committee decided to raise the target range."},
]
OLD = ["The Committee expects it will soon be appropriate to raise rates.", "The Committee decided to keep the target range."]
NEW = ["The Committee decided to raise the target range."]


def reply(*items):
    return json.dumps({"judgements": list(items)})


GOOD = {"id": 1, "stance": "neutral", "score": 0, "topic": "policy path", "explanation": "Carried into edit 2.",
        "quote": "The Committee expects it will soon be appropriate to raise rates."}


@pytest.mark.parametrize("raw, expected", [(1, 1), (5, 2), (-7, -2), ("2", 2), (1.6, 2), (None, 0), ("high", 0)])
def test_clamp_score(raw, expected):
    assert llm.clamp_score(raw) == expected


def test_clean_judgement_fixes_stance_topic_and_score():
    judgement = llm.clean_judgement({"stance": "mildly hawkish", "score": 3, "topic": "vibes", "explanation": "x", "quote": "y"})
    assert judgement["score"] == 2
    assert judgement["stance"] == "hawkish"
    assert judgement["topic"] == "other"
    assert len(judgement["problems"]) == 3


def test_parse_reply_orders_by_id_and_marks_missing():
    second = {**GOOD, "id": 2, "score": 2, "stance": "hawkish"}
    judgements = llm.parse_reply(reply(second, GOOD), 3)
    assert [j["score"] if j else None for j in judgements] == [0, 2, None]


@pytest.mark.parametrize("bad", ["not json", "[1, 2]", '{"answer": 1}', reply({"id": "x"}, {"id": 9})])
def test_parse_reply_handles_bad_replies(bad):
    assert llm.parse_reply(bad, 2) == [None, None]


def test_quote_check():
    assert llm.quote_in_statement("decided to raise the target range", NEW)
    assert llm.quote_in_statement("The Committee decided to raise  the target range.", NEW)  # spacing only
    assert not llm.quote_in_statement("The Committee decided to cut the target range.", NEW)
    assert not llm.quote_in_statement("", NEW)


def test_prompt_contains_only_changed_sentences():
    prompt = llm.build_prompt(EDITS, "2022-03-16")
    assert "Edit 1 (REMOVED)" in prompt and "Edit 2 (REWORDED)" in prompt
    assert prompt.count("The Committee") == 3


class FakeResponse:
    def __init__(self, status, content=""):
        self.status_code = status
        self.text = content
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


@pytest.fixture
def offline(tmp_path, monkeypatch):
    """Empty cache folder and no real sleeping."""
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)


def test_401_raises_auth_error(offline, monkeypatch):
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: FakeResponse(401, "Unauthorized"))
    with pytest.raises(llm.LLMAuthError):
        llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="bad")


def test_missing_key_raises_auth_error(offline):
    with pytest.raises(llm.LLMAuthError):
        llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="")


def test_retries_on_429_then_caches(offline, monkeypatch):
    second = {**GOOD, "id": 2, "score": 2, "stance": "hawkish", "quote": NEW[0]}
    responses = [FakeResponse(429), FakeResponse(503), FakeResponse(200, reply(GOOD, second))]
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(kwargs["json"])
        return responses.pop(0)

    monkeypatch.setattr(llm.requests, "post", fake_post)
    judgements = llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="key")
    assert [j["score"] for j in judgements] == [0, 2]
    assert all(j["quote_found"] for j in judgements)
    assert calls[0]["temperature"] == 0
    assert calls[0]["response_format"] == {"type": "json_object"}

    # Second run comes from the disk cache: no new HTTP call, no key needed.
    again = llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="", allow_call=False)
    assert [j["score"] for j in again] == [0, 2]
    assert len(calls) == 3


def test_flags_quote_not_in_statement(offline, monkeypatch):
    invented = {**GOOD, "id": 2, "score": 2, "stance": "hawkish", "quote": "The Committee raised rates sharply."}
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: FakeResponse(200, reply(GOOD, invented)))
    judgements = llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="key")
    assert judgements[1]["quote_found"] is False
    assert "quote not found in statement" in judgements[1]["problems"]


def test_not_cached_and_no_calls_allowed_returns_none(offline):
    assert llm.score_edits(EDITS, "2022-03-16", OLD, NEW, api_key="", allow_call=False) is None
