import asyncio
from datetime import datetime, timedelta
from typing import Any

import structlog
from pydantic import HttpUrl, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import Ctx, tenant_ctx
from kadr_api.db import system_session
from kadr_api.domain import inclusive
from kadr_api.domain.lifecycle import (
    FAILURE_ALERT_THRESHOLD,
    LIVE_POSTING_STATUSES,
    JobStatus,
    PostingMode,
    PostingStatus,
)
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import CareersSite, Criterion, Job, JobPosting, Location
from kadr_api.schemas.jobs import ChannelChoice
from kadr_api.services import authz
from kadr_api.services.org import settings_dict
from kadr_common.ids import new_id, short_code
from kadr_common.platform import PlatformClient, PlatformError
from kadr_common.text import to_fa_digits

log = structlog.get_logger(__name__)

BOARDS: dict[str, dict[str, Any]] = {
    "jobinja": {"label_fa": "جابینجا", "label_en": "Jobinja", "limit": 4000, "locale": "fa"},
    "jobvision": {"label_fa": "جاب‌ویژن", "label_en": "JobVision", "limit": 4000, "locale": "fa"},
    "e-estekhdam": {
        "label_fa": "ای‌استخدام",
        "label_en": "e-Estekhdam",
        "limit": 3000,
        "locale": "fa",
    },
    "irantalent": {
        "label_fa": "ایران‌تلنت",
        "label_en": "IranTalent",
        "limit": 4000,
        "locale": "fa",
    },
    "quera": {"label_fa": "کوئرا", "label_en": "Quera", "limit": 4000, "locale": "fa"},
    "karboom": {"label_fa": "کاربوم", "label_en": "Karboom", "limit": 3000, "locale": "fa"},
    "divar": {"label_fa": "دیوار", "label_en": "Divar", "limit": 900, "locale": "fa"},
    "linkedin": {"label_fa": "LinkedIn", "label_en": "LinkedIn", "limit": 3000, "locale": "en"},
}

GUIDED_CHECKLIST: dict[str, dict[str, list[str]]] = {
    "default": {
        "en": [
            "Sign in to the board's employer panel",
            "Create a new post and paste the prepared text",
            "Put the tracking link where applicants send their résumé",
            "Click “I posted it” in Kadr and paste the post's link",
        ],
        "fa": [
            "وارد پنل کارفرمایی سایت شوید",
            "آگهی جدید بسازید و متن آماده را بچسبانید",
            "لینک را در بخش «نحوه‌ی ارسال رزومه» بگذارید",
            "در کادر «منتشر کردم» را بزنید و لینک آگهی را وارد کنید",
        ],
    },
    "divar": {
        "en": [
            "Sign in to the company's Divar account",
            "Post in the “Jobs & recruitment” category with the short prepared text",
            "Put the tracking link in the post description",
            "Click “I posted it” in Kadr and paste the post's link",
        ],
        "fa": [
            "وارد حساب دیوار شرکت شوید",
            "آگهی را با متن کوتاه آماده در دسته‌ی «استخدام و کاریابی» ثبت کنید",
            "لینک را در توضیحات آگهی بگذارید",
            "در کادر «منتشر کردم» را بزنید و لینک آگهی را وارد کنید",
        ],
    },
    "linkedin": {
        "en": [
            "Open LinkedIn → Post a job (or share a post from the company page)",
            "Paste the English text and keep the tracking link",
            "Click “I posted it” in Kadr and paste the LinkedIn URL",
        ],
        "fa": [
            "وارد LinkedIn شوید و Job post بسازید (یا در صفحه‌ی شرکت پست بگذارید)",
            "متن انگلیسی را بچسبانید و لینک داخلش را پاک نکنید",
            "در کادر «منتشر کردم» را بزنید و لینک LinkedIn را وارد کنید",
        ],
    },
}


BOARD_LINKS = ("manage_url", "applicants_url")


def board_links(posting: JobPosting) -> dict[str, str]:
    kit = posting.manual_kit or {}
    return {key: str(kit[key]) for key in BOARD_LINKS if kit.get(key)}


async def companion_job(ctx: Ctx, job: Job, posting: JobPosting) -> dict[str, Any]:
    from kadr_api.services import feeds

    site = await careers_site(ctx)
    base = ctx.settings.careers_base_url
    board = posting.channel.split(":")[0]
    known = await feeds.lookups(ctx.session, ctx.tenant, [job.id])
    locale = post_locale(job, board)
    english = locale == "en"
    description = (
        (job.description_en or job.description_fa)
        if english
        else (job.description_fa or job.description_en)
    )
    location = known.locations.get(job.location_id or "")
    visible = job.salary_visible and bool(job.salary_min or job.salary_max)
    criteria = (
        await ctx.session.scalars(
            select(Criterion)
            .where(Criterion.job_id == job.id, Criterion.kind == "must")
            .order_by(Criterion.position)
        )
    ).all()
    org = known.org
    return {
        "id": job.id,
        "title": (job.title_en or job.title) if english else job.title,
        "description": description or "",
        "requirements": [c.text for c in criteria][:8],
        "city": (location.city if location else None) or job.city,
        "employment_type": job.employment_type,
        "remote_type": job.remote_type,
        "seniority": job.seniority,
        "category": known.departments.get(job.department_id or ""),
        "skills": list(known.skills.get(job.id, ())),
        "salary": {
            "min": job.salary_min,
            "max": job.salary_max,
            "currency": job.salary_currency,
            "period": job.salary_period,
        }
        if visible
        else None,
        "headcount": job.headcount,
        "apply_url": tracking_url(ctx, posting.tracking_code),
        "company": (feeds.company_name(org, site, locale) if site else (org.name if org else None)),
        "careers_url": f"{base}/c/{site.slug}/jobs/{job.slug}" if site else None,
        "locale": locale,
    }


def removal_checklist(locale: str, channel_label: str) -> list[str]:
    return [
        f"آگهی را از {channel_label} بردارید"
        if locale == "fa"
        else f"Remove the post from {channel_label}"
    ]


def post_locale(job: Job, board: str) -> str:
    written = {
        "en": bool((job.description_en or "").strip()),
        "fa": bool((job.description_fa or "").strip()),
    }
    preferred = str(BOARDS.get(board, {}).get("locale") or "en")
    if written[preferred] or not any(written.values()):
        return preferred
    return "en" if written["en"] else "fa"


def tracking_url(ctx: Ctx, code: str) -> str:
    return f"{ctx.settings.careers_base_url}/a/{code}"


async def careers_site(ctx: Ctx) -> CareersSite | None:
    return await ctx.session.scalar(select(CareersSite).where(CareersSite.tenant_id == ctx.tenant))


async def careers_job_url(ctx: Ctx, job: Job) -> str | None:
    site = await careers_site(ctx)
    if site is None:
        return None
    if site.custom_domain and site.domain_status == "active":
        return f"https://{site.custom_domain}/jobs/{job.slug}"
    return f"{ctx.settings.careers_base_url}/c/{site.slug}/jobs/{job.slug}"


async def catalog(ctx: Ctx) -> list[dict[str, Any]]:
    try:
        connections = await ctx.platform.connections(ctx.tenant)
        integrations_ok = True
    except PlatformError:
        connections, integrations_ok = [], False
    try:
        org = await ctx.platform.get_org(ctx.tenant)
        verified = org.verified
    except PlatformError:
        verified = False
    en = ctx.locale == "en"
    items: list[dict[str, Any]] = [
        {
            "channel": "resana",
            "label": "Resana" if en else "رسانا",
            "mode": PostingMode.RESANA,
            "available": verified,
            "reason": None if verified else "company_not_verified",
            "connection_id": None,
            "kind": "marketplace",
        },
        {
            "channel": "careers",
            "label": "Careers site" if en else "سایت فرصت‌های شغلی",
            "mode": PostingMode.CAREERS,
            "available": True,
            "reason": None,
            "connection_id": None,
            "kind": "careers",
        },
    ]
    items.extend(
        {
            "channel": f"own_channel:{conn.id}",
            "label": conn.display_name,
            "mode": PostingMode.OWN_CHANNEL,
            "available": conn.status == "active",
            "reason": None if conn.status == "active" else f"connection_{conn.status}",
            "connection_id": conn.id,
            "kind": "messenger",
            "provider": conn.provider,
        }
        for conn in connections
        if conn.kind == "messenger_channel"
    )
    partnered = {c.provider: c for c in connections if c.kind == "job_board" and c.partnership}
    from kadr_api.services import feeds

    board_feeds = await feeds.board_feeds(ctx)
    try:
        browsers: dict[str, Any] | None = await ctx.platform.companion_status(ctx.tenant)
        served = True
    except PlatformError:
        browsers = None
        served = False
    for board, meta in BOARDS.items():
        conn = partnered.get(board)
        if conn is not None:
            items.append(
                {
                    "channel": board,
                    "label": meta["label_en" if en else "label_fa"],
                    "mode": PostingMode.API,
                    "available": conn.status == "active",
                    "reason": None if conn.status == "active" else f"connection_{conn.status}",
                    "connection_id": conn.id,
                    "kind": "job_board",
                    "guided_available": True,
                    "feed": board_feeds.get(board),
                    "companion": browsers,
                    "companion_served": served,
                }
            )
        else:
            items.append(
                {
                    "channel": board,
                    "label": meta["label_en" if en else "label_fa"],
                    "mode": PostingMode.COMPANION if served else PostingMode.GUIDED_MANUAL,
                    "available": True,
                    "reason": None,
                    "connection_id": None,
                    "kind": "job_board",
                    "feed": board_feeds.get(board),
                    "companion": browsers,
                    "companion_served": served,
                }
            )
    if not integrations_ok:
        for item in items:
            if item["mode"] in (PostingMode.OWN_CHANNEL, PostingMode.API):
                item["available"], item["reason"] = False, "integrations_unavailable"
    return items


def allowed_modes(entry: dict[str, Any]) -> set[PostingMode]:
    modes = {PostingMode(entry["mode"])}
    if entry.get("kind") == "job_board":
        modes.add(PostingMode.GUIDED_MANUAL)
        if entry.get("companion_served", False):
            modes.add(PostingMode.COMPANION)
        if entry.get("feed"):
            modes.add(PostingMode.FEED)
    return modes


def _validate_ready(job: Job) -> None:
    missing = [
        name
        for name, ok in (
            ("title", bool(job.title)),
            (
                "description",
                max(
                    len((job.description_en or "").strip()), len((job.description_fa or "").strip())
                )
                >= 30,
            ),
            ("employment_type", bool(job.employment_type)),
            ("location", bool(job.city or job.location_id or job.remote_type == "remote")),
        )
        if not ok
    ]
    if missing:
        raise ProblemError(
            422,
            "validation-error",
            "fill the required fields before publishing",
            missing_fields=missing,
        )


async def publish(
    ctx: Ctx,
    job: Job,
    channels: list[ChannelChoice],
    *,
    scheduled_at: datetime | None = None,
    via_approval: bool = False,
) -> list[JobPosting]:
    if not via_approval:
        await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if job.status in (
        JobStatus.CLOSED,
        JobStatus.FILLED,
        JobStatus.ARCHIVED,
        JobStatus.PENDING_APPROVAL,
    ):
        raise conflict(f"cannot publish a job in status {job.status}")
    settings = await settings_dict(ctx)
    if settings.get("job_approval") and job.approved_version != job.content_version:
        raise ProblemError(409, "job-not-approved")
    open_flags = inclusive.unresolved(job.inclusive_flags, job.inclusive_overrides)
    if open_flags:
        raise ProblemError(422, "unresolved-inclusive-flags", flags=open_flags)
    _validate_ready(job)
    if not channels:
        raise ProblemError(422, "validation-error", "choose at least one channel")
    from kadr_api.services.jobs import ensure_plan_allows_activation

    await ensure_plan_allows_activation(ctx, job)
    available = {c["channel"]: c for c in await catalog(ctx)}
    existing = {
        p.channel: p
        for p in (
            await ctx.session.scalars(select(JobPosting).where(JobPosting.job_id == job.id))
        ).all()
        if p.status in LIVE_POSTING_STATUSES
    }
    created: list[JobPosting] = []
    wants_feed = any(c.mode == "feed" for c in channels)
    if (
        wants_feed
        and "careers" not in existing
        and not any(c.channel == "careers" for c in channels)
    ):
        channels = [*channels, ChannelChoice(channel="careers")]
    for choice in channels:
        key = (
            choice.channel
            if not choice.connection_id or choice.channel != "own_channel"
            else f"own_channel:{choice.connection_id}"
        )
        entry = available.get(key)
        mode = PostingMode(choice.mode or entry["mode"]) if entry else None
        guided = mode in (PostingMode.GUIDED_MANUAL, PostingMode.FEED, PostingMode.COMPANION)
        if entry is None or not (entry["available"] or (guided and entry["kind"] == "job_board")):
            raise ProblemError(
                409,
                "channel-unavailable",
                f"channel {key} is not available",
                channel=key,
                reason=(entry or {}).get("reason"),
            )
        if not (mode is not None):
            raise RuntimeError("invariant violated")
        if mode == PostingMode.API and entry["mode"] != PostingMode.API:
            raise ProblemError(
                409, "channel-unavailable", "API publishing needs a signed partnership", channel=key
            )
        if mode == PostingMode.FEED and not entry.get("feed"):
            raise ProblemError(
                409,
                "channel-unavailable",
                "a feed needs a careers site",
                channel=key,
                reason="careers_site_missing" if entry["kind"] == "job_board" else "no_feed",
            )
        if mode not in allowed_modes(entry):
            raise ProblemError(
                422,
                "validation-error",
                f"channel {key} cannot be published in mode {mode.value}",
                channel=key,
            )
        if key in existing:
            if choice.mode and existing[key].mode != mode.value:
                raise ProblemError(
                    409,
                    "channel-unavailable",
                    f"channel {key} is already published another way; remove it first",
                    channel=key,
                    reason="published_in_other_mode",
                )
            created.append(existing[key])
            continue
        when = choice.scheduled_at or scheduled_at
        posting = JobPosting(
            id=new_id("pub"),
            tenant_id=ctx.tenant,
            job_id=job.id,
            channel=key,
            channel_label=str(entry["label"]),
            mode=mode.value,
            connection_id=entry.get("connection_id"),
            tracking_code=await _unique_code(ctx),
            created_by=ctx.principal.sub,
            scheduled_at=when,
        )
        if mode == PostingMode.CAREERS:
            posting.status = (
                PostingStatus.SCHEDULED if when and when > ctx.now else PostingStatus.PUBLISHED
            )
            posting.url = await careers_job_url(ctx, job)
            posting.posted_at = None if posting.status == PostingStatus.SCHEDULED else ctx.now
        elif mode == PostingMode.FEED:
            posting.status = (
                PostingStatus.SCHEDULED if when and when > ctx.now else PostingStatus.PUBLISHED
            )
            posting.url = entry["feed"]["url"]
            posting.posted_at = None if posting.status == PostingStatus.SCHEDULED else ctx.now
        elif mode == PostingMode.GUIDED_MANUAL:
            posting.status = PostingStatus.AWAITING_MANUAL
            posting.variant_text = plain_text(ctx, job, key, posting.tracking_code)
            posting.text_due_at = ctx.now
            posting.manual_kit = {
                "text": posting.variant_text,
                "tracking_url": tracking_url(ctx, posting.tracking_code),
                "checklist": GUIDED_CHECKLIST.get(key, GUIDED_CHECKLIST["default"])[
                    "fa" if ctx.locale == "fa" else "en"
                ],
            }
        else:
            posting.status = (
                PostingStatus.SCHEDULED if when and when > ctx.now else PostingStatus.QUEUED
            )
            if mode == PostingMode.OWN_CHANNEL:
                posting.variant_text = plain_text(ctx, job, key, posting.tracking_code)
        ctx.session.add(posting)
        created.append(posting)
    await ctx.session.flush()
    first_publish = job.status == JobStatus.DRAFT
    if job.status in (JobStatus.DRAFT, JobStatus.PAUSED):
        job.status = JobStatus.OPEN
    job.published_at = job.published_at or ctx.now
    job.pending_channels = []
    new_ids = [p.id for p in created if p.id not in {e.id for e in existing.values()}]
    for posting in created:
        if posting.id in new_ids and posting.mode in (
            PostingMode.RESANA,
            PostingMode.OWN_CHANNEL,
            PostingMode.API,
            PostingMode.COMPANION,
        ):
            ctx.command(
                "publication_commands",
                job.id,
                {
                    "command": "publish",
                    "job_id": job.id,
                    "publication_id": posting.id,
                    "channel": posting.channel,
                    "mode": posting.mode,
                    "scheduled_at": posting.scheduled_at.isoformat()
                    if posting.scheduled_at
                    else None,
                },
            )
    if first_publish or new_ids:
        ctx.emit("kadr.job.published", await published_event(ctx, job, created))
    ctx.activity("job.published", job_id=job.id, meta={"channels": [p.channel for p in created]})
    ctx.audit("job.published", job.id, {"channels": [p.channel for p in created]})
    job.bump()
    return created


async def public_skills(ctx: Ctx, job: Job) -> list[str]:
    refs = await ctx.session.scalars(
        select(Criterion.skill_ref)
        .where(Criterion.tenant_id == ctx.tenant, Criterion.job_id == job.id)
        .order_by(Criterion.position, Criterion.id)
    )
    return list(dict.fromkeys(ref.strip() for ref in refs if ref and ref.strip()))


def marketplace_salary(job: Job) -> dict[str, Any]:
    visible = job.salary_visible and job.salary_currency == "IRR" and job.salary_period == "monthly"
    return {
        "visible": bool(visible and (job.salary_min or job.salary_max)),
        "min": job.salary_min if visible else None,
        "max": job.salary_max if visible else None,
    }


async def published_event(ctx: Ctx, job: Job, postings: list[JobPosting]) -> dict[str, Any]:
    location = None
    if job.location_id:
        loc = await ctx.session.get(Location, job.location_id)
        location = loc.city if loc else None

    return {
        "job_id": job.id,
        "tenant_id": ctx.tenant,
        "status": "open",
        "title": job.title,
        "location": location or job.city,
        "remote_type": job.remote_type,
        "employment_type": job.employment_type,
        "salary": {
            "min": {"amount": job.salary_min, "currency": job.salary_currency}
            if job.salary_min and job.salary_visible
            else None,
            "max": {"amount": job.salary_max, "currency": job.salary_currency}
            if job.salary_max and job.salary_visible
            else None,
            "period": job.salary_period,
        },
        "skills": await public_skills(ctx, job),
        "channels": sorted({p.channel.split(":")[0] for p in postings}),
        "careers_url": await careers_job_url(ctx, job),
        "published_at": (job.published_at or ctx.now).isoformat(),
    }


async def _unique_code(ctx: Ctx) -> str:
    for _ in range(10):
        code = short_code(6)
        if not await ctx.session.scalar(
            select(JobPosting.id).where(JobPosting.tracking_code == code)
        ):
            return code
    raise ProblemError(500, "conflict", "could not allocate a tracking code")


def _fallback_text(job: Job, channel: str, url: str, limit: int) -> str:
    if post_locale(job, channel) == "en":
        body = job.description_en or job.description_fa
        title = job.title_en or job.title
        salary = ""
        if job.salary_visible and job.salary_min:
            salary = f"\nSalary: from {job.salary_min // 10:,} toman"
        text = f"We're hiring: {title}{' — ' + job.city if job.city else ''}{salary}\n\n{body}"
        tail = f"\n\nApply: {url}"
    else:
        salary = ""
        if job.salary_visible and job.salary_min:
            salary = f"\nحقوق: از {to_fa_digits(f'{job.salary_min // 10:,}')} تومان"
        body = job.description_fa or job.description_en or ""
        text = f"استخدام {job.title}{' — ' + job.city if job.city else ''}{salary}\n\n{body}"
        tail = f"\n\nارسال رزومه: {url}"
    room = max(limit - len(tail), 50)
    if len(text) > room:
        text = text[: room - 1].rstrip() + "…"
    return text + tail


def text_limit(board: str) -> int:
    return int(BOARDS.get(board, {}).get("limit", 1000 if board == "own_channel" else 3000))


def plain_text(ctx: Ctx, job: Job, channel: str, code: str) -> str:
    board = channel.split(":")[0]
    return _fallback_text(job, board, tracking_url(ctx, code), text_limit(board))


async def board_text(platform: PlatformClient, tenant: str, facts: dict[str, Any], url: str) -> str:
    limit = int(facts["limit"])
    res = await platform.ai(
        "prompts/kadr/channel_adapter",
        {**facts, "limit": limit - len(url) - 20},
        org_id=tenant,
    )
    text = str(res.output.get("text", "")).strip()
    if text and url not in text:
        text = f"{text}\n\n{'ارسال رزومه' if facts['locale'] == 'fa' else 'Apply'}: {url}"
    return text[: limit + len(url)]


def text_facts(job: Job, channel: str) -> dict[str, Any]:
    board = channel.split(":")[0]
    return {
        "channel": board,
        "limit": text_limit(board),
        "title": job.title,
        "title_en": job.title_en,
        "city": job.city,
        "remote_type": job.remote_type,
        "description_fa": job.description_fa,
        "description_en": job.description_en,
        "salary": {
            "min": job.salary_min,
            "max": job.salary_max,
            "visible": job.salary_visible,
        },
        "locale": post_locale(job, board),
    }


TEXT_LEASE = timedelta(minutes=10)


async def write_waiting_texts(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, now: datetime
) -> int:
    async with system_session(sessionmaker) as session:
        rows = (
            await session.execute(
                select(JobPosting.id, JobPosting.tenant_id)
                .where(JobPosting.text_due_at <= now)
                .order_by(JobPosting.text_due_at)
                .limit(4)
            )
        ).all()
    done = await asyncio.gather(
        *(_adapt(sessionmaker, platform, tenant, posting_id, now) for posting_id, tenant in rows)
    )
    return sum(done)


async def _adapt(
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    tenant: str,
    posting_id: str,
    now: datetime,
) -> bool:
    async with sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(None, session, tenant, platform)
        posting = (
            await session.scalars(
                select(JobPosting)
                .where(JobPosting.id == posting_id, JobPosting.text_due_at <= now)
                .with_for_update(skip_locked=True)
            )
        ).one_or_none()
        if posting is None:
            return False
        job = await session.get(Job, posting.job_id)
        if job is None or posting.status != PostingStatus.AWAITING_MANUAL:
            posting.text_due_at = None
            return False
        posting.text_due_at = now + TEXT_LEASE
        plain = posting.variant_text
        facts = text_facts(job, posting.channel)
        url = tracking_url(ctx, posting.tracking_code)
    try:
        text = await board_text(platform, tenant, facts, url)
    except PlatformError as exc:
        log.warning("publication.text_unavailable", posting_id=posting_id, status=exc.status)
        text = ""
    async with sessionmaker() as session, session.begin():
        await tenant_ctx(None, session, tenant, platform)
        posting = await session.get(JobPosting, posting_id, with_for_update=True)
        if posting is None:
            return False
        posting.text_due_at = None
        if (
            not text
            or posting.variant_text != plain
            or posting.status != PostingStatus.AWAITING_MANUAL
        ):
            return False
        posting.variant_text = text
        posting.manual_kit = {**(posting.manual_kit or {}), "text": text}
        posting.bump()
    return True


async def get_posting(ctx: Ctx, posting_id: str) -> tuple[JobPosting, Job]:
    posting = await ctx.session.get(JobPosting, posting_id)
    if posting is None or posting.tenant_id != ctx.tenant:
        raise not_found("publication")
    job = await ctx.session.get(Job, posting.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    return posting, job


async def update_posting(
    ctx: Ctx, posting: JobPosting, job: Job, data: dict[str, Any]
) -> JobPosting:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if "variant_text" in data and data["variant_text"] is not None:
        url = tracking_url(ctx, posting.tracking_code)
        text = str(data["variant_text"])
        posting.variant_text = text if url in text else f"{text}\n\n{url}"
        if posting.manual_kit:
            posting.manual_kit = {**posting.manual_kit, "text": posting.variant_text}
    if "scheduled_at" in data:
        if posting.status not in (PostingStatus.SCHEDULED, PostingStatus.QUEUED):
            raise conflict("only scheduled publications can be rescheduled")
        posting.scheduled_at = data["scheduled_at"]
        posting.status = (
            PostingStatus.SCHEDULED
            if posting.scheduled_at and posting.scheduled_at > ctx.now
            else PostingStatus.QUEUED
        )
        ctx.command(
            "publication_commands",
            job.id,
            {
                "command": "publish",
                "job_id": job.id,
                "publication_id": posting.id,
                "channel": posting.channel,
                "mode": posting.mode,
                "scheduled_at": posting.scheduled_at.isoformat() if posting.scheduled_at else None,
            },
        )
    if "expires_at" in data:
        posting.expires_at = data["expires_at"]
    if "cost_amount" in data:
        posting.cost_amount = data["cost_amount"]
    posting.bump()
    ctx.activity("publication.updated", job_id=job.id, ref=posting.id)
    return posting


async def mark_posted(ctx: Ctx, posting: JobPosting, job: Job, url: str) -> JobPosting:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    await ctx.session.refresh(posting, with_for_update=True)
    if posting.mode != PostingMode.GUIDED_MANUAL:
        raise conflict("only guided publications are marked as posted")
    if posting.status == PostingStatus.PUBLISHED and posting.url == url:
        return posting
    if posting.status != PostingStatus.AWAITING_MANUAL or job.status != JobStatus.OPEN:
        raise conflict("this publication is no longer waiting for a manual post")
    try:
        parsed = HttpUrl(url)
    except ValidationError as exc:
        raise ProblemError(422, "validation-error", "Enter the public ad URL") from exc
    if parsed.username or parsed.password:
        raise ProblemError(422, "validation-error", "Enter a URL without credentials")
    posting.status = PostingStatus.PUBLISHED
    posting.external_ref = url
    posting.url = url
    posting.posted_at = ctx.now
    posting.bump()
    ctx.activity(
        "publication.marked_posted",
        job_id=job.id,
        ref=posting.id,
        meta={"channel": posting.channel},
    )
    return posting


async def retry(ctx: Ctx, posting: JobPosting, job: Job) -> JobPosting:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if posting.status != PostingStatus.FAILED:
        raise conflict("only failed publications can be retried")
    posting.status = PostingStatus.QUEUED
    posting.last_error = None
    ctx.command(
        "publication_commands",
        job.id,
        {
            "command": "publish",
            "job_id": job.id,
            "publication_id": posting.id,
            "channel": posting.channel,
            "mode": posting.mode,
            "scheduled_at": None,
        },
    )
    posting.bump()
    return posting


async def remove(ctx: Ctx, posting: JobPosting, job: Job) -> JobPosting:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if posting.status == PostingStatus.REMOVED:
        return posting
    if posting.mode == PostingMode.GUIDED_MANUAL and posting.status == PostingStatus.PUBLISHED:
        posting.manual_kit = {
            **(posting.manual_kit or {}),
            "removal": True,
            "removal_checklist": removal_checklist(ctx.locale, posting.channel_label),
        }
        ctx.notify(
            [job.owner_id],
            "manual_removal",
            notice("manual_removal", job=job_name(job), channel=posting.channel_label),
            link=f"/jobs/{job.id}/publish",
        )
    elif posting.mode in (
        PostingMode.RESANA,
        PostingMode.OWN_CHANNEL,
        PostingMode.API,
        PostingMode.COMPANION,
    ):
        ctx.command(
            "publication_commands",
            job.id,
            {
                "command": "remove",
                "job_id": job.id,
                "publication_id": posting.id,
                "channel": posting.channel,
                "mode": posting.mode,
            },
        )
    posting.status = PostingStatus.REMOVED
    posting.removed_at = ctx.now
    posting.bump()
    ctx.activity("publication.removed", job_id=job.id, ref=posting.id)
    return posting


async def reactivate_careers(ctx: Ctx, job: Job) -> None:
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(
                JobPosting.job_id == job.id, JobPosting.mode == PostingMode.CAREERS
            )
        )
    ).all()
    for posting in rows:
        posting.status = PostingStatus.PUBLISHED
        posting.removed_at = None
    feeds = (
        await ctx.session.scalars(
            select(JobPosting).where(
                JobPosting.job_id == job.id,
                JobPosting.mode == PostingMode.FEED,
                JobPosting.status == PostingStatus.REMOVED,
            )
        )
    ).all()
    for posting in feeds:
        if (posting.manual_kit or {}).get("closed_with_job"):
            posting.status = PostingStatus.PUBLISHED
            posting.removed_at = None
            posting.manual_kit = None


async def close_postings_locally(ctx: Ctx, job: Job) -> None:
    rows = (await ctx.session.scalars(select(JobPosting).where(JobPosting.job_id == job.id))).all()
    for posting in rows:
        if posting.mode == PostingMode.CAREERS and posting.status in LIVE_POSTING_STATUSES:
            posting.status = PostingStatus.REMOVED
            posting.removed_at = ctx.now
        elif posting.mode == PostingMode.FEED and posting.status in LIVE_POSTING_STATUSES:
            posting.status = PostingStatus.REMOVED
            posting.removed_at = ctx.now
            posting.manual_kit = {"closed_with_job": True}
        elif (
            posting.mode == PostingMode.GUIDED_MANUAL and posting.status == PostingStatus.PUBLISHED
        ):
            posting.manual_kit = {
                **(posting.manual_kit or {}),
                "removal": True,
                "removal_checklist": removal_checklist(ctx.locale, posting.channel_label),
            }
        elif (
            posting.mode == PostingMode.GUIDED_MANUAL
            and posting.status == PostingStatus.AWAITING_MANUAL
        ):
            posting.status = PostingStatus.REMOVED
            posting.removed_at = ctx.now


async def apply_status_update(ctx: Ctx, posting: JobPosting, data: dict[str, Any]) -> JobPosting:
    status = data.get("status")
    if status:
        posting.status = status
    if status == PostingStatus.FAILED:
        posting.failure_count += 1
        posting.last_error = str(data.get("error") or "unknown error")[:500]
        job = await ctx.session.get(Job, posting.job_id)
        if job is not None and posting.failure_count >= FAILURE_ALERT_THRESHOLD:
            ctx.notify(
                [job.owner_id],
                "channel_failed",
                notice("channel_failed", job=job_name(job), channel=posting.channel_label),
                posting.last_error,
                link=f"/jobs/{job.id}/publish",
            )
    elif status == PostingStatus.PUBLISHED:
        posting.failure_count = 0
        posting.posted_at = posting.posted_at or ctx.now
        posting.last_error = None
    elif status == PostingStatus.REMOVED and not data.get("error"):
        posting.last_error = None
    if data.get("url"):
        posting.url = str(data["url"])[:2000]
    if data.get("external_ref"):
        posting.external_ref = str(data["external_ref"])[:200]
    if not status and data.get("error"):
        posting.last_error = str(data["error"])[:500]
    links = {
        k: str(v)[:2000]
        for k, v in (data.get("links") or {}).items()
        if k in BOARD_LINKS and str(v or "").startswith(("https://", "http://"))
    }
    if links:
        posting.manual_kit = {**(posting.manual_kit or {}), **links}
    stats = data.get("stats") or {}
    for field in ("views", "clicks", "applies"):
        if field in stats:
            setattr(posting, field, max(int(stats[field]), getattr(posting, field)))
    if data.get("resana_job_id"):
        job = await ctx.session.get(Job, posting.job_id)
        if job is not None:
            job.resana_job_id = str(data["resana_job_id"])
    posting.bump()
    ctx.push_live(
        "publication", job_id=posting.job_id, publication_id=posting.id, status=posting.status
    )
    return posting
