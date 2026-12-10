from src.diff import diff_sentences, word_redline

OLD = [
    "Job gains have moderated.",
    "Inflation has eased over the past year but remains somewhat elevated.",
    "The Committee decided to maintain the target range at 5-1/4 to 5-1/2 percent.",
    "The Committee does not expect it will be appropriate to reduce the target range yet.",
]
NEW = [
    "Job gains have moderated.",
    "Inflation has eased over the past year but remains elevated.",
    "The Committee decided to lower the target range to 4-3/4 to 5 percent.",
    "Uncertainty around the economic outlook has increased.",
]


def changes(rows):
    return [(r["kind"], r["old"], r["new"]) for r in rows if r["kind"] != "same"]


def test_identical_statements_have_no_changes():
    assert changes(diff_sentences(OLD, OLD)) == []


def test_reworded_added_and_removed_sentences():
    rows = diff_sentences(OLD, NEW)
    assert rows[0]["kind"] == "same"
    assert changes(rows) == [
        ("removed", OLD[3], None),
        ("changed", OLD[1], NEW[1]),
        ("changed", OLD[2], NEW[2]),
        ("added", None, NEW[3]),
    ]


def test_pure_insert_and_delete():
    assert changes(diff_sentences(["A b c."], ["A b c.", "New text here."])) == [("added", None, "New text here.")]
    assert changes(diff_sentences(["A b c.", "Old text here."], ["A b c."])) == [("removed", "Old text here.", None)]


def test_word_redline_marks_only_changed_words():
    pieces = word_redline("Job gains have moderated.", "Job gains have slowed.")
    assert pieces == [("same", "Job gains have"), ("removed", "moderated."), ("added", "slowed.")]
