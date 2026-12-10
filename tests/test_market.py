import pytest

from src.market import load_yields, move_since_previous_meeting, sign_agreement, statement_day_move

CSV = """observation_date,DGS2
2024-09-13,3.57
2024-09-16,3.55
2024-09-17,3.60
2024-09-18,3.61
2024-12-24,
2024-12-25,
2024-12-26,4.33
"""


@pytest.fixture
def yields():
    return load_yields(CSV)


def test_blank_holiday_rows_are_dropped(yields):
    assert len(yields) == 5


def test_move_is_close_minus_previous_close_in_bp(yields):
    assert statement_day_move(yields, "20240918") == 1.0
    assert statement_day_move(yields, "2024-09-16") == -2.0


def test_previous_close_skips_holidays(yields):
    # 2024-12-24 and 12-25 are blank, so the previous close is 2024-09-18.
    assert statement_day_move(yields, "20241226") == pytest.approx(72.0)


def test_missing_day_or_no_history_gives_none(yields):
    assert statement_day_move(yields, "20241225") is None
    assert statement_day_move(yields, "20240913") is None


def test_sign_agreement_skips_zeros_and_missing():
    result = sign_agreement([3, -2, 1, 0, 2, None], [5.0, -1.0, -4.0, 3.0, 0.0, 2.0])
    assert result == {"hits": 2, "total": 3, "rate": 2 / 3}


def test_sign_agreement_empty():
    assert sign_agreement([], [])["rate"] is None


def test_move_since_previous_meeting_stops_the_day_before(yields):
    # Close on 2024-09-17 (day before the statement) minus close on 2024-09-13.
    assert move_since_previous_meeting(yields, "20240913", "20240918") == 3.0
