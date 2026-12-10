"""FOMC Redline: what changed in the Fed's statement, and did the 2-year yield agree?

Run with:  streamlit run app.py
"""
import html
import os

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src.diff import word_redline
from src.market import sign_agreement
from src.fetch import get_dgs2_csv
from src.pipeline import analyze_meeting, build_timeline, meeting_memo, meeting_pairs, pretty_date

HAWKISH = "#9f1239"  # crimson
DOVISH = "#15803d"   # forest green
NEUTRAL = "#64748b"  # slate
NAVY = "#1f4e79"
STANCE_COLOURS = {"hawkish": HAWKISH, "dovish": DOVISH, "neutral": NEUTRAL}

CSS = f"""
<style>
.tag {{ display: inline-block; border: 1px solid; border-radius: 4px; padding: 0 7px;
        font-size: 0.78rem; margin-right: 6px; line-height: 1.6; }}
.evidence {{ border-left: 3px solid {NAVY}; background: #f5f7fa; padding: 6px 12px;
             margin: 6px 0 4px 0; color: #1f2933; }}
.check {{ color: {NEUTRAL}; font-size: 0.8rem; font-style: italic; }}
.card {{ border: 1px solid #e4e7eb; border-radius: 6px; padding: 10px 14px; min-height: 128px; }}
.card .label {{ color: #52606d; font-size: 0.85rem; }}
.card .value {{ font-size: 1.9rem; font-weight: 600; line-height: 1.3; }}
.redline p {{ margin: 0 0 8px 0; line-height: 1.55; }}
.redline .same {{ color: #52606d; }}
.redline del {{ color: {HAWKISH}; background: #fdf2f4; }}
.redline ins {{ color: {DOVISH}; background: #f0fdf4; text-decoration: underline; }}
</style>
"""

load_dotenv()
API_KEY = os.getenv("MISTRAL_API_KEY", "")

st.set_page_config(page_title="FOMC Redline", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_pairs():
    return meeting_pairs()


@st.cache_data(show_spinner="Building the timeline from cached scores...")
def load_timeline():
    return build_timeline(API_KEY, allow_llm=False)


def tag(text, colour):
    return f'<span class="tag" style="color:{colour}; border-color:{colour}">{html.escape(text)}</span>'


def stance_label(score):
    if score is None:
        return "not scored"
    if score > 0:
        return "hawkish"
    if score < 0:
        return "dovish"
    return "neutral"


def direction_colour(value):
    """Up = hawkish colour, down = dovish colour, zero or missing = neutral.

    Used for both the score and the yield move: a rising 2y yield is a hawkish reaction.
    """
    if value is None or value == 0:
        return NEUTRAL
    return HAWKISH if value > 0 else DOVISH


def card(label, value, colour="#1f2933", note=""):
    return (f'<div class="card"><div class="label">{html.escape(label)}</div>'
            f'<div class="value" style="color:{colour}">{html.escape(value)}</div>{note}</div>')


def redline_html(rows):
    """Removed text struck through in crimson, added text underlined in green."""
    parts = []
    for row in rows:
        if row["kind"] == "same":
            parts.append(f'<p class="same">{html.escape(row["new"])}</p>')
        elif row["kind"] == "removed":
            parts.append(f"<p><del>{html.escape(row['old'])}</del></p>")
        elif row["kind"] == "added":
            parts.append(f"<p><ins>{html.escape(row['new'])}</ins></p>")
        else:
            pieces = []
            for kind, text in word_redline(row["old"], row["new"]):
                text = html.escape(text)
                pieces.append({"same": text, "removed": f"<del>{text}</del>", "added": f"<ins>{text}</ins>"}[kind])
            parts.append(f"<p>{' '.join(pieces)}</p>")
    return '<div class="redline">' + "".join(parts) + "</div>"


def changes_table(edits):
    records = []
    for edit in edits:
        judgement = edit.get("judgement") or {}
        records.append({
            "Change": edit["kind"],
            "Stance": judgement.get("stance", "not scored"),
            "Score": judgement.get("score"),
            "Topic": judgement.get("topic", ""),
            "Why it matters": judgement.get("explanation", ""),
            "Checks": "; ".join(judgement.get("problems", [])) or "ok",
        })
    table = pd.DataFrame(records)
    styled = table.style.map(lambda s: f"color: {STANCE_COLOURS.get(s, NEUTRAL)}", subset=["Stance"])
    styled = styled.map(lambda v: f"color: {direction_colour(None if pd.isna(v) else v)}", subset=["Score"])
    return styled.format({"Score": lambda v: "" if pd.isna(v) else f"{int(v):+d}" if v else "0"})


def evidence_cards(edits):
    for edit in edits:
        judgement = edit.get("judgement")
        if judgement is None:
            st.markdown(tag(edit["kind"], NAVY) + tag("not scored", NEUTRAL), unsafe_allow_html=True)
            quote = edit["new"] or edit["old"]
            st.markdown(f'<div class="evidence">{html.escape(quote)}</div>', unsafe_allow_html=True)
            continue
        colour = STANCE_COLOURS[judgement["stance"]]
        header = (tag(edit["kind"], NAVY) + tag(f"{judgement['stance']} {judgement['score']:+d}", colour)
                  + tag(judgement["topic"], NEUTRAL))
        body = f"<div>{html.escape(judgement['explanation'])}</div>"
        quote = f'<div class="evidence">{html.escape(judgement["quote"] or "(no quote returned)")}</div>'
        check = ""
        if not judgement["quote_found"]:
            check = '<div class="check">Quote not found word for word in the statement.</div>'
        st.markdown(header + body + quote + check + "<br>", unsafe_allow_html=True)


def timeline_charts(timeline):
    """Two charts, one above the other, on the same date range (never a second y-axis)."""
    dates = alt.Scale(domain=[timeline["date"].min().isoformat(), timeline["date"].max().isoformat()])
    x = alt.X("date:T", title=None, scale=dates, axis=alt.Axis(format="%b %Y", grid=False))

    data = timeline.dropna(subset=["net_score"]).copy()
    data["stance"] = data["net_score"].apply(stance_label)
    bars = alt.Chart(data, title="Net wording score per meeting (positive = hawkish)").mark_bar(
        size=7, cornerRadiusEnd=3
    ).encode(
        x=x,
        y=alt.Y("net_score:Q", title="Net score", axis=alt.Axis(minExtent=40)),
        color=alt.Color("stance:N", scale=alt.Scale(domain=list(STANCE_COLOURS), range=list(STANCE_COLOURS.values())),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=["meeting", "net_score", "edits", alt.Tooltip("move_bp", title="2y move (bp)")],
    )
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#cbd2d9").encode(y="y:Q")
    scores = (bars + zero).properties(height=280)

    yields = alt.Chart(timeline, title="2-year Treasury yield at statement-day close (%)").mark_line(
        color=NAVY, strokeWidth=2, point=alt.OverlayMarkDef(color=NAVY, size=30)
    ).encode(
        x=x,
        y=alt.Y("yield_close:Q", title="Yield (%)", scale=alt.Scale(zero=False), axis=alt.Axis(minExtent=40)),
        tooltip=["meeting", alt.Tooltip("yield_close", title="2y yield (%)"), alt.Tooltip("move_bp", title="2y move (bp)")],
    ).properties(height=200)
    return scores, yields


def agreement_chart(timeline):
    data = timeline.dropna(subset=["net_score", "move_bp"]).copy()
    data["stance"] = data["net_score"].apply(stance_label)
    points = alt.Chart(data, title="Net score vs statement-day 2y move").mark_circle(size=70, opacity=0.85).encode(
        x=alt.X("net_score:Q", title="Net wording score"),
        y=alt.Y("move_bp:Q", title="2y move (bp)"),
        color=alt.Color("stance:N", scale=alt.Scale(domain=list(STANCE_COLOURS), range=list(STANCE_COLOURS.values())),
                        legend=None),
        tooltip=["meeting", "net_score", "move_bp"],
    )
    rules = alt.Chart(pd.DataFrame({"v": [0]}))
    return (points + rules.mark_rule(color="#cbd2d9").encode(x="v:Q")
            + rules.mark_rule(color="#cbd2d9").encode(y="v:Q")).properties(height=260)


# ---------------------------------------------------------------- page

st.title("FOMC Redline")
st.caption("What changed in the Fed's policy statement, how the change reads for rates, "
           "and whether the 2-year Treasury yield agreed on the day.")

try:
    pairs = load_pairs()
except RuntimeError as error:
    st.error(f"Could not load the FOMC calendar: {error}")
    st.stop()

with st.sidebar:
    st.header("Meeting")
    previous_of = dict(pairs)
    date = st.selectbox("FOMC statement", [d for d, _ in pairs], format_func=pretty_date)
    previous = previous_of[date]
    st.caption(f"Compared with the statement of {pretty_date(previous)}.")
    st.divider()
    st.caption("Mistral key found." if API_KEY else
               "No MISTRAL_API_KEY: showing cached scores only. New meetings will show the redline without scores.")
    st.caption("Statements: federalreserve.gov. Yields: FRED series DGS2. Scores: mistral-small-latest.")
    if st.button("Check for new meetings", help="Download the FOMC calendar and the 2y yield again."):
        with st.spinner("Downloading..."):
            meeting_pairs(refresh=True)
            get_dgs2_csv(refresh=True)
        st.cache_data.clear()
        st.rerun()

result = analyze_meeting(date, previous, API_KEY)
if result["llm_error"]:
    st.warning(f"Scores unavailable for this meeting. {result['llm_error']}")

net, move = result["net_score"], result["move_bp"]
agreed = "n/a"
if net not in (None, 0) and move not in (None, 0):
    agreed = "Yes" if (net > 0) == (move > 0) else "No"

c1, c2, c3, c4 = st.columns(4)
net_text = f"{net:+d}" if net is not None else "n/a"
c1.markdown(card("Net wording score", net_text, direction_colour(net),
                 tag(stance_label(net), direction_colour(net))), unsafe_allow_html=True)
c2.markdown(card("2y yield, statement day", f"{move:+.1f} bp" if move is not None else "n/a",
                 direction_colour(move)), unsafe_allow_html=True)
c3.markdown(card("Changed sentences", str(len(result["edits"]))), unsafe_allow_html=True)
c4.markdown(card("Market agreed with sign", agreed, NAVY if agreed == "Yes" else NEUTRAL), unsafe_allow_html=True)
st.write("")

redline_tab, changes_tab, timeline_tab = st.tabs(["Redline", "Changes and evidence", "Timeline"])

with redline_tab:
    st.caption("Struck through: removed. Underlined: added. Grey: unchanged.")
    if not result["edits"]:
        st.info("The statement is identical to the previous one.")
    st.markdown(redline_html(result["rows"]), unsafe_allow_html=True)

with changes_tab:
    if result["edits"]:
        st.dataframe(changes_table(result["edits"]), hide_index=True, width="stretch")
        st.subheader("Evidence")
        evidence_cards(result["edits"])
    else:
        st.info("No changed sentences.")
    st.download_button("Download memo (Markdown)", meeting_memo(result),
                       file_name=f"fomc_{date}_memo.md", mime="text/markdown")

with timeline_tab:
    timeline = load_timeline()
    row = timeline[timeline["date"] == pd.Timestamp(date)]
    if net is not None and not row.empty and pd.isna(row["net_score"].iloc[0]):
        load_timeline.clear()  # this meeting was scored just now
        timeline = load_timeline()
    scores_chart, yields_chart = timeline_charts(timeline)
    st.altair_chart(scores_chart, width="stretch")
    st.altair_chart(yields_chart, width="stretch")
    check = sign_agreement(timeline["net_score"], timeline["move_bp"])
    left, right = st.columns([3, 2])
    with left:
        st.altair_chart(agreement_chart(timeline), width="stretch")
    before = sign_agreement(timeline["net_score"], timeline["move_since_last_bp"])
    with right:
        if check["total"]:
            st.metric("Sign agreement, statement day",
                      f"{check['hits']} of {check['total']} ({check['rate']:.0%})")
        if before["total"]:
            st.metric("Sign agreement, move since previous meeting",
                      f"{before['hits']} of {before['total']} ({before['rate']:.0%})")
        st.caption("Share of meetings where the sign of the net score matched the sign of the 2y move. "
                   "Meetings with a zero score or no move are left out. Daily data also captures the "
                   "press conference and any other news that day, and the score measures the change "
                   "in wording, not the surprise versus market expectations.")
    with st.expander("Table view"):
        st.dataframe(timeline, hide_index=True, width="stretch")
