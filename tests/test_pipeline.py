from src.pipeline import meeting_memo, net_score


def judged(score):
    return {"kind": "added", "old": None, "new": "Text.", "judgement": {
        "score": score, "stance": "hawkish" if score > 0 else "neutral", "topic": "inflation",
        "explanation": "Why.", "quote": "Text.", "problems": [], "quote_found": True}}


def test_net_score_is_sum_of_edit_scores():
    assert net_score([judged(2), judged(-1), judged(0)]) == 1


def test_net_score_is_none_if_any_edit_unscored():
    unscored = {"kind": "removed", "old": "x", "new": None, "judgement": None}
    assert net_score([judged(2), unscored]) is None


def test_no_edits_scores_zero():
    assert net_score([]) == 0


def test_memo_lists_scores_and_sentences():
    result = {"date": "20240918", "previous": "20240731", "edits": [judged(2)], "net_score": 2, "move_bp": -3.0}
    memo = meeting_memo(result)
    assert "18 Sep 2024" in memo and "+2" in memo and "-3.0 bp" in memo and "> After: Text." in memo
