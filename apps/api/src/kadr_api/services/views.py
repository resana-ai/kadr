from typing import Any, Literal

from sqlalchemy import case, func, select

from kadr_api.context import Ctx
from kadr_api.domain import inclusive, money
from kadr_api.domain.permissions import Action, Role
from kadr_api.domain.review import HIDDEN_IN_ANONYMOUS
from kadr_api.models import (
    Application,
    Approval,
    Candidate,
    CandidateFile,
    Criterion,
    Department,
    HiringTeamMember,
    Interview,
    Job,
    JobPosting,
    KnockoutQuestion,
    Location,
    Offer,
    ReviewRequest,
    Stage,
    VoteRow,
)
from kadr_api.schemas.applications import ApplicationOut, CardOut, StageOut
from kadr_api.schemas.jobs import ChannelSummary, JobCounts, JobListItem, JobOut, Salary
from kadr_api.services import approvals, authz, drafting
from kadr_api.services.applications import display_name, is_anonymous, is_following
from kadr_api.services.candidates import contacts_of, profile_for_view
from kadr_api.services.collab import votes
from kadr_api.services.org import members_by_id
from kadr_api.services.publishing import careers_job_url
from kadr_api.services.redact import redact_pages


def salary_words(job: Job) -> dict[str, str] | None:
    if job.salary_currency != "IRR" or (job.salary_min is None and job.salary_max is None):
        return None
    return money.rials_in_words(
        job.salary_min, job.salary_max, money.KINDS.get(job.salary_period, "")
    )


def salary_warning(ctx: Ctx, job: Job) -> Literal["too_low", "too_high"] | None:
    if job.salary_currency != "IRR":
        return None
    return money.range_warning(
        None if job.salary_min is None else job.salary_min // money.RIALS,
        None if job.salary_max is None else job.salary_max // money.RIALS,
        money.KINDS.get(job.salary_period, ""),
        ctx.settings.pay_limits_toman,
    )


def salary_of(job: Job) -> Salary:
    return Salary.model_validate(
        {
            "min": {"amount": job.salary_min, "currency": job.salary_currency}
            if job.salary_min is not None
            else None,
            "max": {"amount": job.salary_max, "currency": job.salary_currency}
            if job.salary_max is not None
            else None,
            "period": job.salary_period,
            "visible": job.salary_visible,
        }
    )


async def counts_for(ctx: Ctx, job_ids: list[str]) -> dict[str, JobCounts]:
    if not job_ids:
        return {}
    stmt = (
        select(
            Application.job_id,
            func.count(),
            func.sum(case((Stage.category == "applied", 1), else_=0)),
            func.sum(
                case(
                    (Application.needs_review.is_(True) & (Application.status == "active"), 1),
                    else_=0,
                )
            ),
            func.sum(case((Application.status == "active", 1), else_=0)),
            func.sum(case((Application.status == "hired", 1), else_=0)),
        )
        .join(Stage, Stage.id == Application.stage_id)
        .where(Application.job_id.in_(job_ids))
        .group_by(Application.job_id)
    )
    out = {}
    for job_id, total, new, review, active, hired in (await ctx.session.execute(stmt)).all():
        out[job_id] = JobCounts(
            total=total,
            new=int(new or 0),
            needs_review=int(review or 0),
            active=int(active or 0),
            hired=int(hired or 0),
        )
    return out


async def channels_for(ctx: Ctx, job_ids: list[str]) -> dict[str, list[ChannelSummary]]:
    if not job_ids:
        return {}
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(JobPosting.job_id.in_(job_ids)).order_by(JobPosting.created_at)
        )
    ).all()
    out: dict[str, list[ChannelSummary]] = {}
    for p in rows:
        out.setdefault(p.job_id, []).append(
            ChannelSummary(
                id=p.id,
                channel=p.channel,
                label=p.channel_label,
                mode=p.mode,
                status=p.status,
                applies=p.applies,
            )
        )
    return out


async def names(ctx: Ctx, tenant: str) -> tuple[dict[str, str], dict[str, Location]]:
    deps = {d.id: d.name for d in (await ctx.session.scalars(select(Department))).all()}
    locs = {loc.id: loc for loc in (await ctx.session.scalars(select(Location))).all()}
    return deps, locs


async def job_list_items(ctx: Ctx, jobs: list[Job]) -> list[JobListItem]:
    ids = [j.id for j in jobs]
    counts = await counts_for(ctx, ids)
    channels = await channels_for(ctx, ids)
    deps, locs = await names(ctx, ctx.tenant)
    return [
        JobListItem.model_validate(
            {
                "id": j.id,
                "title": j.title,
                "status": j.status,
                "department": deps.get(j.department_id or ""),
                "location": locs[j.location_id].name if j.location_id in locs else None,
                "city": j.city,
                "remote_type": j.remote_type,
                "employment_type": j.employment_type,
                "headcount": j.headcount,
                "hired_count": j.hired_count,
                "counts": counts.get(j.id, JobCounts()),
                "channels": channels.get(j.id, []),
                "owner_id": j.owner_id,
                "updated_at": j.updated_at,
                "created_at": j.created_at,
                "published_at": j.published_at,
            }
        )
        for j in jobs
    ]


async def job_out(ctx: Ctx, job: Job) -> JobOut:
    criteria = (
        await ctx.session.scalars(
            select(Criterion).where(Criterion.job_id == job.id).order_by(Criterion.position)
        )
    ).all()
    knockouts = (
        await ctx.session.scalars(
            select(KnockoutQuestion)
            .where(KnockoutQuestion.job_id == job.id)
            .order_by(KnockoutQuestion.position)
        )
    ).all()
    team = (
        await ctx.session.scalars(select(HiringTeamMember).where(HiringTeamMember.job_id == job.id))
    ).all()
    members = await members_by_id(ctx)
    counts = (await counts_for(ctx, [job.id])).get(job.id, JobCounts())
    channels = (await channels_for(ctx, [job.id])).get(job.id, [])
    approval = await ctx.session.scalar(
        select(Approval).where(Approval.subject_id == job.id).order_by(Approval.created_at.desc())
    )
    dep = await ctx.session.get(Department, job.department_id) if job.department_id else None
    loc = await ctx.session.get(Location, job.location_id) if job.location_id else None
    access = await authz.access_to_job(ctx, job)
    data: dict[str, Any] = {
        **{
            c: getattr(job, c)
            for c in (
                "id",
                "slug",
                "title",
                "title_en",
                "status",
                "department_id",
                "location_id",
                "city",
                "remote_type",
                "employment_type",
                "seniority",
                "headcount",
                "hired_count",
                "description_fa",
                "description_en",
                "pipeline_id",
                "owner_id",
                "criteria_version",
                "criteria_confirmed_by",
                "criteria_confirmed_at",
                "inclusive_flags",
                "inclusive_overrides",
                "auto_screen",
                "auto_ack",
                "content_version",
                "approved_version",
                "version",
                "published_at",
                "closed_at",
                "closed_reason",
                "created_at",
                "updated_at",
                "inbound_address",
            )
        },
        "ai_meta": {k: v for k, v in job.ai_meta.items() if k != "draft"},
        "draft": drafting.state_of(job),
        "draft_comparison": (job.ai_meta.get("draft") or {}).get("comparison")
        if job.status == "draft"
        and (
            access.allows(Action.JOB_MANAGE)
            or (access.on_team and access.role == Role.HIRING_MANAGER)
        )
        else None,
        "salary": salary_of(job),
        "salary_in_words": salary_words(job),
        "salary_warning": salary_warning(ctx, job),
        "department": dep.name if dep else None,
        "location": loc.name if loc else None,
        "criteria": [
            {
                "id": c.id,
                "text": c.text,
                "kind": c.kind,
                "weight": c.weight,
                "skill_ref": c.skill_ref,
                "suggested": c.suggested,
            }
            for c in criteria
        ],
        "knockouts": [
            {
                "id": k.id,
                "question": k.question,
                "answer_type": k.answer_type,
                "expected": k.expected,
                "justification": k.justification,
            }
            for k in knockouts
        ],
        "unresolved_flags": inclusive.unresolved(job.inclusive_flags, job.inclusive_overrides),
        "team": [
            {
                "user_id": t.user_id,
                "name": members[t.user_id].name if t.user_id in members else t.user_id,
                "role_in_job": t.role_in_job,
                "email": members[t.user_id].email if t.user_id in members else None,
            }
            for t in team
        ],
        "counts": counts,
        "channels": channels,
        "approval": {
            "id": approval.id,
            "status": approval.status,
            "approver_ids": approval.approver_ids,
            "decisions": approval.decisions,
            "can_decide": approval.status == "pending"
            and ctx.principal.sub in approval.approver_ids,
            **await approvals.state(ctx, approval),
            "requested_by": approval.requested_by,
            "subject_version": approval.subject_version,
        }
        if approval
        else None,
        "careers_url": await careers_job_url(ctx, job),
        "my_team_role": access.team_role,
        "capabilities": {
            "manage": access.allows(Action.JOB_MANAGE),
            "move": access.allows(Action.APPLICATION_MOVE),
            "reject": access.allows(Action.APPLICATION_REJECT),
            "offer": access.allows(Action.OFFER_MANAGE),
            "reports": access.allows(Action.REPORTS_VIEW),
            "export": access.allows(Action.EXPORT_CANDIDATES),
            "edit_draft": job.status == "draft"
            and (access.on_team or access.role in (Role.OWNER, Role.ADMIN)),
            "confirm_criteria": (access.on_team or access.role in (Role.OWNER, Role.ADMIN))
            and access.role not in (Role.INTERVIEWER, Role.VIEWER),
        },
    }
    return JobOut.model_validate(data)


def stage_out(stage: Stage, count: int = 0) -> StageOut:
    return StageOut(
        id=stage.id,
        name=stage.name,
        name_en=stage.name_en,
        position=stage.position,
        category=stage.category,
        core_status=stage.core_status,
        sla_hours=stage.sla_hours,
        anonymous=stage.anonymous,
        kit=stage.kit,
        count=count,
        application_count=count,
    )


async def cards(
    ctx: Ctx, rows: list[tuple[Application, Stage]], jobs: dict[str, Job] | None = None
) -> list[CardOut]:
    cand_ids = {a.candidate_id for a, _ in rows}
    candidates = {
        c.id: c
        for c in (
            await ctx.session.scalars(select(Candidate).where(Candidate.id.in_(cand_ids or {"-"})))
        ).all()
    }
    app_ids = [a.id for a, _ in rows]
    vote_rows = (
        await ctx.session.scalars(
            select(VoteRow).where(VoteRow.application_id.in_(app_ids or ["-"]))
        )
    ).all()
    mine = {v.application_id: v.vote for v in vote_rows if v.user_id == ctx.principal.sub}
    totals: dict[str, int] = {}
    for v in vote_rows:
        totals[v.application_id] = totals.get(v.application_id, 0) + 1
    out = []
    for app, stage in rows:
        anon = await is_anonymous(ctx, app, stage)
        cand = candidates.get(app.candidate_id)
        sla = bool(
            stage.sla_hours
            and (ctx.now - app.stage_entered_at).total_seconds() > stage.sla_hours * 3600
            and app.status == "active"
        )
        out.append(
            CardOut.model_validate(
                {
                    "id": app.id,
                    "candidate_id": app.candidate_id,
                    "display_name": display_name(app, cand, anon, ctx.locale),
                    "anonymized": anon,
                    "stage_id": app.stage_id,
                    "status": app.status,
                    "band": app.band,
                    "screening_status": app.screening_status,
                    "needs_review": app.needs_review,
                    "knockout_flags": app.knockout_flags,
                    "source": {
                        "type": app.source_type,
                        "channel": app.source_channel,
                        "posting_id": app.posting_id,
                    },
                    "days_in_stage": max((ctx.now - app.stage_entered_at).days, 0),
                    "sla_breached": sla,
                    "tags": app.tags,
                    "votes": {
                        "mine": mine.get(app.id),
                        "hidden": app.id not in mine,
                        "count": totals.get(app.id, 0),
                    },
                    "applied_at": app.applied_at,
                    "stage_entered_at": app.stage_entered_at,
                    "intake_status": app.intake_status,
                    "headline": None if anon else (cand.headline if cand else None),
                    "city": None if anon else (cand.city if cand else None),
                    "rejection_send_at": app.rejection_send_at,
                    "spam_suspected": app.spam_suspected,
                    "job_id": app.job_id,
                    "job_title": jobs[app.job_id].title if jobs and app.job_id in jobs else None,
                    "owner_id": app.owner_id,
                }
            )
        )
    return out


async def application_out(ctx: Ctx, app: Application, job: Job) -> ApplicationOut:
    access = await authz.access_to_job(ctx, job, app)
    stage = await ctx.session.get(Stage, app.stage_id)
    if not (stage is not None):
        raise RuntimeError("invariant violated")
    anon = await is_anonymous(ctx, app, stage)
    cand = await ctx.session.get(Candidate, app.candidate_id)
    if not (cand is not None):
        raise RuntimeError("invariant violated")
    contact_ok = access.allows(Action.CONTACT_VIEW) and not anon
    emails, phones = await contacts_of(ctx, cand.id, profile=cand) if contact_ok else ([], [])
    profile, sources = await profile_for_view(ctx, cand, anonymous=anon)
    if anon:
        profile = {k: v for k, v in profile.items() if k not in HIDDEN_IN_ANONYMOUS}
    resume_file = (
        await ctx.session.get(CandidateFile, app.resume_file_id) if app.resume_file_id else None
    )
    pages = list(resume_file.parsed_pages) if resume_file else []
    if anon:
        pages = redact_pages(pages, [cand.name, cand.name_latin or "", *emails, *phones])
    knockout_ids = {f["question_id"]: f["flag"] for f in app.knockout_flags}
    answers = [
        {
            "question_id": a.get("question_id", ""),
            "label": a.get("label", ""),
            "value": a.get("value"),
            "knockout": bool(a.get("knockout_ref")),
            "flag": knockout_ids.get(a.get("knockout_ref") or ""),
        }
        for a in app.answers
    ]
    offer = await ctx.session.scalar(
        select(Offer).where(Offer.application_id == app.id).order_by(Offer.created_at.desc())
    )
    interviews = (
        await ctx.session.scalars(
            select(Interview)
            .where(Interview.application_id == app.id)
            .order_by(Interview.created_at.desc())
        )
    ).all()
    review = await ctx.session.scalar(
        select(ReviewRequest)
        .where(ReviewRequest.application_id == app.id)
        .order_by(ReviewRequest.created_at.desc())
    )
    vote_data = await votes(ctx, app, job)
    data: dict[str, Any] = {
        "id": app.id,
        "job_id": job.id,
        "job_title": job.title,
        "candidate": {
            "id": cand.id,
            "display_name": display_name(app, cand, anon, ctx.locale),
            "anonymized": anon,
            "name": None if anon else cand.name,
            "name_latin": None if anon else cand.name_latin,
            "headline": cand.headline,
            "city": None if anon else cand.city,
            "emails": emails,
            "phones": phones,
            "links": [] if anon else cand.links,
            "contact_hidden": not contact_ok,
            "profile": profile,
            "field_sources": sources,
            "talent_pool_opt_in": cand.talent_pool_opt_in,
        },
        "stage": stage_out(stage),
        "start_date": app.start_date if app.status == "hired" and contact_ok else None,
        "status": app.status,
        "source": {
            "type": app.source_type,
            "channel": app.source_channel,
            "posting_id": app.posting_id,
            "referrer_user_id": app.referrer_user_id if access.allows(Action.JOB_MANAGE) else None,
        },
        "extra_sources": app.extra_sources,
        "band": app.band,
        "screening_status": app.screening_status,
        "needs_review": app.needs_review,
        "knockout_flags": app.knockout_flags,
        "answers": answers,
        "cover_letter": app.cover_letter,
        "resume": {
            "file_id": app.resume_file_id,
            "name": resume_file.name if resume_file and not anon else None,
            "parse_status": resume_file.parse_status if resume_file else "missing",
            "pages": pages,
            "anonymized": anon,
        },
        "tags": app.tags,
        "owner_id": app.owner_id,
        "applied_at": app.applied_at,
        "stage_entered_at": app.stage_entered_at,
        "days_in_stage": max((ctx.now - app.stage_entered_at).days, 0),
        "rejection_reason_code": app.rejection_reason_code,
        "rejection_send_at": app.rejection_send_at,
        "rejection_notified": bool(app.rejection_notified),
        "hired_at": app.hired_at,
        "undo_until": app.undo_until
        if app.moved_by == ctx.principal.sub and app.undo_until and app.undo_until > ctx.now
        else None,
        "votes": {
            "mine": vote_data["mine"],
            "hidden": vote_data["hidden"],
            "tally": vote_data["tally"],
            "count": vote_data["count"],
        },
        "following": await is_following(ctx, app.id),
        "intake_status": app.intake_status,
        "version": app.version,
        "referrer_user_id": app.referrer_user_id if access.allows(Action.JOB_MANAGE) else None,
        "capabilities": {
            "move": access.allows(Action.APPLICATION_MOVE),
            "reject": access.allows(Action.APPLICATION_REJECT),
            "hire": access.allows(Action.APPLICATION_HIRE),
            "manage": access.allows(Action.JOB_MANAGE),
            "offer": access.allows(Action.OFFER_MANAGE),
            "reveal": anon and access.allows(Action.IDENTITY_REVEAL),
            "message": access.allows(Action.MESSAGE_SEND),
            "collaborate": access.allows(Action.COLLABORATE),
            "view_contact": contact_ok,
        },
        "offer": {
            "id": offer.id,
            "status": offer.status,
            "expires_at": offer.expires_at.isoformat(),
        }
        if offer
        else None,
        "interviews": [
            {
                "id": i.id,
                "kind": i.kind,
                "status": i.status,
                "starts_at": i.starts_at.isoformat() if i.starts_at else None,
                "interviewers": i.interviewers,
            }
            for i in interviews
        ],
        "review_request": {
            "id": review.id,
            "status": review.status,
            "due_at": review.due_at.isoformat(),
            "reviewer_id": review.reviewer_id,
            "reason": review.reason,
        }
        if review
        else None,
    }
    return ApplicationOut.model_validate(data)
