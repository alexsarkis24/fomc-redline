"""2-year Treasury yield (FRED series DGS2) and the statement-day move."""
import io

import pandas as pd


def load_yields(csv_text):
    """FRED CSV -> pandas Series of yields in percent, indexed by date.

    FRED leaves the value blank on market holidays; those rows are dropped.
    """
    table = pd.read_csv(io.StringIO(csv_text))
    table.columns = ["date", "yield"]
    table["date"] = pd.to_datetime(table["date"])
    table["yield"] = pd.to_numeric(table["yield"], errors="coerce")
    table = table.dropna()
    return table.set_index("date")["yield"].sort_index()


def statement_day_move(yields, date):
    """Close on statement day minus the previous trading day's close, in basis points.

    Returns None if the statement day has no close yet (or is missing from the data).
    """
    day = pd.Timestamp(date)
    if day not in yields.index:
        return None
    earlier = yields[yields.index < day]
    if earlier.empty:
        return None
    return round((yields[day] - earlier.iloc[-1]) * 100, 1)


def move_since_previous_meeting(yields, previous_date, date):
    """Close on the day before this statement minus close on the previous statement day, in bp.

    Shows what the market had already priced in between the two meetings.
    """
    start = yields[yields.index <= pd.Timestamp(previous_date)]
    end = yields[yields.index < pd.Timestamp(date)]
    if start.empty or end.empty:
        return None
    return round((end.iloc[-1] - start.iloc[-1]) * 100, 1)


def sign_agreement(net_scores, moves):
    """How often the sign of the net score matches the sign of the yield move.

    Meetings with a score of 0, an unchanged yield or missing data are left out,
    because they say nothing about direction.
    """
    hits = total = 0
    for score, move in zip(net_scores, moves):
        if score is None or move is None or pd.isna(score) or pd.isna(move) or score == 0 or move == 0:
            continue
        total += 1
        if (score > 0) == (move > 0):
            hits += 1
    return {"hits": hits, "total": total, "rate": hits / total if total else None}
