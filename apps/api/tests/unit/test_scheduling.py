from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from kadr_api.domain.scheduling import NoAvailableSlotsError, WorkCalendar, propose_slots

TEHRAN = ZoneInfo("Asia/Tehran")


def tehran(y: int, m: int, d: int, h: int, minute: int = 0) -> datetime:
    return datetime(y, m, d, h, minute, tzinfo=TEHRAN).astimezone(UTC)


def test_working_week_is_saturday_to_thursday() -> None:
    cal = WorkCalendar()
    assert cal.is_working_day(date(2026, 10, 3))
    assert cal.is_working_day(date(2026, 10, 8))
    assert not cal.is_working_day(date(2026, 10, 9))
    window = cal.working_window(date(2026, 10, 8))
    assert window is not None
    assert window[1] == tehran(2026, 10, 8, 13)


def test_holidays_are_not_working_days() -> None:
    cal = WorkCalendar(holidays=frozenset({date(2026, 10, 5)}))
    assert not cal.is_working_day(date(2026, 10, 5))


def test_scheduled_rejection_goes_to_next_business_morning() -> None:
    cal = WorkCalendar()
    thursday_evening = tehran(2026, 10, 8, 18)
    assert cal.first_business_minute_after(thursday_evening, next_day=True) == tehran(
        2026, 10, 10, 9
    )
    tuesday_noon = tehran(2026, 10, 6, 12)
    assert cal.first_business_minute_after(tuesday_noon) == tuesday_noon
    assert cal.first_business_minute_after(tehran(2026, 10, 6, 20)) == tehran(2026, 10, 7, 9)


def test_sms_quiet_hours_and_friday() -> None:
    cal = WorkCalendar()
    assert cal.in_quiet_hours(tehran(2026, 10, 6, 22))
    assert cal.in_quiet_hours(tehran(2026, 10, 7, 7, 59))
    assert not cal.in_quiet_hours(tehran(2026, 10, 7, 8))
    assert cal.in_quiet_hours(tehran(2026, 10, 9, 12))
    assert cal.next_sms_moment(tehran(2026, 10, 6, 22)) == tehran(2026, 10, 7, 8)
    assert cal.next_sms_moment(tehran(2026, 10, 8, 23)) == tehran(2026, 10, 10, 8)
    noon = tehran(2026, 10, 6, 12)
    assert cal.next_sms_moment(noon) == noon


def test_reminder_moves_earlier_out_of_quiet_hours() -> None:
    cal = WorkCalendar()
    meeting = tehran(2026, 10, 7, 9)
    reminder = cal.reminder_before(meeting, timedelta(hours=2))
    assert not cal.in_quiet_hours(reminder)
    assert reminder < meeting - timedelta(hours=2)


def test_from_settings_reads_custom_hours() -> None:
    cal = WorkCalendar.from_settings(
        {
            "working_hours": {"0": ["10:00", "18:00"]},
            "sms_quiet_hours": ["22:00", "07:00"],
            "sms_quiet_friday": False,
        },
        holidays=[date(2026, 10, 10)],
    )
    assert cal.working_window(date(2026, 10, 3)) == (
        tehran(2026, 10, 3, 10),
        tehran(2026, 10, 3, 18),
    )
    assert not cal.is_working_day(date(2026, 10, 10))
    assert not cal.is_working_day(date(2026, 10, 4))
    assert not cal.in_quiet_hours(tehran(2026, 10, 9, 12))
    with pytest.raises(TypeError):
        WorkCalendar.from_settings({"sms_quiet_hours": "21-08"})


def test_slots_avoid_busy_time_with_gap_and_spread_across_days() -> None:
    cal = WorkCalendar()
    busy = {"usr_a": [(tehran(2026, 10, 10, 9), tehran(2026, 10, 10, 11))]}
    slots = propose_slots(
        cal,
        busy=busy,
        interviewers=["usr_a", "usr_b"],
        duration=timedelta(hours=1),
        window_start=tehran(2026, 10, 10, 8),
        window_end=tehran(2026, 10, 14, 17),
    )
    assert len(slots) == 3
    assert slots[0].start == tehran(2026, 10, 10, 11, 30)
    days = {s.start.astimezone(TEHRAN).date() for s in slots}
    assert len(days) == 3
    for slot in slots:
        assert slot.end - slot.start == timedelta(hours=1)


def test_no_common_slot_raises() -> None:
    cal = WorkCalendar()
    day = (tehran(2026, 10, 10, 0), tehran(2026, 10, 10, 23))
    with pytest.raises(NoAvailableSlotsError):
        propose_slots(
            cal,
            busy={"usr_a": [day]},
            interviewers=["usr_a"],
            duration=timedelta(hours=1),
            window_start=tehran(2026, 10, 10, 8),
            window_end=tehran(2026, 10, 10, 17),
        )
    with pytest.raises(ValueError, match="count"):
        propose_slots(
            cal,
            busy={},
            interviewers=[],
            duration=timedelta(hours=1),
            window_start=day[0],
            window_end=day[1],
            count=6,
        )


def test_single_day_window_fills_with_non_overlapping_slots() -> None:
    cal = WorkCalendar()
    slots = propose_slots(
        cal,
        busy={},
        interviewers=["usr_a"],
        duration=timedelta(minutes=45),
        window_start=tehran(2026, 10, 11, 9),
        window_end=tehran(2026, 10, 11, 17),
        count=4,
    )
    assert len(slots) == 4
    for a, b in pairwise(slots):
        assert b.start - a.end >= timedelta(minutes=15)
