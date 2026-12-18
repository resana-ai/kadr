from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import HiringTeamMember, Interview, Job
from kadr_api.security import CORE_ACTOR
from kadr_api.services.authz import Access
from kadr_common.platform import PlatformError


class Permissions(BaseModel):
    candidates: Literal["none", "assigned", "all"]
    team: bool
    export: bool


class JobImpact(BaseModel):
    job_id: str
    title: str
    on_team: bool
    before: Permissions
    after: Permissions


class JobAccessPreview(BaseModel):
    org_id: str
    user_id: str
    current: Role
    proposed: Role
    jobs: list[JobImpact]


def project(role: Role, team: str | None, assigned: bool) -> Permissions:
    access = Access(role, team is not None, team, assigned)
    visible = access.allows(Action.JOB_VIEW)
    full = visible and (access.on_team or role in {Role.OWNER, Role.ADMIN})
    return Permissions(
        candidates="all" if full else "assigned" if visible else "none",
        team=access.allows(Action.JOB_MANAGE),
        export=access.allows(Action.EXPORT_CANDIDATES),
    )


async def preview(ctx: Ctx, user_id: str, role: Role) -> JobAccessPreview:
    caller = ctx.principal
    if not caller.is_human and not (
        caller.client_id == CORE_ACTOR
        and caller.agent_id == CORE_ACTOR
        and caller.actor_type == "agent"
    ):
        raise ProblemError(403, "forbidden")
    if caller.role not in {Role.ADMIN, Role.OWNER}:
        raise ProblemError(403, "forbidden")
    try:
        members = {m.user_id: m.role for m in await ctx.platform.org_members(ctx.tenant)}
    except PlatformError as exc:
        raise ProblemError(503, "platform-unavailable") from exc
    if members.get(caller.sub) not in {Role.ADMIN, Role.OWNER}:
        raise ProblemError(403, "forbidden")
    if user_id not in members:
        raise not_found("member")
    current = Role(members[user_id])
    if Role.OWNER in (current, role) and members[caller.sub] != Role.OWNER:
        raise ProblemError(403, "forbidden")
    jobs = await ctx.session.execute(
        select(Job.id, Job.title, HiringTeamMember.role_in_job)
        .outerjoin(
            HiringTeamMember,
            (HiringTeamMember.job_id == Job.id)
            & (HiringTeamMember.tenant_id == ctx.tenant)
            & (HiringTeamMember.user_id == user_id),
        )
        .where(Job.tenant_id == ctx.tenant)
        .order_by(Job.title, Job.id)
    )
    assigned = set(
        await ctx.session.scalars(
            select(Interview.job_id).where(
                Interview.tenant_id == ctx.tenant,
                Interview.status != "cancelled",
                Interview.interviewers.contains([user_id]),
            )
        )
    )
    return JobAccessPreview(
        org_id=ctx.tenant,
        user_id=user_id,
        current=current,
        proposed=role,
        jobs=[
            JobImpact(
                job_id=job_id,
                title=title,
                on_team=team is not None,
                before=project(current, team, job_id in assigned),
                after=project(role, team, job_id in assigned),
            )
            for job_id, title, team in jobs
        ],
    )
