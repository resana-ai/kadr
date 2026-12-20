from datetime import UTC, date, datetime, timedelta
from typing import Any

from hijridate import Gregorian, Hijri
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.jalali import gregorian_to_jalali, jalali_to_gregorian
from kadr_platform import outbox
from kadr_platform.errors import invalid
from kadr_platform.models import HolidayOverride, HolidayRule, User


def _hijri_years(year: int) -> range:
    first = Gregorian(year, 1, 1).to_hijri().year
    last = Gregorian(year, 12, 31).to_hijri().year
    return range(first, last + 1)


def _hijri_to_gregorian(hy: int, hm: int, hd: int) -> date | None:
    for day in (hd, 29) if hd == 30 else (hd,):
        try:
            g = Hijri(hy, hm, day).to_gregorian()
        except ValueError, OverflowError:
            continue
        return date(g.year, g.month, g.day)
    return None


JALALI_YEARS = range(1300, 1501)
GREGORIAN_YEARS = range(2000, 2101)


def span(year: int) -> tuple[date, date]:
    if year in JALALI_YEARS:
        first = jalali_to_gregorian(year, 1, 1)
        return first, jalali_to_gregorian(year + 1, 1, 1) - timedelta(days=1)
    if year in GREGORIAN_YEARS:
        return date(year, 1, 1), date(year, 12, 31)
    raise invalid("year must be a Jalali year (1300-1500) or a Gregorian year (2000-2100)")


def calendar_of(year: int) -> str:
    return "jalali" if year in JALALI_YEARS else "gregorian"


async def compute(session: AsyncSession, year: int, region: str = "IR") -> list[dict[str, Any]]:
    first, last = span(year)
    rules = (
        await session.scalars(
            select(HolidayRule).where(HolidayRule.region == region, HolidayRule.active.is_(True))
        )
    ).all()
    days: dict[date, dict[str, Any]] = {}
    for rule in rules:
        candidates: list[date] = []
        for gregorian_year in range(first.year, last.year + 1):
            if rule.calendar == "jalali":
                for jy in (gregorian_year - 622, gregorian_year - 621):
                    try:
                        candidates.append(jalali_to_gregorian(jy, rule.month, rule.day))
                    except ValueError:
                        continue
            elif rule.calendar == "hijri":
                for hy in _hijri_years(gregorian_year):
                    converted = _hijri_to_gregorian(hy, rule.month, rule.day)
                    if converted is not None:
                        candidates.append(converted)
        for day in candidates:
            if first <= day <= last and day not in days:
                days[day] = {
                    "title_fa": rule.title_fa,
                    "title_en": rule.title_en,
                    "source": rule.calendar,
                }
    overrides = (
        await session.scalars(
            select(HolidayOverride).where(
                HolidayOverride.region == region,
                HolidayOverride.day >= first,
                HolidayOverride.day <= last,
            )
        )
    ).all()
    for override in overrides:
        if override.action == "remove":
            days.pop(override.day, None)
        else:
            days[override.day] = {
                "title_fa": override.title_fa,
                "title_en": override.title_en,
                "source": "official",
            }
    return [
        {
            "date": day.isoformat(),
            "title": info["title_fa"],
            "title_fa": info["title_fa"],
            "title_en": info["title_en"],
            "jalali": str(gregorian_to_jalali(day)),
            "source": info["source"],
        }
        for day, info in sorted(days.items())
    ]


async def add_override(
    session: AsyncSession,
    *,
    staff: User,
    day: date,
    action: str,
    title_fa: str,
    title_en: str,
    region: str = "IR",
) -> HolidayOverride:
    if action not in ("add", "remove"):
        raise invalid("action must be add or remove")
    override = HolidayOverride(
        id=new_id("hov"),
        region=region,
        day=day,
        action=action,
        title_fa=title_fa.strip()[:160] or "تعطیل رسمی",
        title_en=title_en.strip()[:160] or "Public holiday",
        created_by=staff.id,
        created_at=datetime.now(UTC),
    )
    session.add(override)
    await outbox.emit(
        session,
        "core.reference.released",
        key=f"holidays:{region}:{day.year}",
        data={"kind": "holidays", "region": region, "year": day.year, "version": override.id},
    )
    return override
