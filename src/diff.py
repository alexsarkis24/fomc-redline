"""Find what changed between two statements, sentence by sentence.

This is plain Python (difflib), so the same two statements always give the same diff.
The LLM never decides what changed; it only judges the changes found here.
"""
from difflib import SequenceMatcher

# Two sentences count as "the same sentence, reworded" if at least half of their
# words line up. Below that, we treat them as one removed and one added sentence.
CHANGED_THRESHOLD = 0.5


def word_similarity(a, b):
    """Share of words the two sentences have in common, in order (0 to 1)."""
    return SequenceMatcher(None, a.split(), b.split(), autojunk=False).ratio()


def pair_block(removed, added):
    """Inside a block that differs, pair each removed sentence with its closest added one."""
    pairs = {}  # index in added -> index in removed
    for i, old in enumerate(removed):
        best_j, best_score = None, CHANGED_THRESHOLD
        for j, new in enumerate(added):
            if j in pairs:
                continue
            score = word_similarity(old, new)
            if score >= best_score:
                best_j, best_score = j, score
        if best_j is not None:
            pairs[best_j] = i

    rows = []
    paired_old = set(pairs.values())
    for i, old in enumerate(removed):
        if i not in paired_old:
            rows.append({"kind": "removed", "old": old, "new": None})
    for j, new in enumerate(added):
        if j in pairs:
            rows.append({"kind": "changed", "old": removed[pairs[j]], "new": new})
        else:
            rows.append({"kind": "added", "old": None, "new": new})
    return rows


def diff_sentences(old_sentences, new_sentences):
    """Rows in reading order, each {"kind": same|added|removed|changed, "old", "new"}."""
    matcher = SequenceMatcher(None, old_sentences, new_sentences, autojunk=False)
    rows = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            rows.extend({"kind": "same", "old": s, "new": s} for s in old_sentences[i1:i2])
        else:  # "delete", "insert" or "replace"
            rows.extend(pair_block(old_sentences[i1:i2], new_sentences[j1:j2]))
    return rows


def word_redline(old, new):
    """Word-level diff of a reworded sentence, as a list of (kind, text) pieces."""
    old_words, new_words = old.split(), new.split()
    matcher = SequenceMatcher(None, old_words, new_words, autojunk=False)
    pieces = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            pieces.append(("same", " ".join(old_words[i1:i2])))
            continue
        if i2 > i1:
            pieces.append(("removed", " ".join(old_words[i1:i2])))
        if j2 > j1:
            pieces.append(("added", " ".join(new_words[j1:j2])))
    return pieces
