from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from kadr_common.jalali import iran_weekday


@dataclass(frozen=True, slots=True)
class DayHours:
    start: time
    end: time


@dataclass(frozen=True, slots=True)
class WorkCalendar:
    tz: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Tehran"))
    hours: dict[int, DayHours] = field(
        default_factory=lambda: {
            0: DayHours(time(9), time(17)),
            1: DayHours(time(9), time(17)),
            2: DayHours(time(9), time(17)),
            3: DayHours(time(9), time(17)),
            4: DayHours(time(9), time(17)),
            5: DayHours(time(9), time(13)),
        }
    )
    holidays: frozenset[date] = frozenset()
    quiet_start: time = time(21)
    quiet_end: time = time(8)
    quiet_on_friday: bool = True

    @classmethod
    def from_settings(
        cls, settings: dict[str, object], holidays: Iterable[date] = ()
    ) -> WorkCalendar:
        tz = ZoneInfo(str(settings.get("timezone", "Asia/Tehran")))
        raw = settings.get("working_hours")
        hours: dict[int, DayHours] = {}
        if isinstance(raw, dict):
            for day, span in raw.items():
                if span:
                    start, end = str(span[0]), str(span[1])
                    hours[int(day)] = DayHours(time.fromisoformat(start), time.fromisoformat(end))
        quiet = settings.get("sms_quiet_hours") or ["21:00", "08:00"]
        if not (isinstance(quiet, list)):
            raise TypeError("sms_quiet_hours must be a list")
        return cls(
            tz=tz,
            hours=hours or cls().hours,
            holidays=frozenset(holidays),
            quiet_start=time.fromisoformat(str(quiet[0])),
            quiet_end=time.fromisoformat(str(quiet[1])),
            quiet_on_friday=bool(settings.get("sms_quiet_friday", True)),
        )

    def is_working_day(self, day: date) -> bool:
        return iran_weekday(day) in self.hours and day not in self.holidays

    def working_window(self, day: date) -> tuple[datetime, datetime] | None:
        if not self.is_working_day(day):
            return None
        span = self.hours[iran_weekday(day)]
        return (
            datetime.combine(day, span.start, tzinfo=self.tz).astimezone(UTC),
            datetime.combine(day, span.end, tzinfo=self.tz).astimezone(UTC),
        )

    def first_business_minute_after(self, moment: datetime, *, next_day: bool = False) -> datetime:
        local = moment.astimezone(self.tz)
        day = local.date() + timedelta(days=1) if next_day else local.date()
        for _ in range(60):
            window = self.working_window(day)
            if window is not None:
                start, end = window
                candidate = max(start, moment) if not next_day else start
                if candidate < end:
                    return candidate
            day += timedelta(days=1)
            next_day = True
        raise ValueError("no working day in the next 60 days")

    def in_quiet_hours(self, moment: datetime) -> bool:
        local = moment.astimezone(self.tz)
        if self.quiet_on_friday and iran_weekday(local.date()) == 6:
            return True
        t = local.time()
        if self.quiet_start > self.quiet_end:
            return t >= self.quiet_start or t < self.quiet_end
        return self.quiet_start <= t < self.quiet_end

    def next_sms_moment(self, moment: datetime) -> datetime:
        candidate = moment
        for _ in range(60 * 24 * 3):
            if not self.in_quiet_hours(candidate):
                return candidate
            local = candidate.astimezone(self.tz)
            if self.quiet_on_friday and iran_weekday(local.date()) == 6:
                next_day = datetime.combine(
                    local.date() + timedelta(days=1), self.quiet_end, tzinfo=self.tz
                )
                candidate = next_day.astimezone(UTC)
                continue
            boundary = datetime.combine(local.date(), self.quiet_end, tzinfo=self.tz)
            if boundary <= local:
                boundary += timedelta(days=1)
            candidate = boundary.astimezone(UTC)
        return candidate

    def reminder_before(self, meeting: datetime, lead: timedelta) -> datetime:
        moment = meeting - lead
        for _ in range(48):
            if not self.in_quiet_hours(moment):
                return moment
            moment -= timedelta(hours=1)
        return moment


@dataclass(frozen=True, slots=True)
class Slot:
    start: datetime
    end: datetime


class NoAvailableSlotsError(ValueError):
    pass


def propose_slots(
    calendar: WorkCalendar,
    *,
    busy: dict[str, list[tuple[datetime, datetime]]],
    interviewers: list[str],
    duration: timedelta,
    window_start: datetime,
    window_end: datetime,
    count: int = 3,
    gap: timedelta = timedelta(minutes=15),
    step: timedelta = timedelta(minutes=30),
    not_before: datetime | None = None,
) -> list[Slot]:
    if not 1 <= count <= 5:
        raise ValueError("count must be between 1 and 5")
    earliest = max(window_start, not_before or window_start)
    candidates: list[Slot] = []
    day = earliest.astimezone(calendar.tz).date()
    last_day = window_end.astimezone(calendar.tz).date()
    while day <= last_day:
        window = calendar.working_window(day)
        if window is not None:
            start, end = window
            cursor = max(start, _ceil(earliest, step))
            while cursor + duration <= min(end, window_end):
                slot = Slot(cursor, cursor + duration)
                if all(_free(busy.get(person, []), slot, gap) for person in interviewers):
                    candidates.append(slot)
                cursor += step
        day += timedelta(days=1)
    if not candidates:
        raise NoAvailableSlotsError("no common free slot in the requested window")
    chosen: list[Slot] = []
    seen_days: set[date] = set()
    for slot in candidates:
        d = slot.start.astimezone(calendar.tz).date()
        if d not in seen_days:
            chosen.append(slot)
            seen_days.add(d)
        if len(chosen) == count:
            return chosen
    for slot in candidates:
        if slot not in chosen and all(abs(slot.start - c.start) >= duration + gap for c in chosen):
            chosen.append(slot)
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda s: s.start)


def _free(busy: list[tuple[datetime, datetime]], slot: Slot, gap: timedelta) -> bool:
    return all(slot.end + gap <= b_start or slot.start >= b_end + gap for b_start, b_end in busy)


def _ceil(moment: datetime, step: timedelta) -> datetime:
    epoch = datetime(2000, 1, 1, tzinfo=UTC)
    steps = -(-(moment - epoch) // step)
    return epoch + steps * step
