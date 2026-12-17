from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from kadr_api.api.common import IfMatch, Limit, etag, offset_page, parse_offset, total_of
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import Activity, ApplicationForm, Department, Job, JobTemplate, Location
from kadr_api.schemas.jobs import (
    AiDraftIn,
    AiDraftOut,
    ApplicationFormIO,
    CloseIn,
    DecisionIn,
    DepartmentIO,
    InclusiveCheckOut,
    JobCreate,
    JobOut,
    JobPatch,
    JobTemplateIO,
    LocationIO,
    PrepareIn,
    ReopenIn,
    RescreenIn,
    RescreenOut,
    SubmitIn,
    TeamIn,
    TeamMemberOut,
)
from kadr_api.security import JobsRead, JobsWrite, SettingsWrite, require
from kadr_api.services import authz, jobs, screening, views
from kadr_api.services.org import ensure_org, found_in, members_by_id
from kadr_common.ids import new_id
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1", tags=["jobs"])


async def reader_ctx(principal: JobsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer_ctx(principal: JobsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


Reader = Depends(reader_ctx)
Writer = Depends(writer_ctx)


@router.get("/jobs")
async def list_jobs(
    ctx: Ctx = Reader,
    status: str | None = None,
    department_id: str | None = None,
    location_id: str | None = None,
    owner_id: str | None = None,
    q: str | None = None,
    updated_since: datetime | None = None,
    limit: Limit = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    await ensure_org(ctx)
    visible = await authz.visible_job_ids(ctx)
    stmt = select(Job)
    if visible is not None:
        stmt = stmt.where(Job.id.in_(visible or {"-"}))
    if status == "active":
        stmt = stmt.where(Job.status.in_(["open", "paused"]))
    elif status and status != "all":
        stmt = stmt.where(Job.status.in_(status.split(",")))
    else:
        stmt = stmt.where(Job.status != "archived")
    if department_id:
        stmt = stmt.where(Job.department_id == department_id)
    if location_id:
        stmt = stmt.where(Job.location_id == location_id)
    if owner_id:
        stmt = stmt.where(Job.owner_id == owner_id)
    if updated_since:
        stmt = stmt.where(Job.updated_at >= updated_since)
    if q:
        stmt = stmt.where(found_in(Job.search_compact, q))
    offset = parse_offset(cursor)
    total = await total_of(ctx.session, stmt)
    rows = list(
        (
            await ctx.session.scalars(
                stmt.order_by(Job.updated_at.desc(), Job.id.desc()).offset(offset).limit(limit + 1)
            )
        ).all()
    )
    items = await views.job_list_items(ctx, rows)
    return offset_page([i.model_dump(mode="json") for i in items], offset, limit, total)


@router.post("/jobs", status_code=201, response_model=JobOut)
async def create_job(body: JobCreate, response: Response, ctx: Ctx = Writer) -> JobOut:
    job = await jobs.create_job(ctx, body)
    etag(response, job.version)
    response.headers["Location"] = f"/v1/jobs/{job.id}"
    return await views.job_out(ctx, job)


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(job_id: str, response: Response, ctx: Ctx = Reader) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    etag(response, job.version)
    return await views.job_out(ctx, job)


@router.patch("/jobs/{job_id}", response_model=JobOut)
async def patch_job(
    job_id: str, body: JobPatch, response: Response, ctx: Ctx = Writer, if_match: IfMatch = None
) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    job = await jobs.patch_job(ctx, job, body, if_match)
    etag(response, job.version)
    return await views.job_out(ctx, job)


@router.delete("/jobs/{job_id}", status_code=204)
async def delete_job(job_id: str, ctx: Ctx = Writer) -> Response:
    job, _ = await authz.load_job(ctx, job_id)
    await jobs.delete_draft(ctx, job)
    return Response(status_code=204)


@router.post("/jobs/{job_id}/ai-draft", response_model=AiDraftOut)
async def ai_draft(job_id: str, body: AiDraftIn, ctx: Ctx = Writer) -> AiDraftOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await jobs.ai_draft(ctx, job, body)


@router.post("/jobs/{job_id}/prepare", status_code=202, response_model=JobOut)
async def prepare(job_id: str, body: PrepareIn, response: Response, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    job = await jobs.prepare_again(ctx, job, body)
    etag(response, job.version)
    return await views.job_out(ctx, job)


@router.post("/jobs/{job_id}/inclusive-check", response_model=InclusiveCheckOut)
async def inclusive_check(job_id: str, ctx: Ctx = Writer) -> InclusiveCheckOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await jobs.inclusive_check(ctx, job)


@router.post("/jobs/{job_id}/criteria/confirm", response_model=JobOut)
async def confirm_criteria(job_id: str, response: Response, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    job = await jobs.confirm_criteria(ctx, job)
    etag(response, job.version)
    return await views.job_out(ctx, job)


@router.post("/jobs/{job_id}/submit")
async def submit(job_id: str, body: SubmitIn, ctx: Ctx = Writer) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    channels = [
        c
        if c.scheduled_at or not body.scheduled_at
        else c.model_copy(update={"scheduled_at": body.scheduled_at})
        for c in body.channels
    ]
    return await jobs.submit(ctx, job, channels)


@router.post("/jobs/{job_id}/approve", response_model=JobOut)
async def approve(job_id: str, body: DecisionIn, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    await jobs.decide(ctx, job, approve=True, comment=body.comment, channels=body.channels)
    return await views.job_out(ctx, job)


@router.post("/jobs/{job_id}/request-changes", response_model=JobOut)
async def request_changes(job_id: str, body: DecisionIn, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    await jobs.decide(ctx, job, approve=False, comment=body.comment, channels=None)
    return await views.job_out(ctx, job)


@router.post("/jobs/{job_id}/duplicate", status_code=201, response_model=JobOut)
async def duplicate(job_id: str, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    copy = await jobs.duplicate(ctx, job)
    return await views.job_out(ctx, copy)


@router.post("/jobs/{job_id}/pause", response_model=JobOut)
async def pause(job_id: str, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await views.job_out(ctx, await jobs.transition(ctx, job, "pause"))


@router.post("/jobs/{job_id}/resume", response_model=JobOut)
async def resume(job_id: str, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await views.job_out(ctx, await jobs.transition(ctx, job, "resume"))


@router.post("/jobs/{job_id}/close")
async def close(job_id: str, body: CloseIn, ctx: Ctx = Writer) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    open_apps = await jobs.close(ctx, job, body.reason)
    return {
        "job": (await views.job_out(ctx, job)).model_dump(mode="json"),
        "open_applications": open_apps,
        "suggest_result_message": bool(open_apps),
    }


@router.post("/jobs/{job_id}/reopen", response_model=JobOut)
async def reopen(job_id: str, body: ReopenIn, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await views.job_out(ctx, await jobs.reopen(ctx, job, body.headcount))


@router.post("/jobs/{job_id}/archive", response_model=JobOut)
async def archive(job_id: str, ctx: Ctx = Writer) -> JobOut:
    job, _ = await authz.load_job(ctx, job_id)
    return await views.job_out(ctx, await jobs.transition(ctx, job, "archive"))


@router.get("/jobs/{job_id}/team")
async def get_team(job_id: str, ctx: Ctx = Reader) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    members = await members_by_id(ctx)
    rows = await jobs.team(ctx, job)
    return {
        "items": [
            TeamMemberOut(
                user_id=t.user_id,
                name=members[t.user_id].name if t.user_id in members else t.user_id,
                role_in_job=t.role_in_job,
                email=members[t.user_id].email if t.user_id in members else None,
            ).model_dump()
            for t in rows
        ]
    }


@router.put("/jobs/{job_id}/team")
async def put_team(job_id: str, body: TeamIn, ctx: Ctx = Writer) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    members = await members_by_id(ctx)
    rows = await jobs.set_team(ctx, job, body)
    return {
        "items": [
            {
                "user_id": t.user_id,
                "name": members[t.user_id].name if t.user_id in members else t.user_id,
                "role_in_job": t.role_in_job,
            }
            for t in rows
        ]
    }


@router.get("/jobs/{job_id}/application-form", response_model=ApplicationFormIO)
async def get_form(job_id: str, response: Response, ctx: Ctx = Reader) -> ApplicationFormIO:
    job, _ = await authz.load_job(ctx, job_id)
    form = await jobs.get_form(ctx, job)
    etag(response, form.version)
    return ApplicationFormIO.model_validate(
        {
            "fields": form.fields,
            "questions": form.questions,
            "self_id_enabled": form.self_id_enabled,
            "version": form.version,
        }
    )


@router.put("/jobs/{job_id}/application-form", response_model=ApplicationFormIO)
async def put_form(
    job_id: str,
    body: ApplicationFormIO,
    response: Response,
    ctx: Ctx = Writer,
    if_match: IfMatch = None,
) -> ApplicationFormIO:
    job, _ = await authz.load_job(ctx, job_id)
    form: ApplicationForm = await jobs.put_form(ctx, job, body, if_match)
    etag(response, form.version)
    return ApplicationFormIO.model_validate(
        {
            "fields": form.fields,
            "questions": form.questions,
            "self_id_enabled": form.self_id_enabled,
            "version": form.version,
        }
    )


@router.post("/jobs/{job_id}/rescreen", response_model=RescreenOut)
async def rescreen(job_id: str, body: RescreenIn, ctx: Ctx = Writer) -> RescreenOut:
    job, _ = await authz.load_job(ctx, job_id)
    return RescreenOut.model_validate(
        await screening.rescreen(ctx, job, dry_run=body.dry_run, scope=body.scope)
    )


@router.post("/jobs/{job_id}/inbound-address")
async def inbound_address(job_id: str, ctx: Ctx = Writer) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id, Action.JOB_MANAGE)
    if job.inbound_address:
        return {"address": job.inbound_address}
    try:
        res = await ctx.platform.create_inbound_address(ctx.tenant, ref=job.id)
    except PlatformError as exc:
        raise ProblemError(
            503, "platform-unavailable", "the mail service could not create an address"
        ) from exc
    job.inbound_address = res.get("address")
    ctx.activity("job.inbound_address", job_id=job.id)
    return {"address": job.inbound_address}


@router.get("/jobs/{job_id}/activity")
async def job_activity(
    job_id: str, ctx: Ctx = Reader, limit: Limit = 50, cursor: str | None = None
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    offset = parse_offset(cursor)
    rows = (
        await ctx.session.scalars(
            select(Activity)
            .where(Activity.job_id == job.id)
            .order_by(Activity.at.desc(), Activity.id.desc())
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    members = await members_by_id(ctx)
    items = [
        {
            "id": a.id,
            "kind": a.kind,
            "at": a.at,
            "actor": {
                "type": a.actor_type,
                "id": a.actor_id,
                "name": members[a.actor_id].name if a.actor_id in members else None,
            },
            "application_id": a.application_id,
            "ref": a.ref,
            "meta": a.meta,
        }
        for a in rows
    ]
    return offset_page(items, offset, limit)


@router.get("/job-templates")
async def list_templates(ctx: Ctx = Reader) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(JobTemplate).order_by(JobTemplate.name))).all()
    return {"items": [JobTemplateIO.model_validate(r).model_dump() for r in rows]}


@router.post("/job-templates", status_code=201)
async def create_template(body: JobTemplateIO, ctx: Ctx = Writer) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.JOB_CREATE_DRAFT)
    row = JobTemplate(
        id=new_id("tpl"),
        tenant_id=ctx.tenant,
        **body.model_dump(exclude={"id", "criteria", "knockouts"}),
        criteria=[c.model_dump() for c in body.criteria],
        knockouts=[k.model_dump() for k in body.knockouts],
    )
    ctx.session.add(row)
    return JobTemplateIO.model_validate(row).model_dump()


@router.get("/job-templates/{template_id}")
async def get_template(template_id: str, ctx: Ctx = Reader) -> dict[str, Any]:
    row = await ctx.session.get(JobTemplate, template_id)
    if row is None:
        raise not_found("template")
    return JobTemplateIO.model_validate(row).model_dump()


@router.patch("/job-templates/{template_id}")
async def patch_template(
    template_id: str, body: JobTemplateIO, ctx: Ctx = Writer
) -> dict[str, Any]:
    row = await ctx.session.get(JobTemplate, template_id)
    if row is None:
        raise not_found("template")
    for key, value in body.model_dump(
        exclude={"id", "criteria", "knockouts"}, exclude_unset=True
    ).items():
        setattr(row, key, value)
    row.criteria = [c.model_dump() for c in body.criteria]
    row.knockouts = [k.model_dump() for k in body.knockouts]
    return JobTemplateIO.model_validate(row).model_dump()


@router.delete("/job-templates/{template_id}", status_code=204)
async def delete_template(template_id: str, ctx: Ctx = Writer) -> Response:
    row = await ctx.session.get(JobTemplate, template_id)
    if row is None:
        raise not_found("template")
    await ctx.session.delete(row)
    return Response(status_code=204)


@router.get("/departments")
async def departments(ctx: Ctx = Reader) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(Department).order_by(Department.name))).all()
    return {"items": [DepartmentIO.model_validate(r).model_dump() for r in rows]}


@router.post(
    "/departments", status_code=201, dependencies=[Depends(require("kadr.settings:write"))]
)
async def create_department(
    body: DepartmentIO, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = Department(
        id=new_id("dep"),
        tenant_id=ctx.tenant,
        name=body.name,
        parent_id=body.parent_id,
        active=body.active,
    )
    ctx.session.add(row)
    return DepartmentIO.model_validate(row).model_dump()


@router.patch("/departments/{dep_id}")
async def patch_department(
    dep_id: str, body: DepartmentIO, principal: SettingsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = await ctx.session.get(Department, dep_id)
    if row is None:
        raise not_found("department")
    row.name, row.parent_id, row.active = body.name, body.parent_id, body.active
    return DepartmentIO.model_validate(row).model_dump()


@router.delete("/departments/{dep_id}", status_code=204)
async def delete_department(
    dep_id: str, principal: SettingsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> Response:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = await ctx.session.get(Department, dep_id)
    if row is None:
        raise not_found("department")
    used = await ctx.session.scalar(select(Job.id).where(Job.department_id == dep_id).limit(1))
    if used:
        row.active = False
    else:
        await ctx.session.delete(row)
    return Response(status_code=204)


@router.get("/locations")
async def locations(ctx: Ctx = Reader) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(Location).order_by(Location.name))).all()
    return {"items": [LocationIO.model_validate(r).model_dump() for r in rows]}


@router.post("/locations", status_code=201)
async def create_location(
    body: LocationIO, principal: SettingsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = Location(id=new_id("loc"), tenant_id=ctx.tenant, **body.model_dump(exclude={"id"}))
    ctx.session.add(row)
    return LocationIO.model_validate(row).model_dump()


@router.patch("/locations/{loc_id}")
async def patch_location(
    loc_id: str, body: LocationIO, principal: SettingsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = await ctx.session.get(Location, loc_id)
    if row is None:
        raise not_found("location")
    for key, value in body.model_dump(exclude={"id"}).items():
        setattr(row, key, value)
    return LocationIO.model_validate(row).model_dump()


@router.delete("/locations/{loc_id}", status_code=204)
async def delete_location(
    loc_id: str, principal: SettingsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> Response:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    row = await ctx.session.get(Location, loc_id)
    if row is None:
        raise not_found("location")
    used = await ctx.session.scalar(select(Job.id).where(Job.location_id == loc_id).limit(1))
    if used:
        row.active = False
    else:
        await ctx.session.delete(row)
    return Response(status_code=204)
