import re
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import false, func, or_, select, text, update
from sqlalchemy.orm import load_only

from kadr_api.context import Ctx
from kadr_api.domain.lifecycle import StageCategory
from kadr_api.domain.permissions import Action
from kadr_api.domain.review import OVERRIDE_REASONS, Band
from kadr_api.errors import ProblemError, conflict
from kadr_api.models import (
    ActionDraft,
    Activity,
    Application,
    Candidate,
    CandidateFile,
    Criterion,
    Job,
    KnockoutQuestion,
    ScreeningResult,
    Stage,
)
from kadr_api.services import authz, usage
from kadr_api.services.allowance import checked_plan
from kadr_api.services.applications import display_name, is_anonymous
from kadr_api.services.org import settings_dict
from kadr_api.services.redact import redact_pages
from kadr_common.text import clean_fa, to_ascii_digits

RESCREEN_WINDOW = timedelta(hours=24)
REVIEW_CATEGORIES = (StageCategory.APPLIED.value, StageCategory.SCREEN.value)


async def current_result(ctx: Ctx, app_id: str) -> ScreeningResult | None:
    return await ctx.session.scalar(
        select(ScreeningResult).where(
            ScreeningResult.application_id == app_id, ScreeningResult.current.is_(True)
        )
    )


async def screening_input(ctx: Ctx, app: Application) -> dict[str, Any]:
    job = await ctx.session.get(Job, app.job_id)
    if job is None:
        raise RuntimeError("invariant violated")
    criteria = (
        await ctx.session.scalars(
            select(Criterion).where(Criterion.job_id == job.id).order_by(Criterion.position)
        )
    ).all()
    knockouts = (
        await ctx.session.scalars(select(KnockoutQuestion).where(KnockoutQuestion.job_id == job.id))
    ).all()
    resume = None
    if app.resume_file_id:
        resume = await ctx.session.get(CandidateFile, app.resume_file_id)
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    confirmed = job.criteria_confirmed_by is not None
    return {
        "application_id": app.id,
        "job_id": job.id,
        "tenant_id": ctx.tenant,
        "criteria_version": job.criteria_version,
        "criteria_confirmed": confirmed,
        "criteria": [
            {
                "criterion_id": c.id,
                "text": c.text,
                "kind": c.kind,
                "weight": c.weight,
                "skill_ref": c.skill_ref,
            }
            for c in criteria
            if confirmed and not c.suggested
        ],
        "knockout_flags": app.knockout_flags,
        "knockouts": [{"question_id": k.id, "question": k.question} for k in knockouts],
        "resume_pages": list(resume.parsed_pages) if resume else [],
        "parse_status": resume.parse_status if resume else "missing",
        "known_personal_values": [
            v
            for v in [candidate.name if candidate else None, candidate.city if candidate else None]
            if v
        ],
        "auto_screen": job.auto_screen,
        "screening_status": app.screening_status,
        "locale": "fa"
        if (job.description_fa or "").strip() and not (job.description_en or "").strip()
        else "en",
    }


async def store_result(
    ctx: Ctx, app: Application, payload: dict[str, Any]
) -> ScreeningResult | None:
    status = payload.get("status", "done")
    if status in ("pending_ai", "pending_quota", "skipped", "awaiting_criteria"):
        app.screening_status = status
        if payload.get("knockout_flags") is not None:
            app.knockout_flags = payload["knockout_flags"]
            app.needs_review = app.needs_review or bool(app.knockout_flags)
        ctx.push_live("application.updated", job_id=app.job_id, application_id=app.id)
        return None
    version = int(payload["criteria_version"])
    await ctx.session.execute(
        update(ScreeningResult)
        .where(ScreeningResult.application_id == app.id)
        .values(current=False)
    )
    row = await ctx.session.scalar(
        select(ScreeningResult).where(
            ScreeningResult.application_id == app.id, ScreeningResult.criteria_version == version
        )
    )
    if row is None:
        row = ScreeningResult(
            id=payload.get("id") or f"scr_{app.id[4:]}{version:02d}"[:40],
            tenant_id=ctx.tenant,
            application_id=app.id,
            criteria_version=version,
        )
        ctx.session.add(row)
    row.criteria = payload["criteria"]
    row.knockouts = payload.get("knockouts", [])
    row.match_score = payload.get("match_score")
    row.band = payload["band"]
    row.model_version = payload.get("model_version", "unknown")
    row.prompt_version = payload.get("prompt_version", "unknown")
    row.review_status = "pending"
    row.current = True
    app.band = row.band
    app.screening_status = "done"
    await usage.queue(
        ctx.session,
        ctx.tenant,
        unit=usage.SCREENING_UNIT,
        quantity=1,
        key=f"screen:{app.id}:{version}",
        reservation_id=payload.get("reservation_id"),
    )
    app.needs_review = True
    if row.knockouts:
        app.knockout_flags = row.knockouts
    ctx.activity(
        "application.screened",
        application_id=app.id,
        job_id=app.job_id,
        actor={"type": "service", "id": "kadr-screening"},
        ref=row.id,
        meta={"prompt_version": row.prompt_version},
    )
    ctx.push_live("application.updated", job_id=app.job_id, application_id=app.id)
    return row


async def review(
    ctx: Ctx,
    app: Application,
    job: Job,
    *,
    decision: str,
    band: str | None,
    reason_code: str | None,
    note: str | None,
) -> ScreeningResult:
    access = await authz.access_to_job(ctx, job, app)
    if not access.allows(Action.APPLICATION_MOVE):
        raise ProblemError(403, "not-on-hiring-team")
    result = await current_result(ctx, app.id)
    if result is None:
        raise conflict("there is no screening result to review")
    if decision == "override":
        if band not in {b.value for b in Band}:
            raise ProblemError(422, "validation-error", "override needs a band")
        if reason_code not in OVERRIDE_REASONS:
            raise ProblemError(
                422,
                "validation-error",
                "override needs a reason code",
                allowed=list(OVERRIDE_REASONS),
            )
        result.review_status = "overridden"
        result.override_band = band
        result.override_reason = reason_code
        result.override_note = note
        app.band = band
    else:
        result.review_status = "accepted"
    result.reviewed_by = ctx.principal.sub
    result.reviewed_at = ctx.now
    app.needs_review = False
    app.first_reviewed_at = app.first_reviewed_at or ctx.now
    app.bump()
    ctx.activity(
        "screening.reviewed",
        application_id=app.id,
        job_id=job.id,
        ref=result.id,
        meta={"decision": decision, "reason": reason_code},
    )
    ctx.audit("screening.reviewed", app.id, {"decision": decision, "reason": reason_code})
    ctx.push_live("application.updated", job_id=job.id, application_id=app.id)
    return result


async def for_applications(ctx: Ctx, keys: list[str]) -> dict[str, ScreeningResult]:
    return (
        {
            result.application_id: result
            for result in await ctx.session.scalars(
                select(ScreeningResult)
                .where(ScreeningResult.application_id.in_(keys), ScreeningResult.current.is_(True))
                .options(load_only(ScreeningResult.application_id, ScreeningResult.criteria))
            )
        }
        if keys
        else {}
    )


def shown_criteria(
    result: ScreeningResult, candidate: Candidate | None, anonymous: bool
) -> list[dict[str, Any]]:
    if not anonymous:
        return result.criteria
    known = [candidate.name, candidate.name_latin or ""] if candidate else []
    return [
        {
            **criterion,
            "evidence": [
                {
                    **item,
                    "quote": redact_pages([item["quote"]], known)[0] if known else None,
                }
                if item.get("quote")
                else item
                for item in criterion.get("evidence") or []
            ],
        }
        for criterion in result.criteria
    ]


async def review_queue(
    ctx: Ctx,
    *,
    job_id: str | None,
    sort: str,
    limit: int,
    rows_from: int = 1,
    q: str | None = None,
) -> dict[str, Any]:
    if sort not in ("oldest", "newest", "band") or rows_from < 1 or not 1 <= limit <= 200:
        raise ProblemError(400, "validation-error", "invalid review page")
    stmt = (
        select(Application, Stage, Job, Candidate)
        .join(Stage, Stage.id == Application.stage_id)
        .join(Job, Job.id == Application.job_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(
            authz.application_scope(ctx),
            Application.status == "active",
            Application.needs_review.is_(True),
            Stage.category.in_(REVIEW_CATEGORIES),
            Candidate.deleted_at.is_(None),
        )
    )
    if job_id:
        stmt = stmt.where(Application.job_id == job_id)
    if q and q.strip():
        term = clean_fa(q).strip()
        number_match = re.fullmatch(
            r"(?:(?:candidate|کاندید)\s+)?#?([0-9]+)", to_ascii_digits(term), re.IGNORECASE
        )
        if number_match:
            number = int(number_match[1])
            stmt = stmt.where(
                Application.anon_number == number if number <= 2147483647 else false()
            )
        elif term:
            stmt = stmt.where(
                await authz.searchable_identity(ctx),
                or_(
                    Candidate.name.icontains(term, autoescape=True),
                    Candidate.name_latin.icontains(term, autoescape=True),
                ),
            )
        else:
            stmt = stmt.where(false())
    total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "oldest": (Application.applied_at.asc(), Application.id.asc()),
        "newest": (Application.applied_at.desc(), Application.id.desc()),
        "band": (
            func.coalesce(Application.band, "z").asc(),
            Application.applied_at.asc(),
            Application.id.asc(),
        ),
    }
    page = stmt.order_by(*order[sort]).offset(min(rows_from - 1, total)).limit(limit)
    rows = (
        await ctx.session.execute(
            page.options(
                load_only(Candidate.name, Candidate.name_latin),
                load_only(Stage.anonymous),
                load_only(Job.title, Job.title_en),
            )
        )
    ).all()
    keys = [app.id for app, _, _, _ in rows]
    drafts = (
        {
            d.subject_id: d
            for d in await ctx.session.scalars(
                select(ActionDraft).where(
                    ActionDraft.subject_id.in_(keys),
                    ActionDraft.status == "pending",
                    ActionDraft.kind.in_(["propose_reject", "reject"]),
                )
            )
        }
        if keys
        else {}
    )
    results = await for_applications(ctx, keys)
    flagged = {app.job_id for app, _, _, _ in rows if app.knockout_flags}
    questions = (
        {
            ko.id: ko.question
            for ko in await ctx.session.scalars(
                select(KnockoutQuestion).where(KnockoutQuestion.job_id.in_(flagged))
            )
        }
        if flagged
        else {}
    )
    out = []
    for app, stage, job, candidate in rows:
        result = results.get(app.id)
        anon = await is_anonymous(ctx, app, stage)
        evidence = []
        if result:
            for crit in shown_criteria(result, candidate, anon)[:3]:
                quote = (
                    (crit.get("evidence") or [{}])[0].get("quote") if crit.get("evidence") else None
                )
                evidence.append(
                    {"criterion": crit.get("text"), "verdict": crit.get("verdict"), "quote": quote}
                )
        draft = drafts.get(app.id)
        out.append(
            {
                "application_id": app.id,
                "job_id": job.id,
                "job_title": job.title,
                "display_name": display_name(app, candidate, anon, ctx.locale),
                "screening_available": result is not None,
                "band": app.band,
                "applied_at": app.applied_at,
                "waiting_hours": int((ctx.now - app.applied_at).total_seconds() // 3600),
                "knockout_flags": [
                    {**flag, "question": questions.get(str(flag.get("question_id")), "")}
                    for flag in app.knockout_flags or []
                ],
                "top_evidence": evidence,
                "source": app.source_type,
                "proposal": {
                    "draft_id": draft.id,
                    "by": draft.requested_by_type,
                    "reason_code": draft.payload.get("reason_code"),
                    "rationale": None if anon else draft.payload.get("rationale"),
                }
                if draft
                else None,
            }
        )
    return {
        "items": out,
        "total": total,
        "next_rows_from": rows_from + len(out) if out and rows_from + len(out) <= total else None,
    }


async def rescreens_running(ctx: Ctx) -> int:
    started = select(Activity.job_id).where(
        Activity.tenant_id == ctx.tenant,
        Activity.kind == "job.rescreen_requested",
        Activity.at > datetime.now(UTC) - RESCREEN_WINDOW,
    )
    waiting = await ctx.session.scalar(
        select(func.count())
        .select_from(Application)
        .where(
            Application.tenant_id == ctx.tenant,
            Application.job_id.in_(started),
            Application.screening_status == "pending",
        )
    )
    return waiting or 0


async def rescreen(ctx: Ctx, job: Job, *, dry_run: bool, scope: str) -> dict[str, Any]:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    stmt = select(Application.id).where(Application.job_id == job.id)
    if scope == "active":
        stmt = stmt.where(Application.status == "active")
    elif scope == "needs_review":
        stmt = stmt.where(Application.status == "active", Application.needs_review.is_(True))
    ids = list((await ctx.session.scalars(stmt)).all())
    if not dry_run:
        if job.criteria_confirmed_by is None:
            raise ProblemError(409, "conflict", "confirm the criteria first")
        await ctx.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:what, 0))"),
            {"what": f"kadr-rescreen:{ctx.tenant}"},
        )
    ent = await checked_plan(ctx, "ai_screenings_month")
    limit = ent.limits["ai_screenings_month"]
    used = ent.usage.get(usage.SCREENING_UNIT, 0)
    held = (ent.reserved or {}).get(usage.SCREENING_UNIT, 0)
    remaining = None if limit is None else max(limit - used - held, 0)
    if not dry_run:
        waiting = await rescreens_running(ctx)
        if waiting:
            raise ProblemError(
                409,
                "screening-running",
                f"{waiting} applications are still being screened. Try again when they are done.",
                waiting=waiting,
            )
        if remaining is not None and remaining < len(ids):
            raise ProblemError(402, "screening-quota-exhausted", limit=remaining, needed=len(ids))
        for app_id in ids:
            ctx.command(
                "screening_requests",
                app_id,
                {
                    "command": "screen",
                    "application_id": app_id,
                    "job_id": job.id,
                    "reason": "rescreen",
                },
            )
        await ctx.session.execute(
            update(Application)
            .where(Application.id.in_(ids or ["-"]))
            .values(screening_status="pending")
        )
        ctx.activity("job.rescreen_requested", job_id=job.id, meta={"count": len(ids)})
    return {
        "applications": len(ids),
        "quota_needed": len(ids),
        "quota_remaining": remaining,
        "queued": not dry_run,
    }


async def auto_screen_enabled(ctx: Ctx, job: Job) -> bool:
    settings = await settings_dict(ctx)
    return bool(settings.get("auto_screen", True)) and job.auto_screen
