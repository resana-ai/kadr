import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Date, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.events import CloudEvent
from kadr_common.jalali import TEHRAN
from kadr_platform.errors import invalid
from kadr_platform.models import Approval, CopilotRun, ExportJob, InsightCount

EVENT_TYPE = re.compile(r"^[a-z][a-z0-9_-]*\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
RANGES = (7, 30, 90)

METRICS: dict[str, dict[str, Any]] = {
    "jobs_published": {
        "label": ("Jobs published", "آگهی‌های منتشرشده"),
        "events": ("kadr.job.published", "fori.job.published"),
    },
    "applications": {
        "label": ("Applications", "درخواست‌ها"),
        "events": ("kadr.application.received", "fori.application.received"),
    },
    "interviews": {
        "label": ("Interviews", "مصاحبه‌ها"),
        "events": ("kadr.interview.scheduled", "fori.interview.booked"),
    },
    "offers": {
        "label": ("Offers", "پیشنهادهای همکاری"),
        "events": ("kadr.offer.sent", "pazira.offer.accepted"),
    },
    "hires": {
        "label": ("Hires", "استخدام‌ها"),
        "events": ("kadr.candidate.hired", "fori.candidate.hired"),
    },
    "onboarded": {
        "label": ("Onboarded", "شروع به کار کامل"),
        "events": ("pazira.onboarding.completed", "fori.candidate.started"),
    },
    "contracts": {
        "label": ("Contracts signed", "قراردادهای امضاشده"),
        "events": ("pazira.contract.signed",),
    },
    "referrals": {
        "label": ("Referrals", "معرفی‌ها"),
        "events": ("moaref.referral.submitted",),
    },
    "rewards_paid": {
        "label": ("Referral rewards paid", "پاداش‌های پرداخت‌شده"),
        "events": ("moaref.reward.paid",),
    },
    "skill_tests": {
        "label": ("Skill tests completed", "آزمون‌های مهارت انجام‌شده"),
        "events": ("tavan.attempt.completed",),
    },
    "ai_interviews": {
        "label": ("AI interviews completed", "مصاحبه‌های هوش مصنوعی انجام‌شده"),
        "events": ("sohbat.session.completed",),
    },
    "verifications": {
        "label": ("Verification reports", "گزارش‌های استعلام"),
        "events": ("tik.report.ready",),
    },
    "meetings_booked": {
        "label": ("Meetings booked", "جلسه‌های رزروشده"),
        "events": ("vaght.booking.created",),
    },
}
HEADLINE = ("applications", "interviews", "hires", "referrals", "onboarded", "jobs_published")
FUNNEL = ("jobs_published", "applications", "interviews", "offers", "hires", "onboarded")
PRODUCTS = ("kadr", "fori", "pazira", "moaref", "tavan", "sohbat", "tik", "vaght")


def local_day(moment: datetime) -> date:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(TEHRAN).date()


def today() -> date:
    return local_day(datetime.now(UTC))


async def count(session: AsyncSession, event: CloudEvent) -> bool:
    if not event.tenantid or not EVENT_TYPE.match(event.type):
        return False
    statement = insert(InsightCount).values(
        org_id=str(event.tenantid)[:40], day=local_day(event.time), metric=event.type, count=1
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["org_id", "day", "metric"],
            set_={"count": InsightCount.count + 1},
        )
    )
    return True


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _delta(total: int, previous: int) -> float | None:
    if previous == 0:
        return None
    return round((total - previous) / previous * 100, 1)


async def _core_activity(session: AsyncSession, org_id: str, since: datetime) -> dict[str, int]:
    runs = await session.scalar(
        select(func.count())
        .select_from(CopilotRun)
        .where(
            CopilotRun.org_id == org_id,
            CopilotRun.created_at >= since,
            CopilotRun.parent_id.is_(None),
        )
    )
    automated = await session.scalar(
        select(func.count())
        .select_from(CopilotRun)
        .where(
            CopilotRun.org_id == org_id,
            CopilotRun.created_at >= since,
            CopilotRun.automation_id.is_not(None),
        )
    )
    handed = await session.scalar(
        select(func.count())
        .select_from(CopilotRun)
        .where(
            CopilotRun.org_id == org_id,
            CopilotRun.created_at >= since,
            CopilotRun.parent_id.is_not(None),
        )
    )
    asked = await session.scalar(
        select(func.count())
        .select_from(Approval)
        .where(Approval.org_id == org_id, Approval.created_at >= since)
    )
    approved = await session.scalar(
        select(func.count())
        .select_from(Approval)
        .where(
            Approval.org_id == org_id,
            Approval.created_at >= since,
            Approval.status.in_(("approved", "executing", "executed", "done")),
        )
    )
    exported = await session.scalar(
        select(func.count())
        .select_from(ExportJob)
        .where(ExportJob.org_id == org_id, ExportJob.created_at >= since)
    )
    return {
        "copilot_runs": int(runs or 0),
        "automation_runs": int(automated or 0),
        "specialist_runs": int(handed or 0),
        "approvals_requested": int(asked or 0),
        "approvals_granted": int(approved or 0),
        "exports": int(exported or 0),
    }


async def _copilot_series(session: AsyncSession, org_id: str, first: date) -> dict[date, int]:
    day = cast(func.timezone("Asia/Tehran", CopilotRun.created_at), Date)
    rows = (
        await session.execute(
            select(day, func.count())
            .where(
                CopilotRun.org_id == org_id,
                CopilotRun.parent_id.is_(None),
                CopilotRun.created_at >= datetime.combine(first, datetime.min.time(), TEHRAN),
            )
            .group_by(day)
        )
    ).all()
    return {d: int(n) for d, n in rows}


async def summary(
    session: AsyncSession, *, org_id: str, days: int = 30, locale: str = "en"
) -> dict[str, Any]:
    if days not in RANGES:
        raise invalid("days is 7, 30 or 90", field="days")
    fa = locale == "fa"
    last = today()
    first = last - timedelta(days=days - 1)
    before = first - timedelta(days=days)
    rows = (
        await session.execute(
            select(InsightCount.day, InsightCount.metric, InsightCount.count).where(
                InsightCount.org_id == org_id, InsightCount.day >= before
            )
        )
    ).all()
    by_type: dict[str, dict[date, int]] = {}
    for day, metric, value in rows:
        bucket = by_type.setdefault(str(metric), {})
        bucket[day] = bucket.get(day, 0) + int(value)
    span = _days(first, last)
    metrics: dict[str, Any] = {}
    for key, spec in METRICS.items():
        series = [
            sum(by_type.get(event, {}).get(day, 0) for event in spec["events"]) for day in span
        ]
        previous = sum(
            value
            for event in spec["events"]
            for day, value in by_type.get(event, {}).items()
            if before <= day < first
        )
        total = sum(series)
        metrics[key] = {
            "label": spec["label"][1 if fa else 0],
            "total": total,
            "previous": previous,
            "delta": _delta(total, previous),
            "series": series,
            "events": list(spec["events"]),
        }
    since = datetime.combine(first, datetime.min.time(), TEHRAN)
    copilot = await _copilot_series(session, org_id, first)
    funnel = []
    top = max((metrics[k]["total"] for k in FUNNEL), default=0)
    for index, key in enumerate(FUNNEL):
        value = metrics[key]["total"]
        prior = metrics[FUNNEL[index - 1]]["total"] if index else None
        funnel.append(
            {
                "key": key,
                "label": metrics[key]["label"],
                "value": value,
                "share": round(value / top * 100, 1) if top else 0.0,
                "conversion": round(value / prior * 100, 1) if prior else None,
            }
        )
    products = {
        product: {
            key: sum(
                metrics_value
                for event in METRICS[key]["events"]
                if event.startswith(f"{product}.")
                for day, metrics_value in by_type.get(event, {}).items()
                if day >= first
            )
            for key in METRICS
        }
        for product in PRODUCTS
    }
    other = sorted(
        {
            metric
            for metric in by_type
            if not any(metric in spec["events"] for spec in METRICS.values())
        }
    )
    return {
        "org_id": org_id,
        "days": days,
        "from": first.isoformat(),
        "to": last.isoformat(),
        "dates": [d.isoformat() for d in span],
        "metrics": metrics,
        "headline": list(HEADLINE),
        "funnel": funnel,
        "products": products,
        "core": await _core_activity(session, org_id, since),
        "copilot_series": [copilot.get(d, 0) for d in span],
        "other_events": {
            metric: sum(v for day, v in by_type[metric].items() if day >= first) for metric in other
        },
        "empty": not any(m["total"] for m in metrics.values()),
    }


async def daily_rows(session: AsyncSession, *, org_id: str, days: int) -> list[dict[str, Any]]:
    first = today() - timedelta(days=max(1, min(days, 365)) - 1)
    rows = (
        await session.execute(
            select(InsightCount.day, InsightCount.metric, InsightCount.count)
            .where(InsightCount.org_id == org_id, InsightCount.day >= first)
            .order_by(InsightCount.day.desc(), InsightCount.metric)
        )
    ).all()
    return [
        {"day": day, "product": str(metric).split(".", 1)[0], "event": metric, "count": int(n)}
        for day, metric, n in rows
    ]


def brief(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "days": report["days"],
        "from": report["from"],
        "to": report["to"],
        "totals": {
            key: {"total": m["total"], "previous": m["previous"], "change_percent": m["delta"]}
            for key, m in report["metrics"].items()
        },
        "funnel": [
            {"step": f["key"], "value": f["value"], "conversion_percent": f["conversion"]}
            for f in report["funnel"]
        ],
        "by_product": report["products"],
        "copilot": report["core"],
    }
