"""Turn a statement press release (HTML) into a clean list of sentences."""
import re

from bs4 import BeautifulSoup

# The statement ends where the vote list ("Voting for..." or "Voting against..."),
# media contact or implementation note begins.
STOP_PREFIXES = ("Voting", "For media inquiries", "Implementation Note")

# Abbreviations whose full stop must not end a sentence.
ABBREVIATIONS = ["U.S."]

# A sentence ends at . ! or ? followed by a space and then a capital letter, digit,
# quote or bracket. Runs after clean_text, so quotes are already plain.
SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"(])')


# The Fed is not consistent with typography: "3-1/2" in one statement, "3–1/2"
# (en dash) or "3‑1/2" (non-breaking hyphen) in the next, and curly or straight
# apostrophes. We map them to plain characters so formatting never looks like a change.
PLAIN_CHARACTERS = {
    "\u2010": "-",  # hyphen
    "\u2011": "-",  # non-breaking hyphen
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u2018": "'",  # left single quote
    "\u2019": "'",  # right single quote / apostrophe
    "\u201c": '"',  # left double quote
    "\u201d": '"',  # right double quote
}


def clean_text(text):
    for fancy, plain in PLAIN_CHARACTERS.items():
        text = text.replace(fancy, plain)
    return " ".join(text.split())  # split() also removes non-breaking and narrow spaces


def statement_paragraphs(html):
    """Paragraphs of the statement body, without the header, vote and contacts."""
    soup = BeautifulSoup(html, "html.parser")
    article = soup.find("div", id="article")
    if article is None:
        raise ValueError("No <div id='article'> on the page: the Fed's layout may have changed.")

    # The body is the wide column of the article that is not the heading.
    body = None
    for div in article.find_all("div", recursive=False):
        classes = div.get("class", [])
        if "col-sm-8" in classes and "heading" not in classes:
            body = div
            break
    if body is None:
        raise ValueError("Could not find the statement body on the page.")

    paragraphs = []
    for p in body.find_all("p"):
        text = clean_text(p.get_text())
        if text.startswith(STOP_PREFIXES):
            break
        if text:
            paragraphs.append(text)
    return paragraphs


def split_sentences(paragraph):
    protected = paragraph
    for abbreviation in ABBREVIATIONS:
        protected = protected.replace(abbreviation, abbreviation.replace(".", "<DOT>"))
    parts = SENTENCE_END.split(protected)
    return [part.replace("<DOT>", ".").strip() for part in parts if part.strip()]


def statement_sentences(html):
    sentences = []
    for paragraph in statement_paragraphs(html):
        sentences.extend(split_sentences(paragraph))
    return sentences
