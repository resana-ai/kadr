from dataclasses import dataclass

from sqlalchemy import case, false, func, select, true
from sqlalchemy.sql import ColumnElement

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action, Role, Scope, Subject, can, scope_of
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    HiringTeamMember,
    Interview,
    Job,
    Pipeline,
    Stage,
)
from kadr_api.services.org import settings_dict


@dataclass(frozen=True, slots=True)
class Access:
    role: Role
    on_team: bool
    team_role: str | None
    assigned: bool

    def allows(self, action: Action, *, hm_can_reject: bool = False) -> bool:
        return can(
            self.role, action, Subject(self.on_team, self.assigned), hm_can_reject=hm_can_reject
        )


def role(ctx: Ctx) -> Role:
    if ctx.principal.role is None:
        if ctx.principal.actor_type == "service":
            return Role.ADMIN
        raise ProblemError(403, "not-org-member")
    return ctx.principal.role


async def team_role(ctx: Ctx, job_id: str) -> str | None:
    key = f"team:{job_id}:{ctx.principal.sub}"
    if key not in ctx.cache:
        ctx.cache[key] = await ctx.session.scalar(
            select(HiringTeamMember.role_in_job).where(
                HiringTeamMember.job_id == job_id, HiringTeamMember.user_id == ctx.principal.sub
            )
        )
    value: str | None = ctx.cache[key]
    return value


async def assigned_application_ids(ctx: Ctx, job_id: str | None = None) -> set[str]:
    known: set[str] | None = ctx.cache.get(f"assigned:{job_id}") if job_id else None
    if known is not None:
        return known
    stmt = select(Interview.application_id, Interview.interviewers)
    if job_id:
        stmt = stmt.where(Interview.job_id == job_id)
    rows = (await ctx.session.execute(stmt.where(Interview.status != "cancelled"))).all()
    return {app_id for app_id, interviewers in rows if ctx.principal.sub in (interviewers or [])}


async def warm(ctx: Ctx, job_ids: set[str]) -> None:
    me = ctx.principal.sub
    roles = {
        str(job_id): role_in_job
        for job_id, role_in_job in await ctx.session.execute(
            select(HiringTeamMember.job_id, HiringTeamMember.role_in_job).where(
                HiringTeamMember.job_id.in_(job_ids), HiringTeamMember.user_id == me
            )
        )
    }
    assigned: dict[str, set[str]] = {job_id: set() for job_id in job_ids}
    for job_id, app_id, interviewers in await ctx.session.execute(
        select(Interview.job_id, Interview.application_id, Interview.interviewers).where(
            Interview.job_id.in_(job_ids), Interview.status != "cancelled"
        )
    ):
        if me in (interviewers or []):
            assigned[job_id].add(app_id)
    for job_id in job_ids:
        ctx.cache[f"team:{job_id}:{me}"] = roles.get(job_id)
        ctx.cache[f"assigned:{job_id}"] = assigned[job_id]


async def access_to_job(ctx: Ctx, job: Job, application: Application | None = None) -> Access:
    r = role(ctx)
    tr = await team_role(ctx, job.id)
    assigned = False
    if application is not None and tr is None:
        assigned = application.id in await assigned_application_ids(ctx, job.id)
    elif tr is None and r == Role.INTERVIEWER:
        assigned = bool(await assigned_application_ids(ctx, job.id))
    return Access(r, tr is not None, tr, assigned)


async def ensure_job(
    ctx: Ctx, job: Job, action: Action, application: Application | None = None
) -> Access:
    access = await access_to_job(ctx, job, application)
    hm_reject = (
        bool((await settings_dict(ctx)).get("hm_can_reject"))
        if action == Action.APPLICATION_REJECT
        else False
    )
    if not access.allows(action, hm_can_reject=hm_reject):
        if scope_of(access.role, action, hm_can_reject=hm_reject) in (Scope.TEAM, Scope.ASSIGNED):
            raise ProblemError(403, "not-on-hiring-team")
        raise ProblemError(403, "forbidden", f"your role cannot perform {action.value}")
    return access


async def ensure_stage_manage(ctx: Ctx, stage: Stage) -> None:
    pipe = await ctx.session.get(Pipeline, stage.pipeline_id)
    job = await ctx.session.get(Job, pipe.job_id) if pipe and pipe.job_id else None
    if job is not None:
        await ensure_job(ctx, job, Action.JOB_MANAGE)
    else:
        ensure_org_action(ctx, Action.SETTINGS_MANAGE)


def ensure_org_action(ctx: Ctx, action: Action) -> None:
    r = role(ctx)
    if scope_of(r, action) == Scope.NONE:
        raise ProblemError(403, "forbidden", f"your role cannot perform {action.value}")


def application_scope(ctx: Ctx, *, include_folded: bool = False) -> ColumnElement[bool]:
    scope = scope_of(role(ctx), Action.JOB_VIEW)
    if scope == Scope.ALL:
        return true()
    if scope == Scope.NONE:
        return false()
    me = ctx.principal.sub
    job_key = (
        case(
            (Application.job_id.startswith("merged:"), func.substr(Application.job_id, 8)),
            else_=Application.job_id,
        )
        if include_folded
        else Application.job_id
    )
    on_team = job_key.in_(select(HiringTeamMember.job_id).where(HiringTeamMember.user_id == me))
    if scope == Scope.TEAM:
        return on_team
    assigned = Application.id.in_(
        select(Interview.application_id).where(
            Interview.status != "cancelled", Interview.interviewers.contains([me])
        )
    )
    return on_team | assigned


async def searchable_identity(ctx: Ctx) -> ColumnElement[bool]:
    if not (await settings_dict(ctx)).get("anonymous_review", True):
        return true()
    return Stage.anonymous.is_(False) | Application.revealed_to.contains([ctx.principal.sub])


async def visible_candidate_applications(ctx: Ctx) -> ColumnElement[bool]:
    return (
        application_scope(ctx)
        & (await searchable_identity(ctx))
        & ~Application.job_id.startswith("merged:")
    )


async def candidate_scope(
    ctx: Ctx, *, all_applications: bool = False, directory: bool = False
) -> ColumnElement[bool]:
    visible = await visible_candidate_applications(ctx)
    visible_ids = (
        select(Application.candidate_id)
        .join(Stage, Stage.id == Application.stage_id)
        .where(visible)
    )
    allowed: ColumnElement[bool] = (
        Candidate.id.in_(visible_ids.distinct()).is_(True)
        if directory
        else Candidate.id.in_(visible_ids)
    )
    if role(ctx) in (Role.OWNER, Role.ADMIN):
        allowed = allowed | Candidate.id.not_in(select(Application.candidate_id))
    if all_applications:
        authorized = application_scope(ctx, include_folded=True) & (await searchable_identity(ctx))
        allowed = allowed & Candidate.id.not_in(
            select(Application.candidate_id)
            .outerjoin(Stage, Stage.id == Application.stage_id)
            .where(Stage.id.is_(None) | ~authorized)
        )
    return allowed


def manageable_job_scope(ctx: Ctx) -> ColumnElement[bool]:
    scope = scope_of(role(ctx), Action.JOB_MANAGE)
    if scope == Scope.ALL:
        return true()
    if scope != Scope.TEAM:
        return false()
    return Job.id.in_(
        select(HiringTeamMember.job_id).where(
            HiringTeamMember.user_id == ctx.principal.sub,
            HiringTeamMember.tenant_id == ctx.tenant,
        )
    )


async def visible_job_ids(ctx: Ctx) -> set[str] | None:
    r = role(ctx)
    if r in (Role.OWNER, Role.ADMIN):
        return None
    team = set(
        (
            await ctx.session.scalars(
                select(HiringTeamMember.job_id).where(HiringTeamMember.user_id == ctx.principal.sub)
            )
        ).all()
    )
    rows = (
        await ctx.session.execute(
            select(Interview.job_id, Interview.interviewers).where(Interview.status != "cancelled")
        )
    ).all()
    team |= {job_id for job_id, interviewers in rows if ctx.principal.sub in (interviewers or [])}
    return team


async def load_job(ctx: Ctx, job_id: str, action: Action = Action.JOB_VIEW) -> tuple[Job, Access]:
    job = await ctx.session.get(Job, job_id)
    if job is None or job.tenant_id != ctx.tenant:
        raise not_found("job")
    return job, await ensure_job(ctx, job, action)


async def load_application(
    ctx: Ctx, application_id: str, action: Action = Action.JOB_VIEW
) -> tuple[Application, Job, Access]:
    app = await ctx.session.get(Application, application_id)
    if app is None or app.tenant_id != ctx.tenant:
        raise not_found("application")
    job = await ctx.session.get(Job, app.job_id)
    if job is None:
        raise not_found("application")
    return app, job, await ensure_job(ctx, job, action, app)
