import json
import re
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import CopilotAutomation, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import copilot, team

log = structlog.get_logger(__name__)

MAX_PER_ORG = 20
MAX_RUNS_PER_HOUR = 30
EVENT_DATA_LIMIT = 2500
TRIGGER = re.compile(r"^[a-z][a-z0-9_-]*\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
TRIGGERS: dict[str, dict[str, str]] = {
    "kadr.application.received": {
        "en": "A new application arrives in Kadr",
        "fa": "درخواست جدیدی در کادر می‌رسد",
    },
    "kadr.candidate.hired": {
        "en": "Someone is hired in Kadr",
        "fa": "کسی در کادر استخدام می‌شود",
    },
    "kadr.job.published": {
        "en": "A job is published in Kadr",
        "fa": "آگهی‌ای در کادر منتشر می‌شود",
    },
    "kadr.interview.scheduled": {
        "en": "An interview is scheduled in Kadr",
        "fa": "مصاحبه‌ای در کادر زمان‌بندی می‌شود",
    },
    "pazira.offer.accepted": {
        "en": "A new hire accepts the offer in Pazira",
        "fa": "نیروی جدید پیشنهاد را در پذیرا می‌پذیرد",
    },
    "pazira.contract.signed": {
        "en": "A new hire signs the contract in Pazira",
        "fa": "نیروی جدید قرارداد را در پذیرا امضا می‌کند",
    },
    "pazira.onboarding.completed": {
        "en": "Onboarding is completed in Pazira",
        "fa": "کارهای شروع به کار در پذیرا کامل می‌شود",
    },
    "moaref.referral.submitted": {
        "en": "A referral arrives in Moaref",
        "fa": "معرفی جدیدی در معرف می‌رسد",
    },
    "fori.application.received": {
        "en": "A new applicant arrives in Fori",
        "fa": "کاندید جدیدی در فوری می‌رسد",
    },
    "fori.candidate.hired": {
        "en": "Someone is hired in Fori",
        "fa": "کسی در فوری استخدام می‌شود",
    },
    "tavan.attempt.scored": {
        "en": "A skill test is scored in Tavan",
        "fa": "آزمون مهارتی در توان نمره می‌گیرد",
    },
    "sohbat.report.ready": {
        "en": "An AI interview report is ready in Sohbat",
        "fa": "گزارش مصاحبه‌ی هوش مصنوعی در صحبت آماده می‌شود",
    },
    "tik.report.ready": {
        "en": "A verification report is ready in Tik",
        "fa": "گزارش استعلام در تیک آماده می‌شود",
    },
    "vaght.booking.created": {
        "en": "A meeting is booked in Vaght",
        "fa": "جلسه‌ای در وقت رزرو می‌شود",
    },
    "vaght.booking.no_show": {
        "en": "Someone misses a meeting booked in Vaght",
        "fa": "کسی به جلسه‌ی رزروشده در وقت نمی‌آید",
    },
    "shafaf.review.published": {
        "en": "A review of the company is published in Shafaf",
        "fa": "نظری درباره‌ی شرکت در شفاف منتشر می‌شود",
    },
}
RECIPES: list[dict[str, Any]] = [
    {
        "key": "first_read",
        "trigger": "kadr.application.received",
        "agent": "recruiter",
        "name": {"en": "First read of every application", "fa": "خواندن اولیه‌ی هر درخواست"},
        "instruction": {
            "en": "A new application arrived. Read it in Kadr, compare it with the job, and add "
            "a short note on the application with its strengths and the questions to ask. Do "
            "not move or reject anyone.",
            "fa": "درخواست جدیدی رسیده است. آن را در کادر بخوان، با آگهی مقایسه کن و یک "
            "یادداشت کوتاه با نقاط قوت و سؤال‌هایی که باید پرسید روی درخواست بگذار. کسی را "
            "جابه‌جا یا رد نکن.",
        },
    },
    {
        "key": "day_one",
        "trigger": "kadr.candidate.hired",
        "name": {"en": "Ready for day one", "fa": "آماده برای روز اول"},
        "instruction": {
            "en": "Someone was just hired. Find who and for which job in Kadr, check their "
            "onboarding in Pazira, and tell me in a few lines what is still missing before "
            "their first day.",
            "fa": "کسی همین حالا استخدام شد. در کادر ببین چه کسی و برای کدام آگهی، کارهای شروع به کار "
            "او را در پذیرا بررسی کن و در چند خط بگو قبل از روز اول چه چیزی هنوز کم است.",
        },
    },
    {
        "key": "referral_next",
        "trigger": "moaref.referral.submitted",
        "name": {"en": "Next step for each referral", "fa": "قدم بعدی هر معرفی"},
        "instruction": {
            "en": "A referral arrived in Moaref. Tell me which job it is for, whether that job "
            "is still open in Kadr, and the next step you suggest.",
            "fa": "معرفی جدیدی در معرف رسیده است. بگو برای کدام آگهی است، آیا آن آگهی هنوز "
            "در کادر باز است و قدم بعدی پیشنهادی تو چیست.",
        },
    },
    {
        "key": "invite_slots",
        "trigger": "fori.application.received",
        "agent": "shifts",
        "name": {"en": "Slots for new applicants", "fa": "نوبت برای کاندیدهای جدید"},
        "instruction": {
            "en": "A new applicant arrived in Fori. Check the free interview and trial slots of "
            "that branch for the coming week and tell me when to invite them.",
            "fa": "کاندید جدیدی در فوری رسیده است. نوبت‌های خالی مصاحبه و روز آزمایشی آن شعبه "
            "را برای هفته‌ی آینده بررسی کن و بگو کی دعوتش کنیم.",
        },
    },
]


def _now() -> datetime:
    return datetime.now(UTC)


def trigger_label(trigger: str, locale: str) -> str:
    labels = TRIGGERS.get(trigger)
    return labels.get(locale, labels["en"]) if labels else trigger


def view(row: CopilotAutomation, locale: str = "en") -> dict[str, Any]:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "owner_id": row.owner_id,
        "name": row.name,
        "trigger": row.trigger,
        "trigger_label": trigger_label(row.trigger, locale),
        "instruction": row.instruction,
        "agent": row.agent,
        "locale": row.locale,
        "enabled": row.enabled,
        "runs": row.runs,
        "last_run_id": row.last_run_id,
        "last_fired_at": row.last_fired_at.isoformat() if row.last_fired_at else None,
        "created_at": row.created_at.isoformat(),
    }


def catalog(locale: str) -> dict[str, Any]:
    lang = "fa" if locale == "fa" else "en"
    return {
        "triggers": [{"type": t, "label": labels[lang]} for t, labels in TRIGGERS.items()],
        "recipes": [
            {
                "key": r["key"],
                "trigger": r["trigger"],
                "name": r["name"][lang],
                "instruction": r["instruction"][lang],
                "agent": r.get("agent"),
            }
            for r in RECIPES
        ],
    }


async def listing(session: AsyncSession, org_id: str) -> list[CopilotAutomation]:
    rows = await session.scalars(
        select(CopilotAutomation)
        .where(CopilotAutomation.org_id == org_id)
        .order_by(CopilotAutomation.created_at)
    )
    return list(rows.all())


async def _admin(session: AsyncSession, org_id: str, user: User) -> None:
    if await copilot.role_in(session, org_id, user.id) not in copilot.ADMIN_ROLES:
        raise forbidden("only owners and admins set up the copilot's automations")


async def _agent(session: AsyncSession, org_id: str, values: dict[str, Any]) -> None:
    if "agent" not in values:
        return
    slug = str(values["agent"] or "").strip() or None
    if slug is not None:
        found = await team.get(session, org_id, slug)
        if found is None or not found.enabled:
            raise invalid("that agent is not available in this company", field="agent")
    values["agent"] = slug


def _fields(values: dict[str, Any], row: CopilotAutomation) -> None:
    if "trigger" in values:
        trigger = str(values["trigger"] or "").strip()
        if not TRIGGER.match(trigger):
            raise invalid(
                "a trigger is an event type such as kadr.candidate.hired", field="trigger"
            )
        row.trigger = trigger
    if "name" in values:
        name = " ".join(str(values["name"] or "").split())[:120]
        if len(name) < 3:
            raise invalid("give the automation a name", field="name")
        row.name = name
    if "instruction" in values:
        instruction = str(values["instruction"] or "").strip()[:2000]
        if len(instruction) < 10:
            raise invalid("tell the copilot what to do in a sentence", field="instruction")
        row.instruction = instruction
    if "locale" in values:
        row.locale = "fa" if values["locale"] == "fa" else "en"
    if "enabled" in values:
        row.enabled = bool(values["enabled"])
    if "agent" in values:
        row.agent = values["agent"] or None


async def create(
    session: AsyncSession, *, org_id: str, user: User, values: dict[str, Any]
) -> CopilotAutomation:
    await _admin(session, org_id, user)
    count = await session.scalar(
        select(func.count())
        .select_from(CopilotAutomation)
        .where(CopilotAutomation.org_id == org_id)
    )
    if (count or 0) >= MAX_PER_ORG:
        raise invalid(f"a company has at most {MAX_PER_ORG} automations")
    values = dict(values)
    await _agent(session, org_id, values)
    now = _now()
    row = CopilotAutomation(
        id=new_id("aut"),
        org_id=org_id,
        owner_id=user.id,
        locale="en",
        enabled=True,
        runs=0,
        created_at=now,
        updated_at=now,
    )
    _fields({"locale": "en", "enabled": True, **values}, row)
    for required in ("trigger", "name", "instruction"):
        if not getattr(row, required, None):
            raise invalid(f"{required} is required", field=required)
    session.add(row)
    await session.flush()
    return row


async def _load(session: AsyncSession, org_id: str, automation_id: str) -> CopilotAutomation:
    row = await session.get(CopilotAutomation, automation_id)
    if row is None or row.org_id != org_id:
        raise not_found("automation")
    return row


async def update(
    session: AsyncSession, *, org_id: str, user: User, automation_id: str, values: dict[str, Any]
) -> CopilotAutomation:
    await _admin(session, org_id, user)
    row = await _load(session, org_id, automation_id)
    values = dict(values)
    await _agent(session, org_id, values)
    _fields(values, row)
    row.updated_at = _now()
    await session.flush()
    return row


async def delete(session: AsyncSession, *, org_id: str, user: User, automation_id: str) -> None:
    await _admin(session, org_id, user)
    await session.delete(await _load(session, org_id, automation_id))
    await session.flush()


def goal_for(row: CopilotAutomation, event: CloudEvent) -> str:
    data = json.dumps(event.data, ensure_ascii=False, default=str)[:EVENT_DATA_LIMIT]
    about = f" about {event.subject}" if event.subject else ""
    return (
        f"{row.instruction}\n\n[Automation “{row.name}”: {event.type}{about} at "
        f"{event.time.isoformat()}; event data {data}]"
    )


async def fire(rt: Runtime, event: CloudEvent) -> list[str]:
    if not event.tenantid:
        return []
    started: list[str] = []
    async with rt.sessionmaker() as session:
        rows = (
            await session.scalars(
                select(CopilotAutomation).where(
                    CopilotAutomation.org_id == event.tenantid,
                    CopilotAutomation.trigger == event.type,
                    CopilotAutomation.enabled.is_(True),
                )
            )
        ).all()
        for row in rows:
            allowed, _ = await rt.limiter.hit(
                f"copilot-automation:{row.id}", limit=MAX_RUNS_PER_HOUR, window_seconds=3600
            )
            if not allowed:
                log.warning("copilot.automation_throttled", automation=row.id, event_id=event.id)
                continue
            owner = await session.get(User, row.owner_id)
            if owner is None or owner.disabled_at is not None:
                continue
            try:
                run = await copilot.start(
                    session,
                    rt,
                    org_id=row.org_id,
                    user=owner,
                    goal=goal_for(row, event),
                    locale=row.locale,
                    automation_id=row.id,
                    agent=row.agent,
                )
            except ProblemError as exc:
                log.warning("copilot.automation_skipped", automation=row.id, error=exc.detail)
                continue
            row.runs += 1
            row.last_run_id = run.id
            row.last_fired_at = _now()
            await session.commit()
            started.append(run.id)
            log.info(
                "copilot.automation_fired", automation=row.id, run=run.id, event_type=event.type
            )
    return started
