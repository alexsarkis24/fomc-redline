# FOMC Redline

Pick a Federal Reserve (FOMC) meeting. The app compares that policy statement with the previous one sentence by sentence, shows a redline, and asks an LLM how hawkish or dovish each change is, with a one-line reason and the exact sentence it is judging. It then shows how the 2-year Treasury yield moved on statement day, and plots a net score for every meeting since January 2022 next to the 2-year yield.

## The problem

FOMC statements are short and most of the text repeats from one meeting to the next. Traders read them as a diff: a single word ("moderated" to "slowed") or a dropped sentence can matter more than the rate decision, which is usually priced in. Doing that comparison by hand at 2:00 pm is slow and easy to get wrong. This project does the comparison deterministically, uses an LLM only to judge the changes, and keeps every judgement tied to a sentence you can check.

## What it does

- **Redline.** Removed text is struck through in crimson, added text is underlined in green, unchanged sentences are grey. Reworded sentences show a word-level diff.
- **Changes table and evidence.** For each changed sentence: stance (hawkish, dovish, neutral), score from -2 to +2, topic (inflation, labor, growth, policy path, balance sheet, risks, other), a one-sentence explanation, and the quoted sentence in an evidence block. Quotes that do not appear word for word in the statement are flagged.
- **Market check.** The 2-year Treasury yield move on statement day, in basis points, and whether its sign matches the net score.
- **Timeline.** Net score per meeting above the 2-year yield, on the same date axis, plus a scatter of score against the statement-day move.
- **Memo.** A Markdown memo for the selected meeting, ready to paste into a note or email.
- **New meetings.** "Check for new meetings" in the sidebar downloads the calendar and yields again. Opening a new meeting scores it with one API call.

Colour coding is the same everywhere: crimson for hawkish (and a rising yield), green for dovish (and a falling yield), slate for neutral. Colour is never the only cue: tags carry text labels and the redline uses strikethrough and underline, so it still reads in greyscale or for colour-blind readers.

## Screenshots

Redline for the first cut of the cycle (18 Sep 2024 vs 31 Jul 2024):

![Redline](docs/redline.png)

Changes table and evidence:

![Changes and evidence](docs/changes.png)

Timeline, January 2022 to December 2026:

![Timeline](docs/timeline.png)

## How to run

```bash
git clone https://github.com/alexsarkis24/fomc-redline.git
cd fomc-redline
pip install -r requirements.txt
streamlit run app.py
```

The repository includes the downloaded statements, the yield data and every LLM answer, so the app works straight away with no API key. To score new meetings, copy `.env.example` to `.env` and add a Mistral API key:

```bash
cp .env.example .env
```

Then refresh all data and score any new meetings (also prints the sanity check below):

```bash
python -m scripts.build_all
```

Run the tests (no network or key needed):

```bash
python -m pytest
```

## How it works

```mermaid
flowchart LR
    A[federalreserve.gov<br>calendar + statements] --> B[fetch.py<br>download once, save to data/]
    F[FRED DGS2 CSV] --> B
    B --> C[parse.py<br>statement body to sentences]
    C --> D[diff.py<br>difflib: added, removed, reworded]
    D --> E[llm.py<br>Mistral judges the edits only]
    E --> G[validate: clamp score, stance from sign,<br>known topic, quote found in statement]
    B --> H[market.py<br>2y move in bp]
    G --> I[pipeline.py<br>net score per meeting]
    H --> I
    I --> J[app.py<br>Streamlit]
```

| File | What it does |
|---|---|
| `src/fetch.py` | Downloads the FOMC calendar, each statement and the DGS2 CSV. Saves everything in `data/` and reads the saved copy on later runs. If a refresh fails, it keeps using the saved copy. |
| `src/parse.py` | Keeps only the statement body (drops the header, vote list and media contacts), normalises dashes, apostrophes and spaces, and splits paragraphs into sentences. |
| `src/diff.py` | Sentence-level diff with `difflib`. Inside a block that differs, a removed and an added sentence are paired as "reworded" if at least half their words line up. Also builds the word-level redline. |
| `src/llm.py` | Builds the prompt (numbered edits only), calls the Mistral chat completions API over plain HTTP, caches the reply, and validates it. |
| `src/market.py` | Loads DGS2, computes statement-day and between-meeting moves in basis points, and the sign agreement rate. |
| `src/pipeline.py` | Runs one meeting end to end, builds the timeline and writes the memo. |
| `app.py` | Streamlit interface. |
| `scripts/build_all.py` | Scores every meeting and prints the sanity check. |
| `tests/` | 42 tests: parsing, sentence splitting, diff, LLM output parsing and clamping, quote check, retries and auth errors (with a fake HTTP response), yield moves, net score, memo, and a smoke test that renders the whole app offline with Streamlit's `AppTest`. |

## Design choices

**Python finds the changes, the LLM only judges them.** The diff is plain `difflib`, so the same two statements always give the same list of changes, and the model cannot miss or invent one. Only the changed sentences are sent to the model, never whole statements.

**One call per meeting, scoring the edit rather than the sentence.** The model sees all the edits of a meeting together, numbered, and returns one judgement per edit. I first scored each edit on its own, but the model could not see that a removed message had reappeared in a reworded sentence elsewhere, so it double counted. Each edit is scored as a change: dropping hawkish language scores negative. The net meeting score is the sum of the edit scores. The obvious alternative (score each sentence's absolute stance, then added minus removed) cancels out when only a number changes: "raise by 1/2 point" and "raise by 3/4 point" are both hawkish, so the net would be zero.

**Every claim points at its source.** The model must return the exact sentence it is judging. Python checks that the quote appears word for word in the right statement (the old one for a removal, the new one otherwise) and flags it if not. Over 245 scored edits, 6 quotes failed the check, mostly because the model quoted the old wording of a reworded sentence or trimmed its first words.

**Never trust the raw output.** Mistral's JSON mode and temperature 0 make replies consistent, and Python still validates each field: the score is rounded and clamped to -2..+2, the stance is derived from the score's sign (6 replies had a stance like "mildly hawkish" that did not match), unknown topics become "other", and a missing or unreadable judgement leaves that edit unscored instead of guessing. A meeting with any unscored edit has no net score.

**Plain HTTP, clear failures.** `requests` only, no SDK. 429 and 5xx responses are retried with waits of 1, 2, 4 and 8 seconds. A 401 or 402 (bad key, no credit) raises a specific error, the app stops calling the API and still shows the redline.

**Cache everything.** Statements and yields are saved as files. LLM replies are saved under a SHA-256 hash of the model name, system prompt and user prompt, so a rerun is instant and free, and changing the rubric automatically means fresh answers.

**Typography is not a change.** The Fed writes "3-1/2", "3–1/2" and "3‑1/2" (hyphen, en dash, non-breaking hyphen) in different statements, and switches between curly and straight apostrophes. These are normalised before diffing, otherwise they show up as fake edits.

## Does the market agree?

Run over all 40 meetings from January 2022 to December 2026 (`python -m scripts.build_all`):

| Check | Agreement | Naive baseline |
|---|---|---|
| Sign of net score vs sign of the 2y move on statement day | 17 of 35 (49%) | 53% (always guess "yield falls") |
| Sign of net score vs sign of the 2y move since the previous meeting | 26 of 37 (70%) | 57% (always guess "yield rises") |

Meetings with a net score of zero or no yield move are left out.

On statement day the score has no predictive value: the hit rate is below a naive guess and the correlation with the move is -0.03. That is not surprising. The yield reacts to the surprise against expectations, and the market usually knows the decision and much of the language in advance. The second line suggests the statement mostly confirms what the market has already priced: the score's sign matches the 2-year move over the weeks before the meeting 70% of the time (correlation 0.56). With 37 meetings, this is a description of the period, not a tested signal.

Daily closes also capture the press conference, the Summary of Economic Projections in some months, and any other news that day.

## Cost per run

Scoring all 40 meetings takes 40 API calls with about 40,000 input tokens and 21,000 output tokens. At Mistral Small's list price (between $0.10 and $0.20 per million input tokens and $0.30 to $0.60 per million output tokens, depending on the source; check Mistral's pricing page) that is about 1 to 2 US cents. A new meeting is one call, a fraction of a cent. Cached reruns cost nothing.

## Limitations

- **The model does not always follow the rubric.** mistral-small still double counts in some meetings. In September 2024 it scores the removal of "some further progress toward 2 percent" as -1, even though the message moved into a reworded sentence that is also scored. In a spot check, mistral-large scored that September 2024 removal 0 as the rubric asks, but it is now a reasoning model, slower and more expensive, and returns a different reply format.
- **The score measures the wording change, not the surprise.** A dovish statement that the market fully expected can see yields rise.
- **Net scores are not comparable across formats.** In June 2026 the statement was restructured (shorter, decision first), which produces many edits at once.
- **Dissents are not scored.** The parser stops at the vote list ("Voting for..." / "Voting against..."). The vote count line ("by a 10-2 vote") is kept in the newer format.
- **Daily data only.** No intraday yields, so the statement cannot be separated from the press conference.
- **Sentence splitting is a regex.** It handles the Fed's style (fractions, "U.S.") but is not a general-purpose splitter.

## Next steps

- Use intraday 2-year futures data around 2:00 pm to isolate the statement from the press conference.
- Compare the score with a market-implied expectation (for example fed funds futures) to measure surprise rather than direction.
- Score the same edits with two or three models and report where they disagree.
- Apply the same pipeline to Banxico and BCB (Brazil) statements, which are published in English.

## Data sources

- FOMC statements: [federalreserve.gov](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)
- 2-year Treasury constant maturity yield: [FRED, series DGS2](https://fred.stlouisfed.org/series/DGS2)
- Scores: Mistral `mistral-small-latest` via the chat completions API
