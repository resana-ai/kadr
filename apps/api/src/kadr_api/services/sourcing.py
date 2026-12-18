import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.errors import ProblemError
from kadr_api.models import (
    Application,
    BoardApplicant,
    Candidate,
    CandidateFile,
    Job,
    JobPosting,
)
from kadr_api.services import candidates
from kadr_api.services.applications import create_application
from kadr_api.services.careers import ALLOWED_TYPES, mark_received
from kadr_common.ids import new_id
from kadr_common.text import normalize_email, normalize_phone

SOURCE = "companion"
MAX_APPLICANTS = 200
MAX_LINKS = 20
MAX_SKILLS = 60
MAX_EXPERIENCE = 20
BOARD = re.compile(r"[a-z0-9][a-z0-9_-]{1,39}")
FILE_ID = re.compile(r"file_[0-9A-HJKMNP-TV-Z]{26}")
URL = re.compile(r"https?://[^\s/?#]+[^\s]*")
PROFILE_KEYS = ("skills", "experience", "summary")


@dataclass(slots=True)
class Person:
    name: str
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    city: str | None = None
    headline: str | None = None
    summary: str | None = None
    skills: list[str] = field(default_factory=list)
    experience: list[dict[str, str]] = field(default_factory=list)
    applied_at: datetime | None = None
    ref: str | None = None
    resume_file_id: str | None = None
    resume_name: str | None = None
    resume_type: str | None = None


@dataclass(slots=True)
class Placed:
    candidate: Candidate
    candidate_created: bool
    application: Application | None = None
    application_created: bool = False


@dataclass(slots=True)
class Batch:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    application_ids: list[str] = field(default_factory=list)
    problems: list[dict[str, Any]] = field(default_factory=list)


def text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        return None
    cleaned = " ".join(str(value).split())
    return cleaned[:limit] or None


def items(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def unique(values: Iterable[str | None]) -> list[str]:
    seen: dict[str, None] = {}
    for value in values:
        if value and value not in seen:
            seen[value] = None
    return list(seen)


def link(value: Any) -> str | None:
    url = text(value, 1000)
    if not url or not URL.fullmatch(url):
        return None
    return url.split("#", 1)[0]


def identity(value: Any) -> str | None:
    url = link(value)
    if not url:
        return None
    parts = urlsplit(url)
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    query = "" if host in ("linkedin.com", "github.com") else parts.query
    return urlunsplit(("https", host, path, query, ""))


def board_of(value: Any) -> str:
    name = (text(value, 40) or "").lower()
    if not BOARD.fullmatch(name):
        raise ProblemError(422, "validation-error", "provider must be a short lowercase name")
    return name


def when(value: Any, now: datetime) -> datetime | None:
    raw = text(value, 40)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed if parsed <= now else None


def role_entry(value: Any) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None
    entry = {
        key: cleaned
        for key, limit in (("title", 160), ("company", 160), ("from", 40), ("to", 40))
        if (cleaned := text(value.get(key), limit))
    }
    return entry if entry.get("title") else None


def from_profile(profile: dict[str, Any], source_url: Any) -> Person:
    name = text(profile.get("name"), 200)
    if not name or len(name) < 2:
        raise ProblemError(422, "validation-error", "the profile has no name")
    page = identity(source_url)
    links = [
        found
        for found in (link(x) for x in items(profile.get("links")))
        if found and identity(found) != page
    ]
    return Person(
        name=name,
        emails=unique(text(x, 254) for x in items(profile.get("emails")))[:5],
        phones=unique(text(x, 40) for x in items(profile.get("phones")))[:5],
        keys=[page] if page else [],
        links=unique([page, *links])[:MAX_LINKS],
        city=text(profile.get("location") or profile.get("city"), 120),
        headline=text(profile.get("headline"), 300),
        summary=text(profile.get("summary"), 2000),
        skills=unique(text(x, 60) for x in items(profile.get("skills")))[:MAX_SKILLS],
        experience=[
            entry
            for entry in (role_entry(x) for x in items(profile.get("experience"))[:MAX_EXPERIENCE])
            if entry
        ],
    )


def from_applicant(board: str, item: dict[str, Any], now: datetime) -> Person:
    name = text(item.get("name"), 200)
    if not name or len(name) < 2:
        raise ProblemError(422, "validation-error", "an applicant has no name")
    page = identity(item.get("profile_url"))
    resume = link(item.get("resume_url"))
    email = text(item.get("email"), 254)
    phone = text(item.get("phone"), 40)
    external = text(item.get("external_id"), 120)
    kind, value = (
        ("id", external)
        if external
        else (
            ("url", page or identity(resume))
            if page or resume
            else ("contact", normalize_email(email or "") or normalize_phone(phone or ""))
        )
    )
    if not value:
        raise ProblemError(422, "validation-error", f"{name} has no contact or link on the board")
    ref = f"{kind}:{hashlib.sha256(f'{board}|{value}'.encode()).hexdigest()[:40]}"
    file_id = text(item.get("resume_file_id"), 60)
    content_type = text(item.get("resume_type"), 120)
    return Person(
        name=name,
        emails=[email] if email else [],
        phones=[phone] if phone else [],
        keys=unique([page, resume]),
        links=unique([page, resume]),
        headline=text(item.get("headline") or item.get("note"), 300),
        city=text(item.get("city"), 120),
        applied_at=when(item.get("applied_at"), now),
        ref=f"{board}:{ref}"[:300],
        resume_file_id=file_id if file_id and FILE_ID.fullmatch(file_id) else None,
        resume_name=text(item.get("resume_name"), 255),
        resume_type=content_type if content_type in ALLOWED_TYPES else None,
    )


def _normalized(person: Person) -> tuple[list[str], list[str]]:
    emails = sorted({e for e in (normalize_email(x) for x in person.emails) if e})
    phones = sorted({p for p in (normalize_phone(x) for x in person.phones) if p})
    return emails, phones


async def find(ctx: Ctx, person: Person) -> Candidate | None:
    emails, phones = _normalized(person)
    matches = await candidates.find_by_contacts(ctx, emails, phones)
    if matches:
        return matches[0]
    for key in person.keys:
        found = await ctx.session.scalar(
            select(Candidate)
            .where(
                Candidate.tenant_id == ctx.tenant,
                Candidate.links.contains([key]),
                Candidate.deleted_at.is_(None),
                Candidate.merged_into.is_(None),
            )
            .order_by(Candidate.created_at)
            .limit(1)
        )
        if found is not None:
            return found
    return None


def _enrich(candidate: Candidate, person: Person) -> None:
    sources = dict(candidate.field_sources or {})
    profile = dict(candidate.profile or {})
    values: dict[str, Any] = {
        "skills": person.skills,
        "experience": person.experience,
        "summary": person.summary,
    }
    for key in PROFILE_KEYS:
        value = values[key]
        if not value or profile.get(key):
            continue
        if sources.get(f"profile.{key}", {}).get("source") == "manual":
            continue
        profile[key] = value
        sources[f"profile.{key}"] = {"source": SOURCE, "confidence": 0.9}
    candidate.profile = profile
    candidate.field_sources = sources
    if person.headline and not candidate.headline:
        candidate.headline = person.headline
    if person.city and not candidate.city:
        candidate.city = person.city
    if person.links:
        candidate.links = sorted(set(candidate.links or []) | set(person.links))


async def upsert(ctx: Ctx, person: Person) -> tuple[Candidate, bool]:
    emails, phones = _normalized(person)
    known = await find(ctx, person)
    if known is not None:
        await candidates.attach_contacts(ctx, known, emails, phones)
        _enrich(known, person)
        candidates.reindex(known)
        await ctx.session.flush()
        return known, False
    candidate, created = await candidates.upsert_candidate(
        ctx,
        name=person.name,
        emails=emails,
        phones=phones,
        city=person.city,
        headline=person.headline,
        links=person.links,
        source=SOURCE,
    )
    _enrich(candidate, person)
    candidates.reindex(candidate)
    await ctx.session.flush()
    return candidate, created


def _attach_resume(ctx: Ctx, app: Application, person: Person, source: str) -> None:
    if not person.resume_file_id or app.resume_file_id:
        return
    row = CandidateFile(
        id=new_id("file"),
        tenant_id=ctx.tenant,
        candidate_id=app.candidate_id,
        application_id=app.id,
        core_file_id=person.resume_file_id,
        name=person.resume_name or "resume",
        content_type=person.resume_type or "application/pdf",
        kind="resume",
        parse_status="pending",
    )
    ctx.session.add(row)
    app.resume_file_id = row.id
    app.intake_status = "pending"
    ctx.command(
        "intake_items",
        app.id,
        {
            "command": "process_file",
            "application_id": app.id,
            "file_id": row.id,
            "core_file_id": person.resume_file_id,
            "source": source,
        },
    )


async def place(
    ctx: Ctx,
    person: Person,
    job: Job | None,
    *,
    source_type: str,
    source_channel: str | None,
    posting: JobPosting | None = None,
) -> Placed:
    candidate, created = await upsert(ctx, person)
    placed = Placed(candidate=candidate, candidate_created=created)
    if job is None:
        return placed
    existing = await ctx.session.scalar(
        select(Application).where(
            Application.candidate_id == candidate.id, Application.job_id == job.id
        )
    )
    if existing is not None:
        placed.application = existing
        _attach_resume(ctx, existing, person, source_channel or SOURCE)
        return placed
    app, app_created = await create_application(
        ctx,
        candidate=candidate,
        job=job,
        source_type=source_type,
        source_channel=source_channel,
        posting_id=posting.id if posting else None,
        applied_at=person.applied_at,
        intake_status="pending" if person.resume_file_id else "complete",
    )
    placed.application = app
    placed.application_created = app_created
    if person.resume_file_id:
        _attach_resume(ctx, app, person, source_channel or SOURCE)
    elif app_created:
        await mark_received(ctx, app)
    if app_created and posting is not None:
        posting.applies += 1
    return placed


async def latest_posting(ctx: Ctx, job: Job, board: str) -> JobPosting | None:
    return await ctx.session.scalar(
        select(JobPosting)
        .where(
            JobPosting.job_id == job.id,
            JobPosting.channel == board,
            JobPosting.status != "removed",
        )
        .order_by(JobPosting.created_at.desc())
        .limit(1)
    )


async def import_applicants(
    ctx: Ctx,
    job: Job,
    board: str,
    applicants: list[Any],
    *,
    posting: JobPosting | None = None,
) -> Batch:
    board = board_of(board)
    if len(applicants) > MAX_APPLICANTS:
        raise ProblemError(422, "validation-error", f"at most {MAX_APPLICANTS} applicants at once")
    posting = posting or await latest_posting(ctx, job, board)
    batch = Batch()
    seen: set[str] = set()
    for index, raw in enumerate(applicants):
        if not isinstance(raw, dict):
            batch.skipped += 1
            batch.problems.append({"index": index, "detail": "not an object"})
            continue
        try:
            person = from_applicant(board, raw, ctx.now)
        except ProblemError as exc:
            batch.skipped += 1
            batch.problems.append({"index": index, "detail": exc.detail})
            continue
        ref = person.ref or ""
        if ref in seen:
            batch.skipped += 1
            continue
        seen.add(ref)
        row = await ctx.session.scalar(
            select(BoardApplicant).where(
                BoardApplicant.job_id == job.id,
                BoardApplicant.board == board,
                BoardApplicant.ref == ref,
            )
        )
        if row is not None:
            row.last_seen_at = ctx.now
            app = await ctx.session.get(Application, row.application_id)
            if app is not None:
                candidate = await ctx.session.get(Candidate, app.candidate_id)
                if candidate is not None:
                    emails, phones = _normalized(person)
                    await candidates.attach_contacts(ctx, candidate, emails, phones)
                    _enrich(candidate, person)
                _attach_resume(ctx, app, person, board)
            batch.updated += 1
            continue
        placed = await place(
            ctx, person, job, source_type="board", source_channel=board, posting=posting
        )
        app = placed.application
        if app is None:
            batch.skipped += 1
            continue
        ctx.session.add(
            BoardApplicant(
                id=new_id("bapp"),
                tenant_id=ctx.tenant,
                job_id=job.id,
                board=board,
                ref=ref,
                posting_id=posting.id if posting else None,
                candidate_id=placed.candidate.id,
                application_id=app.id,
                first_seen_at=ctx.now,
                last_seen_at=ctx.now,
            )
        )
        await ctx.session.flush()
        batch.application_ids.append(app.id)
        if placed.application_created:
            batch.created += 1
        else:
            batch.updated += 1
    if posting is not None:
        kit = dict(posting.manual_kit or {})
        kit["synced_at"] = ctx.now.isoformat()
        kit["synced"] = batch.created + batch.updated
        posting.manual_kit = kit
    ctx.activity(
        "job.board_applicants_imported",
        job_id=job.id,
        meta={
            "board": board,
            "created": batch.created,
            "updated": batch.updated,
            "skipped": batch.skipped,
        },
    )
    return batch
