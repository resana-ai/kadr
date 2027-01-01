from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select

from kadr_api.context import Ctx
from kadr_api.domain.lifecycle import (
    CORE_STATUS,
    OPEN_APPLICATION_STATUSES,
    UNDO_WINDOW_SECONDS,
    ApplicationStatus,
    JobStatus,
    PipelineError,
    StageCategory,
    check_move,
)
from kadr_api.domain.notifications import Text, job_name, notice
from kadr_api.domain.permissions import Action, Role
from kadr_api.domain.review import anonymous_label
from kadr_api.errors import ProblemError, conflict, not_found, requires_human
from kadr_api.models import (
    ActionDraft,
    Application,
    BulkOperation,
    Candidate,
    CandidateMessage,
    Follow,
    HiringTeamMember,
    Interview,
    Job,
    KnockoutQuestion,
    RejectionReason,
    Stage,
)
from kadr_api.schemas.applications import BulkIn, BulkMovePreviewIn, RejectIn
from kadr_api.services import authz, automation, privacy
from kadr_api.services.candidates import already_applied
from kadr_api.services.jobs import mark_filled
from kadr_api.services.messaging import calendar, cancel_pending, message_candidate
from kadr_api.services.org import settings_dict
from kadr_common.ids import new_id

log = structlog.get_logger(__name__)

DRAFT_TTL = timedelta(days=7)


async def stages_of(ctx: Ctx, job: Job) -> list[Stage]:
    key = f"stages:{job.pipeline_id}"
    if key not in ctx.cache:
        ctx.cache[key] = list(
            (
                await ctx.session.scalars(
                    select(Stage)
                    .where(Stage.pipeline_id == job.pipeline_id)
                    .order_by(Stage.position)
                )
            ).all()
        )
    value: list[Stage] = ctx.cache[key]
    return value


async def stage_by_category(ctx: Ctx, job: Job, category: StageCategory) -> Stage:
    for stage in await stages_of(ctx, job):
        if stage.category == category:
            return stage
    raise PipelineError(f"pipeline has no {category} stage")


async def get_stage(ctx: Ctx, job: Job, stage_id: str) -> Stage:
    for stage in await stages_of(ctx, job):
        if stage.id == stage_id:
            return stage
    raise ProblemError(422, "validation-error", "stage does not belong to this job's pipeline")


def evaluate_knockouts(
    knockouts: list[KnockoutQuestion], answers: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_ref = {
        a.get("knockout_ref") or a.get("question_id", "").removeprefix("q_"): a for a in answers
    }
    flags = []
    for ko in knockouts:
        answer = by_ref.get(ko.id)
        value = answer.get("value") if answer else None
        if value is None or value == "":
            flags.append({"question_id": ko.id, "flag": "unanswered"})
            continue
        if ko.expected is None:
            continue
        expected = ko.expected
        ok: bool
        if ko.answer_type == "yes_no":
            truthy = str(value).strip().lower() in {"yes", "true", "1", "بله", "آره", "y"}
            ok = truthy == (str(expected).strip().lower() in {"yes", "true", "1", "بله"})
        elif ko.answer_type == "number":
            try:
                ok = float(str(value)) >= float(expected)
            except ValueError:
                ok = False
        else:
            ok = str(value) == str(expected) or (
                isinstance(expected, list) and str(value) in [str(x) for x in expected]
            )
        if not ok:
            flags.append({"question_id": ko.id, "flag": "needs_review"})
    return flags


async def create_application(
    ctx: Ctx,
    *,
    candidate: Candidate,
    job: Job,
    source_type: str,
    source_channel: str | None = None,
    posting_id: str | None = None,
    referrer_user_id: str | None = None,
    answers: list[dict[str, Any]] | None = None,
    cover_letter: str | None = None,
    resume_file_id: str | None = None,
    resana_application_id: str | None = None,
    grant_id: str | None = None,
    stage_id: str | None = None,
    applied_at: datetime | None = None,
    intake_status: str = "pending",
    locale: str = "en",
) -> tuple[Application, bool]:
    existing = await ctx.session.scalar(
        select(Application).where(
            Application.candidate_id == candidate.id, Application.job_id == job.id
        )
    )
    if existing is not None:
        if source_type == "transfer" and (
            (existing.source_type, existing.source_channel) == (source_type, source_channel)
            or any(
                (entry.get("type"), entry.get("channel")) == (source_type, source_channel)
                for entry in existing.extra_sources
            )
        ):
            return existing, False
        existing.extra_sources = [
            *existing.extra_sources,
            {
                "type": source_type,
                "channel": source_channel,
                "posting_id": posting_id,
                "at": ctx.now.isoformat(),
            },
        ]
        if answers:
            existing.answers = answers
        if cover_letter:
            existing.cover_letter = cover_letter
        if resume_file_id:
            existing.resume_file_id = resume_file_id
            existing.intake_status = "pending"
        existing.last_activity_at = ctx.now
        ctx.activity(
            "application.updated_by_candidate",
            application_id=existing.id,
            job_id=job.id,
            meta={"source": source_type},
        )
        return existing, False
    stage = (
        await get_stage(ctx, job, stage_id)
        if stage_id
        else await stage_by_category(ctx, job, StageCategory.APPLIED)
    )
    job.applicant_seq += 1
    knockouts = list(
        (
            await ctx.session.scalars(
                select(KnockoutQuestion).where(KnockoutQuestion.job_id == job.id)
            )
        ).all()
    )
    flags = evaluate_knockouts(knockouts, answers or []) if knockouts else []
    when = applied_at or ctx.now
    app = Application(
        id=new_id("app"),
        tenant_id=ctx.tenant,
        candidate_id=candidate.id,
        job_id=job.id,
        stage_id=stage.id,
        status=ApplicationStatus.ACTIVE,
        source_type=source_type,
        source_channel=source_channel,
        posting_id=posting_id,
        referrer_user_id=referrer_user_id,
        extra_sources=[],
        resume_file_id=resume_file_id,
        answers=answers or [],
        cover_letter=cover_letter,
        resana_application_id=resana_application_id,
        grant_id=grant_id,
        applied_at=when,
        owner_id=job.owner_id,
        tags=[],
        stage_entered_at=when,
        intake_status=intake_status,
        knockout_flags=flags,
        screening_status="pending" if job.auto_screen else "skipped",
        needs_review=bool(flags),
        anon_number=job.applicant_seq,
        revealed_to=[],
        last_activity_at=when,
        locale=locale,
    )
    ctx.session.add(app)
    ctx.activity(
        "application.created",
        application_id=app.id,
        job_id=job.id,
        meta={"source": source_type, "channel": source_channel},
    )
    ctx.push_live("application.created", job_id=job.id, application_id=app.id, stage_id=stage.id)
    return app, True


async def is_anonymous(ctx: Ctx, app: Application, stage: Stage | None = None) -> bool:
    settings = await settings_dict(ctx)
    if not settings.get("anonymous_review", True):
        return False
    stage = stage or await ctx.session.get(Stage, app.stage_id)
    return bool(stage and stage.anonymous and ctx.principal.sub not in (app.revealed_to or []))


def display_name(
    app: Application, candidate: Candidate | None, anonymous: bool, locale: str = "en"
) -> str:
    if anonymous or candidate is None:
        return anonymous_label(app.anon_number, locale)
    return candidate.name


async def tells_applicant(ctx: Ctx, app: Application, job: Job, stage_id: str | None) -> bool:
    if ctx.principal.is_human or not app.resana_application_id or stage_id is None:
        return False
    before = await get_stage(ctx, job, app.stage_id)
    after = await get_stage(ctx, job, stage_id)
    return CORE_STATUS[StageCategory(before.category)] != CORE_STATUS[StageCategory(after.category)]


async def move(
    ctx: Ctx, app: Application, job: Job, to_stage_id: str, note: str | None = None
) -> dict[str, Any]:
    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    target = await get_stage(ctx, job, to_stage_id)
    try:
        check_move(StageCategory(target.category), application_status=app.status)
    except PipelineError as exc:
        raise ProblemError(409, "invalid-stage-transition", str(exc)) from exc
    if target.id == app.stage_id:
        raise ProblemError(409, "invalid-stage-transition", "already in this stage")
    source = await get_stage(ctx, job, app.stage_id)
    app.previous_stage_id = app.stage_id
    app.stage_id = target.id
    app.stage_entered_at = ctx.now
    app.moved_by = ctx.principal.sub
    app.undo_until = ctx.now + timedelta(seconds=UNDO_WINDOW_SECONDS)
    app.sla_breached = False
    app.last_activity_at = ctx.now
    app.first_reviewed_at = app.first_reviewed_at or (ctx.now if ctx.principal.is_human else None)
    await cancel_pending(ctx, app.id, kinds={"still_reviewing"})
    held = await automation.on_stage(ctx, app, job, target, hold_until=app.undo_until)
    app.bump()
    ctx.activity(
        "application.moved",
        application_id=app.id,
        job_id=job.id,
        meta={
            "from": source.id,
            "to": target.id,
            "from_name": source.name,
            "to_name": target.name,
            "note": note,
        },
    )
    _emit_stage_changed(ctx, app, job, source, target)
    ctx.push_live("application.moved", job_id=job.id, application_id=app.id, stage_id=target.id)
    return {
        "application_id": app.id,
        "from_stage": source.id,
        "to_stage": target.id,
        "undo_until": app.undo_until,
        "held_actions": held,
    }


def _emit_stage_changed(
    ctx: Ctx,
    app: Application,
    job: Job,
    source: Stage | None,
    target: Stage,
    reason: str | None = None,
    pool: bool = False,
) -> None:
    ctx.emit(
        "kadr.application.stage_changed",
        {
            "application_id": app.id,
            "job_id": job.id,
            "from_stage": source.id if source else None,
            "to_stage": target.id,
            "stage_category": target.category,
            "core_status": CORE_STATUS[StageCategory(target.category)],
            "status": app.status,
            "actor": ctx.principal.actor,
            "reason_code": reason,
            "pool_suggested": pool,
            "resana_application_id": app.resana_application_id,
        },
    )


async def undo(ctx: Ctx, app: Application, job: Job) -> dict[str, Any]:
    if app.moved_by != ctx.principal.sub or app.previous_stage_id is None:
        raise ProblemError(409, "undo-window-expired", "nothing to undo")
    if app.undo_until is None or ctx.now > app.undo_until:
        raise ProblemError(409, "undo-window-expired")
    current = await get_stage(ctx, job, app.stage_id)
    previous = await get_stage(ctx, job, app.previous_stage_id)
    cancelled = await cancel_pending(ctx, app.id, hold_reason="undo_window")
    await automation.undo_runs(ctx, app, app.stage_entered_at)
    app.stage_id = previous.id
    app.previous_stage_id = None
    app.undo_until = None
    app.stage_entered_at = ctx.now
    app.bump()
    ctx.activity(
        "application.move_undone",
        application_id=app.id,
        job_id=job.id,
        meta={"to": previous.id, "cancelled_messages": cancelled},
    )
    _emit_stage_changed(ctx, app, job, current, previous)
    ctx.push_live("application.moved", job_id=job.id, application_id=app.id, stage_id=previous.id)
    return {"application_id": app.id, "stage_id": previous.id, "cancelled_messages": cancelled}


async def _reason(ctx: Ctx, code: str) -> RejectionReason:
    reason = await ctx.session.scalar(
        select(RejectionReason).where(
            RejectionReason.code == code, RejectionReason.active.is_(True)
        )
    )
    if reason is None:
        raise ProblemError(422, "validation-error", f"unknown rejection reason {code}")
    return reason


async def reject(ctx: Ctx, app: Application, job: Job, body: RejectIn) -> dict[str, Any]:
    if not ctx.principal.is_human:
        await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
        draft = await draft_rejection(ctx, app, job, body.reason_code, rationale="")
        return {
            "problem": {
                "status": 403,
                "slug": "requires-human",
                "draft_id": draft.id,
                "detail": "final rejection is a human decision; a draft is waiting in the approvals inbox",
            }
        }
    access = await authz.access_to_job(ctx, job, app)
    hm_ok = bool((await settings_dict(ctx)).get("hm_can_reject"))
    if not access.allows(Action.APPLICATION_REJECT, hm_can_reject=hm_ok):
        if access.role == Role.HIRING_MANAGER and access.on_team:
            draft = await draft_rejection(
                ctx,
                app,
                job,
                body.reason_code,
                rationale="hiring manager proposal",
                kind="propose_reject",
            )
            return {
                "proposed": True,
                "draft_id": draft.id,
                "application_id": app.id,
                "status": app.status,
            }
        raise ProblemError(403, "not-on-hiring-team")
    if (
        app.status not in OPEN_APPLICATION_STATUSES
        or app.status == ApplicationStatus.REJECTION_SCHEDULED
    ):
        raise ProblemError(
            409, "invalid-stage-transition", f"cannot reject an application in status {app.status}"
        )
    await _reason(ctx, body.reason_code)
    return await _do_reject(ctx, app, job, body)


async def _do_reject(ctx: Ctx, app: Application, job: Job, body: RejectIn) -> dict[str, Any]:
    settings = await settings_dict(ctx)
    cal = await calendar(ctx)
    if body.send == "now":
        send_at = ctx.now
    elif body.send == "scheduled" and body.send_at:
        send_at = body.send_at
    elif body.send == "none" or settings.get("rejection_timing") == "immediate":
        send_at = ctx.now
    else:
        send_at = cal.first_business_minute_after(ctx.now, next_day=True)
    app.rejection_reason_code = body.reason_code
    app.rejected_by = ctx.principal.sub
    message_id = None
    if body.send != "none":
        channels: tuple[str, ...] = ("email", "sms") if body.channel == "both" else (body.channel,)
        msgs = await message_candidate(
            ctx,
            app,
            "reject",
            channels=channels,
            require_contact=True,
            send_at=send_at,
            template_id=body.template_id,
            body=body.body,
            subject=body.subject,
        )
        message_id = msgs[0].id if msgs else None
        app.rejection_message_id = message_id
    ctx.audit(
        "application.rejected", app.id, {"reason": body.reason_code, "send_at": send_at.isoformat()}
    )
    if send_at > ctx.now + timedelta(seconds=5):
        app.status = ApplicationStatus.REJECTION_SCHEDULED
        app.rejection_send_at = send_at
        app.bump()
        ctx.activity(
            "application.rejection_scheduled",
            application_id=app.id,
            job_id=job.id,
            meta={"reason": body.reason_code, "send_at": send_at.isoformat()},
        )
        ctx.push_live("application.updated", job_id=job.id, application_id=app.id)
        return {
            "application_id": app.id,
            "status": app.status,
            "send_at": send_at,
            "message_id": message_id,
        }
    await finalize_rejection(ctx, app, job)
    return {
        "application_id": app.id,
        "status": app.status,
        "send_at": send_at,
        "message_id": message_id,
    }


async def finalize_rejection(ctx: Ctx, app: Application, job: Job) -> None:
    source = await ctx.session.get(Stage, app.stage_id)
    target = await stage_by_category(ctx, job, StageCategory.REJECTED)
    app.status = ApplicationStatus.REJECTED
    if app.screening_status != "done":
        app.screening_status = "skipped"
    app.previous_stage_id = app.stage_id
    app.stage_id = target.id
    app.stage_entered_at = ctx.now
    app.rejection_send_at = None
    app.rejection_notified = app.rejection_message_id is not None
    app.bump()
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    pool = bool(candidate and candidate.talent_pool_opt_in)
    ctx.activity(
        "application.rejected",
        application_id=app.id,
        job_id=job.id,
        meta={"reason": app.rejection_reason_code},
    )
    _emit_stage_changed(ctx, app, job, source, target, reason=app.rejection_reason_code, pool=pool)
    ctx.push_live("application.moved", job_id=job.id, application_id=app.id, stage_id=target.id)


async def cancel_rejection(ctx: Ctx, app: Application, job: Job) -> Application:
    await authz.ensure_job(ctx, job, Action.APPLICATION_REJECT, app)
    if app.status != ApplicationStatus.REJECTION_SCHEDULED:
        raise conflict("no scheduled rejection")
    if app.rejection_send_at is None or ctx.now >= app.rejection_send_at:
        raise ProblemError(
            409, "undo-window-expired", "the rejection message has already been sent"
        )
    await cancel_pending(ctx, app.id, kinds={"reject"})
    app.status = ApplicationStatus.ACTIVE
    app.rejection_send_at = None
    app.rejection_reason_code = None
    app.rejection_message_id = None
    app.bump()
    ctx.activity("application.rejection_cancelled", application_id=app.id, job_id=job.id)
    ctx.audit("application.rejection_cancelled", app.id)
    return app


async def reopen(
    ctx: Ctx,
    app: Application,
    job: Job,
    stage_id: str | None,
    body: Text | str | None,
    template_id: str | None,
) -> Application:
    await authz.ensure_job(ctx, job, Action.APPLICATION_REJECT, app)
    if app.status not in (ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN):
        raise conflict("only rejected or withdrawn applications can be reopened")
    if app.rejection_notified and not (body or template_id):
        raise ProblemError(
            422,
            "validation-error",
            "the candidate was told the result; reopening needs a new message",
        )
    target = (
        await get_stage(ctx, job, stage_id)
        if stage_id
        else await stage_by_category(ctx, job, StageCategory.SCREEN)
    )
    if target.category in (StageCategory.HIRED, StageCategory.REJECTED):
        raise ProblemError(409, "invalid-stage-transition", "reopen into an active stage")
    source = await ctx.session.get(Stage, app.stage_id)
    app.status = ApplicationStatus.ACTIVE
    app.stage_id = target.id
    app.stage_entered_at = ctx.now
    app.rejection_reason_code = None
    app.withdrawn_at = None
    app.bump()
    if body or template_id:
        await message_candidate(
            ctx,
            app,
            "custom",
            channels=("email",),
            template_id=template_id,
            body=body,
            subject={"en": "An update on your application", "fa": "خبر تازه درباره‌ی درخواست شما"},
        )
    ctx.activity(
        "application.reopened", application_id=app.id, job_id=job.id, meta={"stage": target.id}
    )
    _emit_stage_changed(ctx, app, job, source, target)
    return app


async def hire(
    ctx: Ctx, app: Application, job: Job, start_date: str, *, via_offer: bool = False
) -> Application:
    if not ctx.principal.is_human and not via_offer:
        raise requires_human("recording a hire is a human decision")
    if not via_offer:
        await authz.ensure_job(ctx, job, Action.APPLICATION_HIRE, app)
    if app.status not in OPEN_APPLICATION_STATUSES:
        raise ProblemError(
            409, "invalid-stage-transition", f"cannot hire an application in status {app.status}"
        )
    source = await ctx.session.get(Stage, app.stage_id)
    target = await stage_by_category(ctx, job, StageCategory.HIRED)
    app.status = ApplicationStatus.HIRED
    if app.screening_status != "done":
        app.screening_status = "skipped"
    app.stage_id = target.id
    app.stage_entered_at = ctx.now
    app.hired_at = ctx.now
    app.start_date = start_date
    app.bump()
    job.hired_count += 1
    ctx.activity(
        "application.hired",
        application_id=app.id,
        job_id=job.id,
        meta={"start_date": start_date, "via_offer": via_offer},
    )
    ctx.audit("application.hired", app.id, {"job_id": job.id})
    _emit_stage_changed(ctx, app, job, source, target)
    ctx.emit(
        "kadr.candidate.hired",
        {
            "application_id": app.id,
            "candidate_id": app.candidate_id,
            "job_id": job.id,
            "hired_at": ctx.now.isoformat(),
            "source": app.source_type,
        },
    )
    if job.hired_count >= job.headcount and job.status in (JobStatus.OPEN, JobStatus.PAUSED):
        await mark_filled(ctx, job)
    members = (
        await ctx.session.scalars(
            select(HiringTeamMember.user_id).where(HiringTeamMember.job_id == job.id)
        )
    ).all()
    ctx.notify(
        list(members),
        "hired",
        notice("hired", job=job_name(job)),
        link=f"/applications/{app.id}",
    )
    ctx.push_live("application.moved", job_id=job.id, application_id=app.id, stage_id=target.id)
    return app


async def withdraw(ctx: Ctx, app: Application, job: Job, *, by_candidate: bool) -> Application:
    if app.status not in OPEN_APPLICATION_STATUSES:
        raise conflict("application is already closed")

    app.status = ApplicationStatus.WITHDRAWN
    if app.screening_status != "done":
        app.screening_status = "skipped"
    app.withdrawn_at = ctx.now
    await cancel_pending(ctx, app.id)
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.application_id == app.id, Interview.status.in_(["proposed", "scheduled"])
            )
        )
    ).all()
    for interview in interviews:
        interview.status = "cancelled"
    app.bump()
    stage = await ctx.session.get(Stage, app.stage_id)
    actor = {"type": "candidate", "id": app.candidate_id} if by_candidate else None
    ctx.activity("application.withdrawn", application_id=app.id, job_id=job.id, actor=actor)
    if stage is not None:
        _emit_stage_changed(ctx, app, job, stage, stage)
    if app.owner_id:
        ctx.notify(
            [app.owner_id],
            "withdrawn",
            notice("withdrawn", job=job_name(job)),
            link=f"/applications/{app.id}",
        )
    return app


async def transfer(
    ctx: Ctx, app: Application, job: Job, to_job_id: str, rescreen: bool
) -> Application:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE, app)
    target_job = await ctx.session.get(Job, to_job_id)
    if target_job is None:
        raise not_found("job")
    await authz.ensure_job(ctx, target_job, Action.JOB_MANAGE)
    clash = await already_applied(ctx, app.candidate_id, to_job_id)
    if clash:
        raise ProblemError(409, "duplicate-application", existing_application_id=clash)
    first = await stage_by_category(ctx, target_job, StageCategory.APPLIED)
    from_job = job.id
    target_job.applicant_seq += 1
    app.job_id = target_job.id
    app.stage_id = first.id
    app.stage_entered_at = ctx.now
    app.anon_number = target_job.applicant_seq
    app.band = None
    app.needs_review = False
    app.screening_status = "pending" if rescreen else "skipped"
    app.bump()
    ctx.activity(
        "application.transferred",
        application_id=app.id,
        job_id=target_job.id,
        meta={"from_job": from_job, "to_job": target_job.id},
    )
    if rescreen:
        ctx.command(
            "screening_requests",
            app.id,
            {
                "command": "screen",
                "application_id": app.id,
                "job_id": target_job.id,
                "reason": "transfer",
            },
        )
    return app


async def draft_rejection(
    ctx: Ctx, app: Application, job: Job, reason_code: str, *, rationale: str, kind: str = "reject"
) -> ActionDraft:
    draft = ActionDraft(
        id=new_id("drf"),
        tenant_id=ctx.tenant,
        kind=kind,
        subject_id=app.id,
        job_id=job.id,
        payload={"reason_code": reason_code, "rationale": rationale},
        requested_by_type=ctx.principal.actor_type,
        requested_by_id=ctx.principal.agent_id or ctx.principal.sub,
        status="pending",
        expires_at=ctx.now + DRAFT_TTL,
    )
    ctx.session.add(draft)
    if kind == "propose_reject":
        app.needs_review = True
    ctx.activity(
        "application.rejection_drafted",
        application_id=app.id,
        job_id=job.id,
        ref=draft.id,
        meta={"kind": kind},
    )
    ctx.notify(
        [job.owner_id],
        "draft_waiting",
        notice("draft_waiting", job=job_name(job)),
        link=f"/approvals?focus={draft.id}",
    )
    await ctx.session.flush()
    return draft


async def follow(ctx: Ctx, subject_type: str, subject_id: str, *, on: bool = True) -> None:
    existing = await ctx.session.scalar(
        select(Follow).where(
            Follow.user_id == ctx.principal.sub,
            Follow.subject_type == subject_type,
            Follow.subject_id == subject_id,
        )
    )
    if on and existing is None:
        ctx.session.add(
            Follow(
                id=new_id("fol"),
                tenant_id=ctx.tenant,
                user_id=ctx.principal.sub,
                subject_type=subject_type,
                subject_id=subject_id,
            )
        )
    elif not on and existing is not None:
        await ctx.session.delete(existing)


async def is_following(ctx: Ctx, subject_id: str) -> bool:
    return bool(
        await ctx.session.scalar(
            select(Follow.id).where(
                Follow.user_id == ctx.principal.sub, Follow.subject_id == subject_id
            )
        )
    )


async def reveal_identity(ctx: Ctx, app: Application, job: Job, reason: str) -> Application:
    await authz.ensure_job(ctx, job, Action.IDENTITY_REVEAL, app)
    if ctx.principal.sub not in app.revealed_to:
        app.revealed_to = [*app.revealed_to, ctx.principal.sub]
    ctx.audit("identity.revealed", app.id, {"reason": reason, "job_id": job.id})
    ctx.activity(
        "application.identity_revealed",
        application_id=app.id,
        job_id=job.id,
        meta={"reason": reason},
    )
    return app


async def preview_bulk_move(ctx: Ctx, body: BulkMovePreviewIn) -> dict[str, Any]:
    if len(set(body.application_ids)) != len(body.application_ids):
        raise ProblemError(422, "validation-error", "select each application once")
    job, _ = await authz.load_job(ctx, body.job_id)
    target = await get_stage(ctx, job, body.to_stage_id)
    if target.category in (StageCategory.HIRED, StageCategory.REJECTED):
        raise ProblemError(422, "validation-error", "use the dedicated decision action")
    rows = {
        row.id: row
        for row in await ctx.session.scalars(
            select(Application).where(
                Application.tenant_id == ctx.tenant,
                Application.job_id == job.id,
                Application.id.in_(body.application_ids),
            )
        )
    }
    results: list[dict[str, Any]] = []
    for app_id in body.application_ids:
        result: dict[str, Any] = {"application_id": app_id, "ok": False}
        app = rows.get(app_id)
        if app is None:
            result["error"] = "unavailable"
        else:
            try:
                await authz.ensure_job(ctx, job, Action.JOB_VIEW, app)
                await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
                check_move(StageCategory(target.category), application_status=app.status)
                if app.stage_id == target.id:
                    result["error"] = "already-in-stage"
                else:
                    result.update(ok=True, version=app.version)
            except ProblemError:
                result["error"] = "unavailable"
            except PipelineError:
                result["error"] = "inactive"
        results.append(result)
    return {"job_id": job.id, "to_stage_id": target.id, "results": results}


def _move_versions(body: BulkIn) -> dict[str, int] | None:
    if body.action != "move":
        return None
    target = body.params.get("to_stage_id")
    ids = set(body.application_ids)
    if not isinstance(target, str) or not target or len(ids) != len(body.application_ids):
        raise ProblemError(422, "validation-error", "choose a stage and distinct applications")
    if "expected_versions" not in body.params:
        return None
    versions = body.params["expected_versions"]
    if (
        not isinstance(versions, dict)
        or set(versions) != ids
        or not all(type(v) is int and v > 0 for v in versions.values())
        or not isinstance(body.params.get("job_id"), str)
        or body.confirm_count != len(ids)
    ):
        raise ProblemError(422, "validation-error", "confirm only the reviewed applications")
    return versions


async def bulk(ctx: Ctx, body: BulkIn) -> dict[str, Any]:
    if body.action == "message":
        if len(set(body.application_ids)) != len(body.application_ids):
            raise ProblemError(422, "validation-error", "choose distinct applications")
        channels = body.params.get("channels", ["email"])
        if (
            not isinstance(channels, list)
            or not channels
            or any(item not in ("email", "sms") for item in channels)
        ):
            raise ProblemError(422, "validation-error", "choose email or SMS")
    versions = _move_versions(body)
    if versions:
        await ctx.session.execute(
            select(Application.id)
            .where(
                Application.tenant_id == ctx.tenant,
                Application.job_id == body.params["job_id"],
                Application.id.in_(body.application_ids),
            )
            .order_by(Application.id)
            .with_for_update()
        )

    if body.action == "reject":
        if not ctx.principal.is_human:
            raise requires_human("bulk rejection is a human decision")
        if body.confirm_count != len(body.application_ids):
            raise ProblemError(
                422,
                "validation-error",
                "confirm the exact number of people to reject",
                expected=len(body.application_ids),
            )
    op = BulkOperation(
        id=new_id("bulk"),
        tenant_id=ctx.tenant,
        action=body.action,
        application_ids=body.application_ids,
        params=body.params,
        status="running",
        results=[],
        requested_by=ctx.principal.sub,
    )
    ctx.session.add(op)
    if body.action == "export":
        if len(set(body.application_ids)) != len(body.application_ids):
            raise ProblemError(422, "validation-error", "choose distinct applications")
        export = await privacy.export_applications_csv(
            ctx, {"application_ids": body.application_ids}
        )
        included = set(export.filters["application_ids"])
        results: list[dict[str, Any]] = [
            {"application_id": key, "ok": True}
            if key in included
            else {"application_id": key, "ok": False, "error": "not-found"}
            for key in body.application_ids
        ]
        op.params = {"export_id": export.id}
    else:
        results = []
        for app_id in body.application_ids:
            try:
                async with ctx.session.begin_nested():
                    app, job, _ = await authz.load_application(ctx, app_id)
                    await _bulk_one(ctx, body, app, job)
                results.append({"application_id": app_id, "ok": True})
            except ProblemError as exc:
                results.append(
                    {"application_id": app_id, "ok": False, "error": exc.slug, "detail": exc.detail}
                )
    op.results = results
    op.status = "completed"
    op.finished_at = ctx.now
    ok = sum(1 for r in results if r["ok"])
    ctx.audit(f"bulk.{body.action}", op.id, {"total": len(results), "succeeded": ok})
    return {
        "id": op.id,
        "action": op.action,
        "status": op.status,
        "total": len(results),
        "succeeded": ok,
        "failed": len(results) - ok,
        "results": results,
        **bulk_export_link(op),
    }


def bulk_export_link(op: BulkOperation) -> dict[str, str]:
    if op.action != "export" or "export_id" not in op.params:
        return {}
    return {"download_url": f"/v1/exports/{op.params['export_id']}/download"}


async def _bulk_one(ctx: Ctx, body: BulkIn, app: Application, job: Job) -> None:
    params = body.params
    if body.action == "move":
        versions = params.get("expected_versions")
        if versions and (app.job_id != params["job_id"] or app.version != versions[app.id]):
            raise ProblemError(409, "application-changed", "review this application again")
        await move(ctx, app, job, str(params["to_stage_id"]))
    elif body.action == "tag":
        await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
        tags = (set(app.tags) | set(params.get("add", []))) - set(params.get("remove", []))
        app.tags = sorted(tags)
    elif body.action == "assign":
        await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
        app.owner_id = str(params["owner_id"])
    elif body.action == "message":
        await authz.ensure_job(ctx, job, Action.MESSAGE_SEND, app)
        queued = await message_candidate(
            ctx,
            app,
            str(params.get("kind", "custom")),
            channels=tuple(params.get("channels", ["email"])),
            allow_fallback=False,
            require_contact=True,
            template_id=params.get("template_id"),
            body=params.get("body"),
            subject=params.get("subject"),
        )
        if not queued:
            raise ProblemError(
                422, "validation-error", "no contact or content for the chosen channels"
            )
    elif body.action == "reject":
        await reject(ctx, app, job, RejectIn.model_validate(params))


async def stage_counts(ctx: Ctx, job_id: str) -> dict[str, int]:
    rows = (
        await ctx.session.execute(
            select(Application.stage_id, func.count())
            .where(Application.job_id == job_id)
            .group_by(Application.stage_id)
        )
    ).all()
    return {stage_id: int(n) for stage_id, n in rows}


async def scheduled_rejection_due(ctx: Ctx, app: Application) -> bool:
    return (
        app.status == ApplicationStatus.REJECTION_SCHEDULED
        and app.rejection_send_at is not None
        and app.rejection_send_at <= ctx.now
    )


async def pending_messages(ctx: Ctx, app_id: str) -> list[CandidateMessage]:
    return list(
        (
            await ctx.session.scalars(
                select(CandidateMessage)
                .where(CandidateMessage.application_id == app_id)
                .order_by(CandidateMessage.created_at.desc())
            )
        ).all()
    )
