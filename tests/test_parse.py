from src.fetch import statement_dates
from src.parse import clean_text, split_sentences, statement_sentences

STATEMENT_HTML = """
<div id="article">
  <div class="heading col-xs-12 col-sm-8 col-md-8">
    <p>September 18, 2024</p><p>For release at 2:00 p.m. EDT</p>
  </div>
  <div class="col-xs-12 col-sm-8 col-md-8">
    <p>Job gains have slowed. Inflation has made further progress toward 2&nbsp;percent.</p>
    <p>The Committee decided to lower the target range by 1/2 percentage point to 4&#8209;3/4 to 5 percent.</p>
    <p>Voting for the monetary policy action were Jerome H. Powell, Chair.</p>
    <p>For media inquiries, please call.</p>
  </div>
</div>
"""

CALENDAR_HTML = """
<strong>Statement:</strong><br>
<a href="/monetarypolicy/files/monetary20240918a1.pdf">PDF</a> |
<a href="/newsevents/pressreleases/monetary20240918a.htm">HTML</a>
<a href="/newsevents/pressreleases/monetary20240918a1.htm">Implementation Note</a>
<a href="/newsevents/pressreleases/monetary20250822a.htm">Statement on Longer-Run Goals</a>
"""


def test_statement_sentences_skip_header_and_vote():
    sentences = statement_sentences(STATEMENT_HTML)
    assert sentences == [
        "Job gains have slowed.",
        "Inflation has made further progress toward 2 percent.",
        "The Committee decided to lower the target range by 1/2 percentage point to 4-3/4 to 5 percent.",
    ]


def test_clean_text_makes_typography_plain():
    assert clean_text("3–1/2  to\n3‑3/4 percent, Committee’s") == "3-1/2 to 3-3/4 percent, Committee's"


def test_split_keeps_us_and_fractions_together():
    text = "Risks to the U.S. economy have risen. The rate is 5-1/4 to 5-1/2 percent. 2 percent remains the goal."
    assert split_sentences(text) == [
        "Risks to the U.S. economy have risen.",
        "The rate is 5-1/4 to 5-1/2 percent.",
        "2 percent remains the goal.",
    ]


def test_us_followed_by_capital_is_not_a_sentence_end():
    assert split_sentences("It will buy U.S. Treasury securities.") == ["It will buy U.S. Treasury securities."]


def test_statement_dates_keeps_only_policy_statement_html_links():
    assert statement_dates(CALENDAR_HTML) == ["20240918"]
