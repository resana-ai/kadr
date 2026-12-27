from datetime import UTC, date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kadr_common.jalali import (
    JDate,
    format_datetime_fa,
    gregorian_to_jalali,
    iran_weekday,
    is_leap,
    jalali_to_gregorian,
    month_length,
    parse_jalali,
    to_jalali,
)


@pytest.mark.parametrize(
    ("greg", "jal"),
    [
        (date(2026, 10, 2), JDate(1405, 7, 10)),
        (date(2026, 3, 21), JDate(1405, 1, 1)),
        (date(2025, 3, 21), JDate(1404, 1, 1)),
        (date(2024, 3, 20), JDate(1403, 1, 1)),
        (date(1979, 2, 11), JDate(1357, 11, 22)),
        (date(2000, 1, 1), JDate(1378, 10, 11)),
    ],
)
def test_known_dates(greg: date, jal: JDate) -> None:
    assert gregorian_to_jalali(greg) == jal
    assert jal.to_gregorian() == greg


def test_leap_years_and_month_lengths() -> None:
    assert is_leap(1403)
    assert not is_leap(1404)
    assert month_length(1403, 12) == 30
    assert month_length(1404, 12) == 29
    assert month_length(1405, 1) == 31
    assert month_length(1405, 7) == 30


@given(st.dates(min_value=date(1900, 1, 1), max_value=date(2100, 12, 31)))
def test_round_trip(value: date) -> None:
    jd = gregorian_to_jalali(value)
    assert jalali_to_gregorian(jd.year, jd.month, jd.day) == value
    assert gregorian_to_jalali(value + timedelta(days=1)) > jd


def test_formatting_in_tehran() -> None:
    moment = datetime(2026, 10, 8, 7, 0, tzinfo=UTC)
    assert to_jalali(moment) == JDate(1405, 7, 16)
    assert format_datetime_fa(moment) == "پنجشنبه ۱۶ مهر ۱۴۰۵، ساعت ۱۰:۳۰"


def test_parse_and_errors() -> None:
    assert parse_jalali("۱۴۰۵/۰۷/۱۶") == date(2026, 10, 8)
    assert parse_jalali("1405-07-16") == date(2026, 10, 8)
    with pytest.raises(ValueError, match="invalid"):
        jalali_to_gregorian(1404, 12, 30)
    with pytest.raises(ValueError, match="naive"):
        to_jalali(datetime(2026, 1, 1))
    with pytest.raises(ValueError, match="not a Jalali"):
        parse_jalali("1405")


def test_iran_week_starts_on_saturday() -> None:
    assert iran_weekday(date(2026, 10, 3)) == 0
    assert iran_weekday(date(2026, 10, 9)) == 6
