from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import or_, select

from kadr_api.context import Ctx
from kadr_api.domain import earlier
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found, requires_human
from kadr_api.models import Application, Candidate, Criterion, EarlierApplicant, Job
from kadr_api.services import authz
from kadr_api.services.fields import resume_lines
from kadr_api.services.messaging import message_candidate
from kadr_api.services.org import settings_dict
from kadr_api.services.publishing import careers_job_url
from kadr_common.ids import new_id
from kadr_common.platform import PlatformError
from kadr_common.text import first_name

log = structlog.get_logger(__name__)

PROMPT = "prompts/kadr/earlier_match"
POOL = 1000
KEEP = 20
READ_WITH_AI = 5
KIND = "new_opening"


async def job_criteria(ctx: Ctx, job: Job) -> list[Criterion]:
    if job.criteria_confirmed_by is None:
        return []
    rows = await ctx.session.scalars(
        select(Criterion)
        .where(Criterion.job_id == job.id, Criterion.suggested.is_(False))
        .order_by(Criterion.position)
    )
    return list(rows.all())


async def willing_people(ctx: Ctx, job: Job) -> list[tuple[Candidate, Application]]:
    here = select(Application.candidate_id).where(Application.job_id == job.id)
    busy = select(Application.candidate_id).where(Application.status.in_(["active", "hired"]))
    rows = (
        await ctx.session.execute(
            select(Candidate, Application)
            .join(Application, Application.candidate_id == Candidate.id)
            .where(
                Candidate.talent_pool_opt_in.is_(True),
                Candidate.talent_pool_until > ctx.now,
                Candidate.deleted_at.is_(None),
                Candidate.merged_into.is_(None),
                Candidate.id.not_in(here),
                Candidate.id.not_in(busy),
                Application.resume_file_id.is_not(None),
            )
            .order_by(Application.applied_at.desc())
            .limit(POOL)
        )
    ).all()
    latest: dict[str, tuple[Candidate, Application]] = {}
    for candidate, app in rows:
        latest.setdefault(candidate.id, (candidate, app))
    return list(latest.values())


async def read_lines(
    ctx: Ctx, criteria: list[Criterion], lines: list[dict[str, Any]], locale: str
) -> tuple[dict[str, dict[str, Any]], str] | None:
    refs = {f"c{i}": c for i, c in enumerate(criteria, 1)}
    try:
        answer = await ctx.platform.ai(
            PROMPT,
            {
                "criteria": [{"ref": r, "text": c.text} for r, c in refs.items()],
                "lines": [{"n": x["n"], "text": x["text"]} for x in lines],
            },
            org_id=ctx.tenant,
            locale=locale,
        )
    except PlatformError as exc:
        log.warning("earlier.reader_unavailable", status=exc.status)
        return None
    by_line = {x["n"]: x for x in lines}
    out = {}
    for item in answer.output.get("matches") or []:
        criterion, line = refs.get(str(item.get("ref"))), by_line.get(item.get("line") or 0)
        if criterion is not None and line is not None:
            out[criterion.id] = line
    return out, answer.model_version


async def find(ctx: Ctx, job: Job) -> dict[str, Any]:
    criteria = await job_criteria(ctx, job)
    if not criteria:
        raise conflict("confirm the criteria of this job first")
    must = {c.id for c in criteria if c.kind == "must"}
    whole = sum(c.weight for c in criteria) or 1
    people = await willing_people(ctx, job)
    found = []
    for candidate, app in people:
        lines = await resume_lines(ctx, app)
        hits = {c.id: line for c in criteria if (line := earlier.best_line(c.text, lines))}
        if not hits or (must and not must & hits.keys()):
            continue
        score = sum(c.weight for c in criteria if c.id in hits) / whole
        found.append((score, candidate, app, lines, hits))
    found.sort(key=lambda f: (-f[0], f[1].id))
    known = {
        r.candidate_id: r
        for r in (
            await ctx.session.scalars(
                select(EarlierApplicant).where(EarlierApplicant.job_id == job.id)
            )
        ).all()
    }
    reader = True
    kept = set()
    for index, (_, candidate, app, lines, hits) in enumerate(found[:KEEP]):
        model = None
        shown = hits
        if reader and index < READ_WITH_AI:
            read = await read_lines(ctx, criteria, lines, app.locale or "en")
            if read is None:
                reader = False
            else:
                shown, model = {**hits, **read[0]}, read[1]
        row = known.get(candidate.id)
        if row is None:
            row = EarlierApplicant(
                id=new_id("ear"),
                tenant_id=ctx.tenant,
                job_id=job.id,
                candidate_id=candidate.id,
                application_id=app.id,
                status="found",
            )
            ctx.session.add(row)
        row.application_id = app.id
        row.reasons = [
            {
                "criterion": c.text,
                "kind": c.kind,
                "quote": shown[c.id]["text"] if c.id in shown else None,
                "page": shown[c.id]["page"] if c.id in shown else None,
            }
            for c in criteria
        ]
        row.matched, row.total = len(shown), len(criteria)
        row.model_version = model
        row.criteria_version = job.criteria_version
        kept.add(candidate.id)
    for candidate_id, row in known.items():
        if candidate_id not in kept and row.status == "found":
            await ctx.session.delete(row)
    job.earlier_checked_at = ctx.now
    await ctx.session.flush()
    return {"looked_at": len(people), "found": len(kept), "read_with_ai": reader and bool(kept)}


async def listing(ctx: Ctx, job: Job) -> list[dict[str, Any]]:
    rows = (
        await ctx.session.execute(
            select(EarlierApplicant, Candidate, Application, Job)
            .join(Candidate, Candidate.id == EarlierApplicant.candidate_id)
            .join(Application, Application.id == EarlierApplicant.application_id)
            .join(Job, Job.id == Application.job_id)
            .where(
                EarlierApplicant.job_id == job.id,
                EarlierApplicant.status != "dismissed",
                Candidate.talent_pool_opt_in.is_(True),
                Candidate.talent_pool_until > ctx.now,
                Candidate.deleted_at.is_(None),
            )
        )
    ).all()
    out = [
        {
            "id": row.id,
            "candidate_id": candidate.id,
            "name": candidate.name,
            "headline": candidate.headline,
            "city": candidate.city,
            "earlier_job": before.title,
            "earlier_job_en": before.title_en,
            "applied_at": app.applied_at,
            "agreed_until": candidate.talent_pool_until,
            "matched": row.matched,
            "total": row.total,
            "reasons": row.reasons,
            "read_with": row.model_version,
            "status": row.status,
            "decided_at": row.decided_at,
        }
        for row, candidate, app, before in rows
    ]
    return sorted(out, key=lambda r: (r["status"] != "found", -r["matched"], r["name"]))


async def load(ctx: Ctx, job: Job, row_id: str) -> tuple[EarlierApplicant, Candidate, Application]:
    row = await ctx.session.get(EarlierApplicant, row_id)
    if row is None or row.job_id != job.id:
        raise not_found("earlier applicant")
    candidate = await ctx.session.get(Candidate, row.candidate_id)
    app = await ctx.session.get(Application, row.application_id)
    if candidate is None or app is None or candidate.deleted_at is not None:
        raise not_found("earlier applicant")
    return row, candidate, app


async def open_url(ctx: Ctx, job: Job) -> str:
    url = await careers_job_url(ctx, job)
    if url is None or job.status != "open":
        raise conflict("publish this job on your careers site before inviting people")
    return url


async def draft(ctx: Ctx, job: Job, row_id: str) -> dict[str, Any]:
    _, candidate, app = await load(ctx, job, row_id)
    url = await open_url(ctx, job)
    name = first_name(candidate.name)
    if app.locale == "fa":
        return {
            "locale": "fa",
            "subject": f"آگهی جدید: {job.title}",
            "body": (
                f"{name} عزیز،\n\nقبلاً برای ما درخواست فرستاده و اجازه داده بودید "
                f"از آگهی‌های جدید باخبرتان کنیم. حالا برای «{job.title}» دنبال همکار هستیم.\n\n"
                f"{url}\n\nاگر دیگر این پیام‌ها را نمی‌خواهید، همین ایمیل را جواب بدهید و بگویید."
            ),
        }
    title = job.title_en or job.title
    return {
        "locale": "en",
        "subject": f"A new opening: {title}",
        "body": (
            f"Hi {name},\n\nYou applied to us before and agreed that we may write about new "
            f"openings. We are now hiring for {title}.\n\n{url}\n\n"
            "If you no longer want these messages, reply and tell us."
        ),
    }


async def invite(ctx: Ctx, job: Job, row_id: str, subject: str, body: str) -> EarlierApplicant:
    if not ctx.principal.is_human:
        raise requires_human("a person decides whom to write to")
    row, candidate, app = await load(ctx, job, row_id)
    if row.status == "invited":
        raise conflict("this person was already invited to this job")
    if (
        not candidate.talent_pool_opt_in
        or candidate.talent_pool_until is None
        or candidate.talent_pool_until <= ctx.now
    ):
        raise ProblemError(
            409, "consent-missing", "this person no longer agrees to hear about new openings"
        )
    url = await open_url(ctx, job)
    text = body if url in body else f"{body}\n\n{url}"
    sent = await message_candidate(
        ctx,
        app,
        KIND,
        channels=("email",),
        subject=subject,
        body=text,
        require_contact=True,
        allow_fallback=False,
    )
    if not sent:
        raise ProblemError(409, "channel-unavailable", "no email address or email account to use")
    row.status, row.decided_by, row.decided_at = "invited", ctx.principal.sub, ctx.now
    ctx.activity("candidate.invited_again", application_id=app.id, job_id=job.id, ref=row.id)
    ctx.audit("candidate.invited_again", candidate.id, {"job_id": job.id})
    return row


async def dismiss(ctx: Ctx, job: Job, row_id: str) -> None:
    row, _, _ = await load(ctx, job, row_id)
    if row.status == "invited":
        raise conflict("this person was already invited to this job")
    row.status, row.decided_by, row.decided_at = "dismissed", ctx.principal.sub, ctx.now


async def look_for_open_jobs(ctx: Ctx) -> int:
    if not (await settings_dict(ctx)).get("earlier_applicants", True):
        return 0
    job = await ctx.session.scalar(
        select(Job)
        .where(
            Job.status == "open",
            Job.criteria_confirmed_by.is_not(None),
            or_(
                Job.earlier_checked_at.is_(None),
                Job.earlier_checked_at < ctx.now - timedelta(days=7),
            ),
        )
        .order_by(Job.earlier_checked_at.nulls_first(), Job.published_at)
        .limit(1)
    )
    if job is None:
        return 0
    if not await job_criteria(ctx, job):
        job.earlier_checked_at = ctx.now
        return 0
    return int((await find(ctx, job))["found"])


async def managed_job(ctx: Ctx, job_id: str) -> Job:
    job, _ = await authz.load_job(ctx, job_id, Action.JOB_MANAGE)
    return job
