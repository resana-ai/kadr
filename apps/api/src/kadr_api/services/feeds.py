import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.context import Ctx
from kadr_api.domain import feeds as formats
from kadr_api.domain.feeds import FeedJob
from kadr_api.domain.lifecycle import JobStatus, PostingMode, PostingStatus
from kadr_api.errors import not_found
from kadr_api.models import (
    CareersSite,
    Criterion,
    Department,
    FeedRead,
    Job,
    JobPosting,
    Location,
    Org,
    OrgSettings,
)
from kadr_api.services.publishing import BOARDS, post_locale

RSS_NAME = "jobs"
LISTING_DAYS = 60
DEFAULT_FEED_SETTINGS: dict[str, Any] = {"linkedin_company_id": None, "poster_email": None}
CONTENT_TYPES = {
    "xml": "application/xml; charset=utf-8",
    "json": "application/json; charset=utf-8",
    "rss": "application/rss+xml; charset=utf-8",
}


@dataclass(frozen=True, slots=True)
class Feed:
    board: str
    kind: str
    body: str
    content_type: str
    jobs: int
    etag: str
    changed_at: datetime


def site_url(careers_base: str, site: CareersSite) -> str:
    if site.custom_domain and site.domain_status == "active":
        return f"https://{site.custom_domain}"
    return f"{careers_base}/c/{site.slug}"


def job_url(careers_base: str, site: CareersSite, job: Job) -> str:
    return f"{site_url(careers_base, site)}/jobs/{job.slug}"


def feed_url(careers_base: str, site: CareersSite, name: str, kind: str) -> str:
    return f"{careers_base}/feeds/{site.slug}/{name}.{kind}"


def dialect(board: str) -> str:
    return "linkedin" if board == "linkedin" else "jobs-xml"


def parse_name(name: str) -> tuple[str, str]:
    board, _, kind = name.rpartition(".")
    if (board == RSS_NAME and kind == "rss") or (board in BOARDS and kind in ("xml", "json")):
        return board, kind
    raise not_found("feed")


def validate_settings(stored: dict[str, Any], patch: Any) -> dict[str, Any]:
    if not isinstance(patch, dict) or set(patch) - set(DEFAULT_FEED_SETTINGS):
        raise ValueError("job_feeds accepts linkedin_company_id and poster_email")
    merged = {**DEFAULT_FEED_SETTINGS, **stored, **patch}
    for key, value in merged.items():
        if isinstance(value, str):
            merged[key] = value.strip() or None
    company_id, email = merged["linkedin_company_id"], merged["poster_email"]
    if company_id is not None and not (
        isinstance(company_id, str) and company_id.isdigit() and len(company_id) <= 20
    ):
        raise ValueError("linkedin_company_id is the numeric id of the LinkedIn page")
    if email is not None and not (
        isinstance(email, str)
        and 5 <= len(email) <= 254
        and email.count("@") == 1
        and " " not in email
        and "." in email.rsplit("@", 1)[1]
    ):
        raise ValueError("poster_email is not an email address")
    if email is not None:
        merged["poster_email"] = email.lower()
    return merged


async def feed_settings(session: AsyncSession, tenant_id: str) -> dict[str, Any]:
    row = await session.scalar(select(OrgSettings).where(OrgSettings.tenant_id == tenant_id))
    stored = (row.data.get("job_feeds") if row else None) or {}
    return {**DEFAULT_FEED_SETTINGS, **stored}


def company_name(org: Org | None, site: CareersSite, locale: str) -> str:
    if org is None:
        return site.slug
    return (org.name_en or org.name) if locale == "en" else org.name


async def _rows(
    session: AsyncSession, tenant_id: str, now: datetime, board: str | None
) -> list[tuple[Job, JobPosting]]:
    careers_live = (
        select(JobPosting.id)
        .where(
            JobPosting.job_id == Job.id,
            JobPosting.mode == PostingMode.CAREERS,
            JobPosting.status == PostingStatus.PUBLISHED,
        )
        .correlate(Job)
        .exists()
    )
    if board == RSS_NAME:
        mine = JobPosting.mode == PostingMode.CAREERS
    elif board is None:
        mine = JobPosting.mode == PostingMode.FEED
    else:
        mine = (JobPosting.mode == PostingMode.FEED) & (JobPosting.channel == board)
    found = (
        await session.execute(
            select(Job, JobPosting)
            .join(JobPosting, JobPosting.job_id == Job.id)
            .where(
                Job.tenant_id == tenant_id,
                Job.status == JobStatus.OPEN,
                Job.confidential.is_(False),
                mine,
                JobPosting.status == PostingStatus.PUBLISHED,
                JobPosting.expires_at.is_(None) | (JobPosting.expires_at > now),
                careers_live,
            )
            .order_by(Job.published_at.desc(), Job.id, JobPosting.created_at)
        )
    ).all()
    seen: set[tuple[str, str]] = set()
    rows: list[tuple[Job, JobPosting]] = []
    for job, posting in found:
        key = (job.id, posting.channel)
        if key not in seen:
            seen.add(key)
            rows.append((job, posting))
    return rows


@dataclass(frozen=True, slots=True)
class Lookups:
    org: Org | None
    departments: dict[str, str]
    locations: dict[str, Location]
    skills: dict[str, tuple[str, ...]]


async def lookups(session: AsyncSession, tenant_id: str, job_ids: list[str]) -> Lookups:
    departments = {
        d.id: d.name
        for d in (
            await session.scalars(select(Department).where(Department.tenant_id == tenant_id))
        ).all()
    }
    locations = {
        loc.id: loc
        for loc in (
            await session.scalars(select(Location).where(Location.tenant_id == tenant_id))
        ).all()
    }
    skills: dict[str, list[str]] = {}
    if job_ids:
        criteria = (
            await session.scalars(
                select(Criterion)
                .where(Criterion.job_id.in_(job_ids), Criterion.skill_ref.is_not(None))
                .order_by(Criterion.job_id, Criterion.position)
            )
        ).all()
        for row in criteria:
            found = skills.setdefault(row.job_id, [])
            if row.skill_ref and row.skill_ref not in found:
                found.append(row.skill_ref)
    return Lookups(
        org=await session.get(Org, tenant_id),
        departments=departments,
        locations=locations,
        skills={k: tuple(v) for k, v in skills.items()},
    )


def feed_job(
    job: Job,
    posting: JobPosting,
    *,
    board: str,
    site: CareersSite,
    careers_base: str,
    known: Lookups,
) -> FeedJob:
    tracked = board != RSS_NAME
    locale = post_locale(job, board if tracked else "careers")
    english = locale == "en"
    description = (
        (job.description_en or job.description_fa)
        if english
        else (job.description_fa or job.description_en)
    )
    listed = posting.posted_at or job.published_at or job.created_at
    url = job_url(careers_base, site, job)
    location = known.locations.get(job.location_id or "")
    visible = job.salary_visible and bool(job.salary_min or job.salary_max)
    return FeedJob(
        id=job.id,
        title=(job.title_en or job.title) if english else job.title,
        description=description or "",
        locale=locale,
        url=url,
        apply_url=f"{careers_base}/a/{posting.tracking_code}" if tracked else url,
        direct_url=f"{url}?t={posting.tracking_code}" if tracked else url,
        tracking_code=posting.tracking_code,
        company=company_name(known.org, site, locale),
        published_at=listed,
        city=(location.city if location else None) or job.city,
        remote_type=job.remote_type,
        employment_type=job.employment_type,
        department=known.departments.get(job.department_id or ""),
        seniority=job.seniority,
        skills=known.skills.get(job.id, ()),
        salary_min=job.salary_min if visible else None,
        salary_max=job.salary_max if visible else None,
        salary_currency=job.salary_currency,
        salary_period=job.salary_period,
        expires_at=posting.expires_at or listed + timedelta(days=LISTING_DAYS),
        updated_at=max(job.updated_at, posting.updated_at),
    )


async def jobs_for(
    session: AsyncSession, careers_base: str, site: CareersSite, board: str, now: datetime
) -> list[FeedJob]:
    rows = await _rows(session, site.tenant_id, now, board)
    known = await lookups(session, site.tenant_id, [job.id for job, _ in rows])
    return [
        feed_job(job, posting, board=board, site=site, careers_base=careers_base, known=known)
        for job, posting in rows
    ]


async def build(
    session: AsyncSession, careers_base: str, site: CareersSite, name: str, now: datetime
) -> Feed:
    board, kind = parse_name(name)
    jobs = await jobs_for(session, careers_base, site, board, now)
    org = await session.get(Org, site.tenant_id)
    home = site_url(careers_base, site)
    locale = "en" if board == RSS_NAME else str(BOARDS[board]["locale"])
    if kind == "xml" and board == "linkedin":
        jobs = [job for job in jobs if not formats.linkedin_problems(job)]
    changed = max([site.updated_at, *(job.updated_at for job in jobs if job.updated_at)])
    if kind == "rss":
        company = company_name(org, site, "en")
        body = formats.rss(
            title=f"{company} — open roles",
            link=home,
            self_url=feed_url(careers_base, site, RSS_NAME, "rss"),
            description=f"Open roles at {company}",
            language="en",
            built_at=changed,
            jobs=jobs,
        )
    elif kind == "json":
        body = json.dumps(
            formats.json_feed(
                board=board,
                company=company_name(org, site, locale),
                site_url=home,
                built_at=changed,
                jobs=jobs,
            ),
            ensure_ascii=False,
        )
    elif board == "linkedin":
        config = await feed_settings(session, site.tenant_id)
        body = formats.linkedin_xml(
            publisher=company_name(org, site, "en"),
            publisher_url=home,
            built_at=changed,
            jobs=jobs,
            company_id=config["linkedin_company_id"],
            poster_email=config["poster_email"],
        )
    else:
        body = formats.generic_xml(
            publisher=company_name(org, site, locale),
            publisher_url=home,
            built_at=changed,
            jobs=jobs,
        )
    return Feed(
        board=board,
        kind=kind,
        body=body,
        content_type=CONTENT_TYPES[kind],
        jobs=len(jobs),
        etag=f'"{hashlib.sha256(body.encode()).hexdigest()[:32]}"',
        changed_at=changed,
    )


async def record_read(ctx: Ctx, feed: Feed, agent: str) -> None:
    key = hashlib.sha256(f"{ctx.tenant}:{feed.board}".encode()).hexdigest()[:30]
    await ctx.session.execute(
        insert(FeedRead)
        .values(
            id=f"fdr_{key}",
            tenant_id=ctx.tenant,
            board=feed.board,
            reads=1,
            jobs=feed.jobs,
            last_read_at=ctx.now,
            last_agent=agent[:200],
        )
        .on_conflict_do_update(
            index_elements=[FeedRead.tenant_id, FeedRead.board],
            set_={
                "reads": FeedRead.reads + 1,
                "jobs": feed.jobs,
                "last_read_at": ctx.now,
                "last_agent": agent[:200],
            },
        )
    )


async def published_site(ctx: Ctx) -> CareersSite | None:
    site: CareersSite | None = await ctx.session.scalar(
        select(CareersSite).where(CareersSite.tenant_id == ctx.tenant)
    )
    return None if site is None or site.suspended else site


def _read_view(read: FeedRead | None) -> dict[str, Any]:
    return {
        "reads": read.reads if read else 0,
        "last_read_at": read.last_read_at if read else None,
        "last_agent": (read.last_agent or None) if read else None,
    }


async def board_feeds(ctx: Ctx) -> dict[str, dict[str, Any]]:
    site = await published_site(ctx)
    if site is None:
        return {}
    base = ctx.settings.careers_base_url
    reads = {
        row.board: row
        for row in (
            await ctx.session.scalars(select(FeedRead).where(FeedRead.tenant_id == ctx.tenant))
        ).all()
    }
    return {
        board: {
            "format": dialect(board),
            "url": feed_url(base, site, board, "xml"),
            "json_url": feed_url(base, site, board, "json"),
            **_read_view(reads.get(board)),
        }
        for board in BOARDS
    }


async def overview(ctx: Ctx) -> dict[str, Any]:
    site = await published_site(ctx)
    config = await feed_settings(ctx.session, ctx.tenant)
    if site is None:
        return {"available": False, "reason": "careers_site_missing", "settings": config}
    base = ctx.settings.careers_base_url
    feeds = await board_feeds(ctx)
    rows = await _rows(ctx.session, ctx.tenant, ctx.now, None)
    known = await lookups(ctx.session, ctx.tenant, [job.id for job, _ in rows])
    by_board: dict[str, list[FeedJob]] = {}
    for job, posting in rows:
        by_board.setdefault(posting.channel, []).append(
            feed_job(job, posting, board=posting.channel, site=site, careers_base=base, known=known)
        )
    english = ctx.locale == "en"
    items: list[dict[str, Any]] = []
    for board, meta in BOARDS.items():
        jobs = by_board.get(board, [])
        skipped: list[dict[str, Any]] = []
        needs: list[str] = []
        if board == "linkedin":
            skipped = [
                {"job_id": job.id, "title": job.title, "problems": problems}
                for job in jobs
                if (problems := formats.linkedin_problems(job))
            ]
            needs = [key for key in DEFAULT_FEED_SETTINGS if not config.get(key)]
        items.append(
            {
                "board": board,
                "label": meta["label_en" if english else "label_fa"],
                **feeds[board],
                "jobs": len(jobs) - len(skipped),
                "skipped": skipped,
                "needs": needs,
            }
        )
    rss_read = await ctx.session.scalar(
        select(FeedRead).where(FeedRead.tenant_id == ctx.tenant, FeedRead.board == RSS_NAME)
    )
    return {
        "available": True,
        "reason": None,
        "site_url": site_url(base, site),
        "rss": {
            "url": feed_url(base, site, RSS_NAME, "rss"),
            "jobs": len(await _rows(ctx.session, ctx.tenant, ctx.now, RSS_NAME)),
            **_read_view(rss_read),
        },
        "boards": items,
        "settings": config,
    }
