from datetime import UTC, date, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import ColumnElement, and_, false, func, select, text, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import InstrumentedAttribute

from kadr_api.context import Ctx
from kadr_api.domain.lifecycle import CORE_STATUS, DEFAULT_PIPELINE, StageCategory
from kadr_api.domain.messaging import DEFAULT_TEMPLATES
from kadr_api.domain.permissions import Role
from kadr_api.errors import ProblemError
from kadr_api.models import (
    CareersSite,
    Holiday,
    Job,
    Member,
    MessageTemplate,
    OfferTemplate,
    Org,
    OrgSettings,
    Pipeline,
    RejectionReason,
    Stage,
    UserSettings,
)
from kadr_common.ids import new_id
from kadr_common.jalali import gregorian_to_jalali
from kadr_common.platform import PlatformClient, PlatformError
from kadr_common.text import compact_key

log = structlog.get_logger(__name__)

DEFAULT_SETTINGS: dict[str, Any] = {
    "default_locale": "en",
    "timezone": "Asia/Tehran",
    "working_hours": {
        "0": ["09:00", "17:00"],
        "1": ["09:00", "17:00"],
        "2": ["09:00", "17:00"],
        "3": ["09:00", "17:00"],
        "4": ["09:00", "17:00"],
        "5": ["09:00", "13:00"],
    },
    "official_holidays": True,
    "job_approval": False,
    "job_approver_ids": [],
    "offer_approval": True,
    "offer_approver_ids": [],
    "offer_approval_steps": [],
    "pay_statistics": True,
    "auto_video_links": True,
    "video_meeting_base": None,
    "interviewer_weekly_limit": 0,
    "earlier_applicants": True,
    "auto_screen": True,
    "anonymous_review": True,
    "hide_university": False,
    "hm_can_reject": False,
    "auto_ack": True,
    "rejection_timing": "next_business_morning",
    "still_reviewing_days": 14,
    "candidate_silent_days": 5,
    "sms_quiet_hours": ["21:00", "08:00"],
    "sms_quiet_friday": True,
    "scheduling_link_hours": 72,
    "offer_deadline_days": 7,
    "scorecard_deadline_hours": 24,
    "new_stage_sla_hours": 72,
    "show_salary": True,
    "self_id_form": True,
    "retention": {"rejected_months": 12, "pool_months": 24, "hired_export_days": 90},
    "job_feeds": {"linkedin_company_id": None, "poster_email": None},
}

DEFAULT_USER_SETTINGS: dict[str, Any] = {
    "locale": "en",
    "calendar": "gregorian",
    "default_view": "kanban",
    "calendar_connection_id": None,
    "signature": "",
}

REJECTION_REASONS: tuple[tuple[str, str, str, bool], ...] = (
    (
        "skills_mismatch",
        "مهارت‌ها با نیاز موقعیت هم‌خوان نبود",
        "Skills did not match the role",
        True,
    ),
    ("experience_level", "سطح سابقه با موقعیت هم‌خوان نبود", "Experience level did not match", True),
    ("position_filled", "موقعیت پر شد", "Position filled", True),
    (
        "salary_expectation",
        "انتظار حقوقی با بودجه هم‌خوان نبود",
        "Salary expectation mismatch",
        True,
    ),
    (
        "location_availability",
        "محل یا زمان همکاری هم‌خوان نبود",
        "Location or availability mismatch",
        True,
    ),
    ("interview_performance", "نتیجه‌ی مصاحبه", "Interview outcome", False),
    ("withdrew_interest", "کاندید ادامه نداد", "Candidate stopped responding", False),
    ("duplicate", "درخواست تکراری", "Duplicate application", False),
    ("other", "سایر", "Other", False),
)

OFFER_TEMPLATE_EN = """<article dir="ltr" lang="en">
<h1>Job offer</h1>
<p>Dear {{candidate.first_name}},</p>
<p>We are delighted to offer you the position of <strong>{{job.title}}</strong> at {{org.name}}.</p>
<table>
<tr><th>Employment type</th><td>{{offer.employment_type_label}}</td></tr>
<tr><th>Start date</th><td>{{offer.start_date_label}}</td></tr>
<tr><th>Monthly salary</th><td>{{offer.amount_label}}</td></tr>
<tr><th>Probation</th><td>{{offer.probation_label}}</td></tr>
<tr><th>Benefits</th><td>{{offer.benefits}}</td></tr>
</table>
<p>Please reply through your secure link by {{offer.expires_label}}.</p>
<p>Kind regards,<br>{{org.name}}</p>
</article>"""

OFFER_TEMPLATE_FA = """<article dir="rtl" lang="fa">
<h1>پیشنهاد همکاری</h1>
<p>{{candidate.first_name}} عزیز،</p>
<p>خوشحالیم که پیشنهاد همکاری {{org.name}} را برای موقعیت <strong>«{{job.title}}»</strong> به شما ارائه کنیم.</p>
<table>
<tr><th>نوع همکاری</th><td>{{offer.employment_type_label}}</td></tr>
<tr><th>تاریخ شروع</th><td>{{offer.start_date_label}}</td></tr>
<tr><th>حقوق ماهانه</th><td>{{offer.amount_label}}</td></tr>
<tr><th>دوره‌ی آزمایشی</th><td>{{offer.probation_label}}</td></tr>
<tr><th>مزایا</th><td>{{offer.benefits}}</td></tr>
</table>
<p>لطفاً تا {{offer.expires_label}} پاسخ خود را از لینک امن ثبت کنید.</p>
<p>با احترام،<br>{{org.name}}</p>
</article>"""


ORG_REFRESH = timedelta(minutes=10)


async def refresh_org(ctx: Ctx, org: Org) -> Org:
    try:
        core = await ctx.platform.get_org(ctx.tenant)
    except PlatformError:
        return org
    org.name = core.name
    org.name_en = core.name_en
    org.slug = core.slug
    org.plan = core.plan
    org.logo_url = core.logo_url
    org.verified = core.verified
    org.updated_at = ctx.now
    return org


async def ensure_org(ctx: Ctx) -> Org:
    org = await ctx.session.get(Org, ctx.tenant)
    if org is not None:
        if org.updated_at is None or ctx.now - org.updated_at > ORG_REFRESH:
            await refresh_org(ctx, org)
        return org
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"kadr-org:{ctx.tenant}"}
    )
    org = await ctx.session.scalar(
        select(Org).where(Org.id == ctx.tenant).execution_options(populate_existing=True)
    )
    if org is not None:
        return org
    try:
        core = await ctx.platform.get_org(ctx.tenant)
        name, name_en, slug, plan, logo, verified = (
            core.name,
            core.name_en,
            core.slug,
            core.plan,
            core.logo_url,
            core.verified,
        )
    except PlatformError:
        name, name_en, slug, plan, logo, verified = (
            ctx.tenant,
            None,
            ctx.tenant.lower().replace("_", "-"),
            "free",
            None,
            False,
        )
    org = Org(
        id=ctx.tenant,
        tenant_id=ctx.tenant,
        name=name,
        name_en=name_en,
        slug=slug,
        plan=plan,
        logo_url=logo,
        verified=verified,
    )
    ctx.session.add(org)
    lang = ctx.locale
    ctx.session.add(
        OrgSettings(
            id=ctx.tenant, tenant_id=ctx.tenant, data={**DEFAULT_SETTINGS, "default_locale": lang}
        )
    )
    await _seed_pipeline(ctx, lang)
    for position, (code, fa, en, facing) in enumerate(REJECTION_REASONS):
        ctx.session.add(
            RejectionReason(
                id=new_id("rej"),
                tenant_id=ctx.tenant,
                code=code,
                label_fa=fa,
                label_en=en,
                candidate_facing=facing,
                position=position,
            )
        )
    for tpl in DEFAULT_TEMPLATES:
        ctx.session.add(
            MessageTemplate(
                id=new_id("mt"),
                tenant_id=ctx.tenant,
                kind=tpl["kind"],
                channel=tpl["channel"],
                locale=tpl["locale"],
                name=f"{tpl['kind']} · {tpl['channel']}",
                subject=tpl["subject"] or None,
                body=tpl["body"],
                is_default=True,
            )
        )
    for locale, template_name, body in (
        ("en", "Standard offer", OFFER_TEMPLATE_EN),
        ("fa", "قالب استاندارد آفر", OFFER_TEMPLATE_FA),
    ):
        ctx.session.add(
            OfferTemplate(
                id=new_id("tpl"),
                tenant_id=ctx.tenant,
                name=template_name,
                locale=locale,
                body_html=body,
            )
        )
    ctx.session.add(
        CareersSite(
            id=new_id("site"),
            tenant_id=ctx.tenant,
            slug=await _free_slug(ctx, slug),
            draft=default_site(name, name_en),
        )
    )
    await ctx.session.flush()
    await sync_members(ctx)
    await sync_holidays(ctx.session, ctx.platform, gregorian_to_jalali(ctx.now.date()).year)
    return org


def default_site(name: str, name_en: str | None = None) -> dict[str, Any]:
    english = name_en or name
    return {
        "theme": {"accent": "#38BDF8", "logo_url": None, "font": "vazirmatn", "mode": "light"},
        "headline": {"fa": f"در {name} با ما بساز", "en": f"Build with us at {english}"},
        "intro": {
            "fa": "ما تیمی کوچک و جاه‌طلبیم که محصولاتی می‌سازیم که هر روز به کار آدم‌ها می‌آید.",
            "en": "We are a small, ambitious team building products people rely on every day.",
        },
        "benefits": [
            {"fa": "بیمه‌ی تکمیلی", "en": "Supplementary health insurance"},
            {"fa": "ساعت کاری منعطف", "en": "Flexible working hours"},
            {"fa": "بودجه‌ی آموزش", "en": "Learning budget"},
        ],
        "team": [],
        "faq": [
            {
                "q": {
                    "fa": "فرایند استخدام چند مرحله است؟",
                    "en": "How many steps does hiring take?",
                },
                "a": {
                    "fa": "معمولاً یک تماس اولیه، یک مصاحبه‌ی فنی و یک گفت‌وگوی نهایی.",
                    "en": "Usually a first call, a technical interview and a final conversation.",
                },
            }
        ],
        "sections": ["intro", "benefits", "jobs", "faq"],
    }


async def _free_slug(ctx: Ctx, base: str) -> str:
    slug = (
        "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in base.lower()).strip("-")
        or "company"
    )
    candidate, n = slug, 1
    while await ctx.session.scalar(select(CareersSite.id).where(CareersSite.slug == candidate)):
        n += 1
        candidate = f"{slug}-{n}"
    return candidate


async def _seed_pipeline(ctx: Ctx, lang: str = "en") -> Pipeline:
    pipe = Pipeline(
        id=new_id("pipe"),
        tenant_id=ctx.tenant,
        name=PIPELINE_NAMES["fa" if lang == "fa" else "en"],
        is_template=True,
        is_default=True,
    )
    ctx.session.add(pipe)
    for position, spec in enumerate(DEFAULT_PIPELINE):
        ctx.session.add(
            Stage(
                id=new_id("stg"),
                tenant_id=ctx.tenant,
                pipeline_id=pipe.id,
                name=spec.name_fa,
                name_en=spec.name_en,
                position=position,
                category=spec.category.value,
                core_status=CORE_STATUS[spec.category],
                sla_hours=spec.sla_hours,
                anonymous=spec.category == StageCategory.SCREEN,
                kit=_default_kit(spec.key, lang),
            )
        )
    return pipe


KITS: dict[str, dict[str, dict[str, Any]]] = {
    "en": {
        "phone": {
            "duration_min": 30,
            "questions": [
                "Walk me through your career so far",
                "Why this role?",
                "Salary expectations and start date",
            ],
            "attributes": [
                {
                    "name": "Motivation and fit",
                    "guidance": "4: clear, relevant motivation; 1: unrelated",
                },
                {"name": "Communication", "guidance": "4: clear and structured; 1: vague"},
            ],
        },
        "technical": {
            "duration_min": 60,
            "questions": [
                "Design a high-traffic service",
                "Tell us about a hard production bug you fixed",
                "Review a sample piece of code",
            ],
            "attributes": [
                {
                    "name": "Technical depth",
                    "guidance": "4: explains decisions and their trade-offs",
                },
                {
                    "name": "Problem solving",
                    "guidance": "4: breaks the problem down and tests assumptions",
                },
                {"name": "Code quality", "guidance": "4: readable, testable, simple"},
            ],
        },
        "final": {
            "duration_min": 45,
            "questions": ["Teamwork and resolving disagreements", "Goals for the first six months"],
            "attributes": [
                {
                    "name": "Collaboration",
                    "guidance": "4: concrete examples of working with others",
                },
                {"name": "Ownership", "guidance": "4: takes responsibility for outcomes"},
            ],
        },
    },
    "fa": {
        "phone": {
            "duration_min": 30,
            "questions": ["از مسیر کاری‌تان بگویید", "چرا این موقعیت؟", "انتظار حقوقی و زمان شروع"],
            "attributes": [
                {
                    "name": "انگیزه و تناسب با نقش",
                    "guidance": "۴: انگیزه‌ی روشن و مرتبط؛ ۱: نامرتبط",
                },
                {"name": "ارتباط", "guidance": "۴: روشن و ساختاریافته؛ ۱: مبهم"},
            ],
        },
        "technical": {
            "duration_min": 60,
            "questions": [
                "طراحی یک سرویس با بار بالا",
                "تجربه‌ی رفع یک باگ سخت در production",
                "مرور کد نمونه",
            ],
            "attributes": [
                {"name": "عمق فنی", "guidance": "۴: تصمیم‌ها را با trade-off توضیح می‌دهد"},
                {"name": "حل مسئله", "guidance": "۴: مسئله را می‌شکند و فرض‌ها را می‌سنجد"},
                {"name": "کیفیت کد", "guidance": "۴: خوانا، تست‌پذیر، ساده"},
            ],
        },
        "final": {
            "duration_min": 45,
            "questions": ["همکاری در تیم و حل اختلاف", "اهداف ۶ ماه اول"],
            "attributes": [
                {"name": "همکاری تیمی", "guidance": "۴: مثال‌های مشخص از همکاری"},
                {"name": "مالکیت", "guidance": "۴: مسئولیت نتیجه را می‌پذیرد"},
            ],
        },
    },
}

PIPELINE_NAMES = {"en": "Standard pipeline", "fa": "فرایند جذب معمولی"}


def _default_kit(key: str, lang: str = "en") -> dict[str, Any] | None:
    return KITS["fa" if lang == "fa" else "en"].get(key)


async def org_locale(ctx: Ctx) -> str:
    data = await settings_dict(ctx)
    return "fa" if data.get("default_locale") == "fa" else "en"


async def sync_members(ctx: Ctx) -> list[Member]:
    try:
        members = await ctx.platform.org_members(ctx.tenant)
    except PlatformError:
        return list(
            (await ctx.session.scalars(select(Member).where(Member.tenant_id == ctx.tenant))).all()
        )
    existing = {
        m.user_id: m
        for m in (
            await ctx.session.scalars(select(Member).where(Member.tenant_id == ctx.tenant))
        ).all()
    }
    now = datetime.now(UTC)
    seen = set()
    for core in members:
        seen.add(core.user_id)
        row = existing.get(core.user_id)
        if row is None:
            row = Member(
                id=f"{ctx.tenant}:{core.user_id}",
                tenant_id=ctx.tenant,
                user_id=core.user_id,
                name=core.name,
                role=core.role,
                synced_at=now,
            )
            ctx.session.add(row)
            existing[core.user_id] = row
        row.name, row.email, row.role, row.synced_at, row.active = (
            core.name,
            core.email,
            core.role,
            now,
            True,
        )
    for user_id, row in existing.items():
        if user_id not in seen:
            row.active = False
    return [m for m in existing.values() if m.active]


async def sync_holidays(session: Any, platform: PlatformClient, jalali_year: int) -> int:
    have = await session.scalar(
        select(Holiday.id)
        .where(Holiday.tenant_id.is_(None), Holiday.jalali_year == jalali_year)
        .limit(1)
    )
    if have:
        return 0
    found: dict[str, Any] = {}
    try:
        for year in (jalali_year + 621, jalali_year + 622):
            for item in await platform.holidays(year):
                if item.jalali[:4] == str(jalali_year):
                    found.setdefault(item.date, item)
    except PlatformError:
        return 0
    for item in found.values():
        session.add(
            Holiday(
                id=new_id("hol"),
                tenant_id=None,
                day=date.fromisoformat(item.date),
                title=item.title,
                title_en=item.title_en,
                source="official",
                jalali_year=jalali_year,
            )
        )
    await session.flush()
    return len(found)


async def org_settings(ctx: Ctx) -> OrgSettings:
    row = await ctx.session.get(OrgSettings, ctx.tenant)
    if row is None:
        await ensure_org(ctx)
        row = await ctx.session.get(OrgSettings, ctx.tenant)
    if not (row is not None):
        raise RuntimeError("invariant violated")
    return row


async def settings_dict(ctx: Ctx) -> dict[str, Any]:
    if "org_settings" not in ctx.cache:
        row = await org_settings(ctx)
        ctx.cache["org_settings"] = {**DEFAULT_SETTINGS, **row.data}
    value: dict[str, Any] = ctx.cache["org_settings"]
    return value


async def user_settings(
    ctx: Ctx, user_id: str | None = None, *, for_update: bool = False
) -> UserSettings:
    uid = user_id or ctx.principal.sub
    query = select(UserSettings).where(
        UserSettings.tenant_id == ctx.tenant, UserSettings.user_id == uid
    )
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await ctx.session.scalar(query)
    if row is not None:
        return row

    # Several panels can open on a member's first visit. Let PostgreSQL arbitrate
    # the insert, then read the winning row without replacing any saved preferences.
    await ctx.session.execute(
        insert(UserSettings)
        .values(
            id=f"{ctx.tenant}:{uid}",
            tenant_id=ctx.tenant,
            user_id=uid,
            data=dict(DEFAULT_USER_SETTINGS),
        )
        .on_conflict_do_nothing()
    )
    return (await ctx.session.scalars(query)).one()


async def members_by_id(ctx: Ctx) -> dict[str, Member]:
    if "members" not in ctx.cache:
        rows = (
            await ctx.session.scalars(select(Member).where(Member.tenant_id == ctx.tenant))
        ).all()
        ctx.cache["members"] = {m.user_id: m for m in rows}
    value: dict[str, Member] = ctx.cache["members"]
    return value


async def approvers(ctx: Ctx, key: str) -> list[str]:
    data = await settings_dict(ctx)
    members = await members_by_id(ctx)
    ids = [str(i) for i in data.get(key) or [] if str(i) in members and members[str(i)].active]
    if ids:
        return ids
    owners = [m.user_id for m in members.values() if m.active and m.role == Role.OWNER]
    return owners or [m.user_id for m in members.values() if m.active and m.role == Role.ADMIN]


async def holidays_between(ctx: Ctx, start: date, end: date) -> set[date]:
    data = await settings_dict(ctx)
    rows = (
        await ctx.session.scalars(
            select(Holiday).where(
                Holiday.day >= start,
                Holiday.day <= end,
                (Holiday.tenant_id == ctx.tenant)
                | (Holiday.tenant_id.is_(None) if data.get("official_holidays", True) else false()),
            )
        )
    ).all()
    return {h.day for h in rows}


def search_compact_for(*parts: str | None) -> str:
    return " ".join(compact_key(p) for p in parts if p)


def found_in(column: ColumnElement[Any] | InstrumentedAttribute[str], q: str) -> Any:
    stored = func.translate(column, "آ", "ا")
    words = [key.replace("آ", "ا") for word in q.split() if (key := compact_key(word))]
    return and_(true(), *(stored.contains(word, autoescape=True) for word in words))


def job_title_matches(q: str) -> ColumnElement[bool]:
    if not compact_key(q):
        return false()
    return and_(found_in(Job.search_compact, q))


def require_org_ready(org: Org | None) -> Org:
    if org is None:
        raise ProblemError(404, "not-found", "organisation is not provisioned in Kadr")
    return org
