import re
from dataclasses import replace
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select, text

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import Activity, Application, Job, Stage
from kadr_api.schemas.common import Money
from kadr_api.schemas.jobs import JobCreate, Salary
from kadr_api.services import authz, jobs
from kadr_common.platform import PlatformError


class NirooProject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    hire_id: str = Field(pattern=r"^hire_[A-Za-z0-9]{10,35}$")
    user_id: str = Field(pattern=r"^usr_[A-Za-z0-9]{10,35}$")
    title: str = Field(min_length=2, max_length=120)
    city: str | None = Field(min_length=2, max_length=60)
    employment_type: Literal["part_time", "full_time"]
    headcount: int = Field(ge=1, le=500)
    salary_min: int | None = Field(default=None, ge=0, le=10**13)
    salary_max: int | None = Field(default=None, ge=0, le=10**13)
    show_salary: bool = False

    @field_validator("title", "city")
    @classmethod
    def public_text(cls, value: str | None) -> str | None:
        if value is not None and (
            not any(ch.isalpha() for ch in value)
            or not all(ch.isalpha() or ch in " -+#()\u200c" for ch in value)
        ):
            raise ValueError("Only a role name and city are accepted")
        return value

    @model_validator(mode="after")
    def pay_range(self) -> NirooProject:
        if self.salary_min and self.salary_max and self.salary_min > self.salary_max:
            raise ValueError("The lowest pay is above the highest")
        return self


class ProjectStatus(BaseModel):
    job_id: str
    status: str
    headcount: int
    applications: int
    interviewing: int
    offers: int
    hired: int
    updated_at: datetime


class ProjectReceipt(BaseModel):
    job_id: str
    duplicate: bool


def budget(body: NirooProject) -> Salary | None:
    if not (body.salary_min or body.salary_max):
        return None
    return Salary(
        min=Money(amount=body.salary_min) if body.salary_min else None,
        max=Money(amount=body.salary_max) if body.salary_max else None,
        visible=body.show_salary,
    )


async def import_project(ctx: Ctx, body: NirooProject) -> ProjectReceipt:
    if ctx.principal.client_id != "niroo-api" or ctx.principal.sub != "niroo-api":
        raise ProblemError(403, "forbidden")
    if not re.fullmatch(r"org_[A-Za-z0-9]{10,48}", ctx.tenant):
        raise ProblemError(403, "not-org-member")
    try:
        installed = await ctx.platform.installed_products(ctx.tenant)
        if not {"kadr", "niroo"}.issubset(installed):
            raise ProblemError(403, "product-not-installed")
        members = await ctx.platform.org_members(ctx.tenant)
    except PlatformError as exc:
        raise ProblemError(503, "membership-unavailable") from exc
    member = next((m for m in members if m.user_id == body.user_id), None)
    if member is None or member.role not in Role:
        raise ProblemError(403, "not-org-member")
    principal = replace(
        ctx.principal,
        sub=member.user_id,
        name=member.name,
        role=Role(member.role),
        agent_id=ctx.principal.client_id,
    )
    owner = replace(ctx, principal=principal)
    authz.ensure_org_action(owner, Action.JOB_CREATE_DRAFT)
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:ref, 0))"),
        {"ref": f"niroo:{ctx.tenant}:{body.hire_id}"},
    )
    prior = await ctx.session.scalar(
        select(Activity.job_id).where(
            Activity.tenant_id == ctx.tenant,
            Activity.kind == "job.imported_from_niroo",
            Activity.ref == body.hire_id,
        )
    )
    if prior:
        await authz.load_job(owner, prior)
        return ProjectReceipt(job_id=prior, duplicate=True)
    job = await jobs.create_job(
        owner,
        JobCreate(
            title=body.title,
            city=body.city,
            headcount=body.headcount,
            employment_type=body.employment_type,
            salary=budget(body),
        ),
    )
    ctx.activity("job.imported_from_niroo", job_id=job.id, ref=body.hire_id)
    ctx.audit("job.imported_from_niroo", job.id, {"hire_id": body.hire_id, "by": body.user_id})
    return ProjectReceipt(job_id=job.id, duplicate=False)


async def project_status(ctx: Ctx, hire_id: str) -> ProjectStatus:
    if ctx.principal.client_id != "niroo-api" or ctx.principal.sub != "niroo-api":
        raise ProblemError(403, "forbidden")
    job = await ctx.session.scalar(
        select(Job)
        .join(Activity, Activity.job_id == Job.id)
        .where(
            Activity.tenant_id == ctx.tenant,
            Activity.kind == "job.imported_from_niroo",
            Activity.ref == hire_id,
        )
        .limit(1)
    )
    if job is None:
        raise not_found("project")
    rows = (
        await ctx.session.execute(
            select(Stage.core_status, func.count())
            .join(Application, Application.stage_id == Stage.id)
            .where(Application.job_id == job.id, Application.status != "withdrawn")
            .group_by(Stage.core_status)
        )
    ).all()
    counts = {str(status): int(total) for status, total in rows}
    return ProjectStatus(
        job_id=job.id,
        status=str(job.status),
        headcount=job.headcount,
        applications=sum(counts.values()),
        interviewing=counts.get("interview", 0),
        offers=counts.get("offer", 0),
        hired=counts.get("hired", 0),
        updated_at=job.updated_at,
    )
