from typing import Any

from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.notifications import SOMEONE, job_name, notice
from kadr_api.domain.permissions import Action, Role
from kadr_api.domain.review import can_see_others_feedback, vote_tally
from kadr_api.errors import ProblemError, forbidden, not_found
from kadr_api.models import (
    Application,
    Follow,
    HiringTeamMember,
    Interview,
    Job,
    Note,
    Scorecard,
    VoteRow,
)
from kadr_api.services import authz
from kadr_api.services.applications import follow
from kadr_api.services.org import members_by_id
from kadr_common.ids import new_id


async def add_note(
    ctx: Ctx, app: Application, job: Job, *, body: str, mentions: list[str], visibility: str
) -> tuple[Note, list[str]]:
    await authz.ensure_job(ctx, job, Action.COLLABORATE, app)
    team = set(
        (
            await ctx.session.scalars(
                select(HiringTeamMember.user_id).where(HiringTeamMember.job_id == job.id)
            )
        ).all()
    )
    members = await members_by_id(ctx)
    outside = [m for m in mentions if m not in team]
    note = Note(
        id=new_id("note"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        author_type=ctx.principal.actor_type,
        author_id=ctx.principal.agent_id or ctx.principal.sub,
        body=body,
        mentions=mentions,
        visibility=visibility,
        history=[],
    )
    ctx.session.add(note)
    if visibility == "team":
        snippet = body[:120]
        inside = [m for m in mentions if m in team]
        ctx.notify(
            inside,
            "mention",
            notice(
                "mention",
                who=members[ctx.principal.sub].name if ctx.principal.sub in members else SOMEONE,
                job=job_name(job),
            ),
            snippet,
            link=f"/applications/{app.id}",
        )
        ctx.notify(
            outside,
            "mention",
            notice("mention_outside", job=job_name(job)),
            "",
            link=f"/jobs/{job.id}",
        )
        for user_id in inside:
            existing = await ctx.session.scalar(
                select(HiringTeamMember.id).where(
                    HiringTeamMember.job_id == job.id, HiringTeamMember.user_id == user_id
                )
            )
            if existing:
                already = await ctx.session.scalar(
                    select(Follow.id).where(Follow.user_id == user_id, Follow.subject_id == app.id)
                )
                if not already:
                    ctx.session.add(
                        Follow(
                            id=new_id("fol"),
                            tenant_id=ctx.tenant,
                            user_id=user_id,
                            subject_type="application",
                            subject_id=app.id,
                        )
                    )
    await follow(ctx, "application", app.id)
    ctx.activity(
        "note.added",
        application_id=app.id,
        job_id=job.id,
        ref=note.id,
        meta={"visibility": visibility, "by_agent": not ctx.principal.is_human},
    )
    ctx.push_live("note.added", job_id=job.id, application_id=app.id)
    return note, outside


async def list_notes(ctx: Ctx, app: Application, job: Job) -> list[Note]:
    await authz.ensure_job(ctx, job, Action.COLLABORATE, app)
    rows = (
        await ctx.session.scalars(
            select(Note)
            .where(Note.application_id == app.id, Note.deleted_at.is_(None))
            .order_by(Note.created_at)
        )
    ).all()
    return [n for n in rows if n.visibility == "team" or n.author_id == ctx.principal.sub]


async def edit_note(ctx: Ctx, note_id: str, body: str | None, *, delete: bool = False) -> Note:
    note = await ctx.session.get(Note, note_id)
    if note is None or note.deleted_at is not None:
        raise not_found("note")
    if note.author_id != ctx.principal.sub:
        raise forbidden("only the author can change a note")
    if delete:
        note.deleted_at = ctx.now
    elif body is not None:
        note.history = [*note.history, {"body": note.body, "at": note.updated_at.isoformat()}]
        note.body = body
    return note


async def _interviewer_without_own_scorecard(ctx: Ctx, app: Application) -> bool:
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.application_id == app.id, Interview.status != "cancelled"
            )
        )
    ).all()
    mine = [i for i in interviews if ctx.principal.sub in (i.interviewers or [])]
    if not mine:
        return False
    for interview in mine:
        submitted = await ctx.session.scalar(
            select(Scorecard.id).where(
                Scorecard.interview_id == interview.id,
                Scorecard.interviewer_id == ctx.principal.sub,
            )
        )
        if not submitted:
            return True
    return False


async def votes(ctx: Ctx, app: Application, job: Job) -> dict[str, Any]:
    await authz.ensure_job(ctx, job, Action.COLLABORATE, app)
    rows = (
        await ctx.session.scalars(select(VoteRow).where(VoteRow.application_id == app.id))
    ).all()
    mine = next((v.vote for v in rows if v.user_id == ctx.principal.sub), None)
    hidden = mine is None or await _interviewer_without_own_scorecard(ctx, app)
    members = await members_by_id(ctx)
    return {
        "mine": mine,
        "hidden": hidden,
        "votes": []
        if hidden
        else [
            {
                "user_id": v.user_id,
                "name": members[v.user_id].name if v.user_id in members else v.user_id,
                "vote": v.vote,
                "at": v.updated_at,
            }
            for v in rows
        ],
        "tally": None if hidden else vote_tally([v.vote for v in rows]),
        "count": len(rows),
    }


async def cast_vote(ctx: Ctx, app: Application, job: Job, vote: str) -> dict[str, Any]:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human", "votes are cast by people")
    await authz.ensure_job(ctx, job, Action.COLLABORATE, app)
    row = await ctx.session.scalar(
        select(VoteRow).where(
            VoteRow.application_id == app.id, VoteRow.user_id == ctx.principal.sub
        )
    )
    if row is None:
        row = VoteRow(
            id=new_id("vote"),
            tenant_id=ctx.tenant,
            application_id=app.id,
            user_id=ctx.principal.sub,
            vote=vote,
        )
        ctx.session.add(row)
    else:
        row.vote = vote
    ctx.activity("vote.cast", application_id=app.id, job_id=job.id)
    ctx.push_live("vote.cast", job_id=job.id, application_id=app.id)
    await ctx.session.flush()
    return await votes(ctx, app, job)


async def scorecard_visibility(ctx: Ctx, interview: Interview) -> bool:
    is_interviewer = ctx.principal.sub in (interview.interviewers or [])
    own = await ctx.session.scalar(
        select(Scorecard.id).where(
            Scorecard.interview_id == interview.id, Scorecard.interviewer_id == ctx.principal.sub
        )
    )
    role = authz.role(ctx)
    tr = await authz.team_role(ctx, interview.job_id)
    sees_all = role in (Role.OWNER, Role.ADMIN) or tr in (
        "owner_recruiter",
        "recruiter",
        "hiring_manager",
        "coordinator",
    )
    return can_see_others_feedback(
        has_submitted_own=bool(own),
        is_interviewer_of_meeting=is_interviewer,
        role_sees_all=sees_all,
    )
