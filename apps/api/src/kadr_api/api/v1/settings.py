import base64
from datetime import date
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, Depends, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, func, select, update

from kadr_api.api.common import IfMatch, etag
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.lifecycle import CORE_STATUS, PipelineError, StageCategory, validate_pipeline
from kadr_api.domain.offer_steps import MAX_STEPS, parse_steps
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Application,
    Holiday,
    Job,
    Pipeline,
    RejectionReason,
    SavedView,
    Stage,
)
from kadr_api.schemas.applications import PipelineIn, PipelineOut
from kadr_api.security import Authed, JobsRead, SettingsWrite
from kadr_api.services import approvals as approving
from kadr_api.services import authz, inbox, views
from kadr_api.services.allowance import checked_plan
from kadr_api.services.crypto import seal, unseal
from kadr_api.services.feeds import validate_settings as validate_feed_settings
from kadr_api.services.jobs import check_etag
from kadr_api.services.org import (
    DEFAULT_SETTINGS,
    ensure_org,
    org_settings,
    settings_dict,
    sync_holidays,
)
from kadr_common.ids import new_id
from kadr_common.jalali import gregorian_to_jalali

router = APIRouter(prefix="/v1", tags=["settings"])


async def reader(principal: JobsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def admin(principal: SettingsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    return ctx


async def member(principal: Authed, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def pipeline_out(ctx: Ctx, pipe: Pipeline) -> PipelineOut:
    counts = dict(
        (
            await ctx.session.execute(
                select(Application.stage_id, func.count())
                .where(Application.stage_id.in_([s.id for s in pipe.stages] or ["-"]))
                .group_by(Application.stage_id)
            )
        ).all()
    )
    return PipelineOut(
        id=pipe.id,
        name=pipe.name,
        is_template=pipe.is_template,
        job_id=pipe.job_id,
        version=pipe.version,
        stages=[views.stage_out(s, int(counts.get(s.id, 0))) for s in pipe.stages],
    )


@router.get("/pipelines")
async def pipelines(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    await ensure_org(ctx)
    rows = (
        await ctx.session.scalars(
            select(Pipeline).where(Pipeline.is_template.is_(True)).order_by(Pipeline.created_at)
        )
    ).all()
    return {"items": [(await pipeline_out(ctx, p)).model_dump() for p in rows]}


@router.post("/pipelines", status_code=201, response_model=PipelineOut)
async def create_pipeline(body: PipelineIn, ctx: Annotated[Ctx, Depends(admin)]) -> PipelineOut:
    pipe = Pipeline(
        id=new_id("pipe"),
        tenant_id=ctx.tenant,
        name=body.name or ("فرایند جدید" if ctx.locale == "fa" else "New pipeline"),
        is_template=True,
    )
    ctx.session.add(pipe)
    await _apply_stages(ctx, pipe, body)
    await ctx.session.flush()
    await ctx.session.refresh(pipe, ["stages"])
    return await pipeline_out(ctx, pipe)


@router.get("/pipelines/{pipeline_id}", response_model=PipelineOut)
async def get_pipeline(
    pipeline_id: str, response: Response, ctx: Annotated[Ctx, Depends(reader)]
) -> PipelineOut:
    pipe = await ctx.session.get(Pipeline, pipeline_id)
    if pipe is None:
        raise not_found("pipeline")
    etag(response, pipe.version)
    return await pipeline_out(ctx, pipe)


@router.put("/pipelines/{pipeline_id}", response_model=PipelineOut)
async def put_pipeline(
    pipeline_id: str,
    body: PipelineIn,
    response: Response,
    principal: JobsRead,
    ctx: Annotated[Ctx, Depends(get_ctx)],
    if_match: IfMatch = None,
) -> PipelineOut:
    pipe = await ctx.session.get(Pipeline, pipeline_id)
    if pipe is None:
        raise not_found("pipeline")
    if pipe.job_id:
        job = await ctx.session.get(Job, pipe.job_id)
        if not (job is not None):
            raise RuntimeError("invariant violated")
        await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    else:
        authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)

    check_etag(if_match, pipe.version)
    await _apply_stages(ctx, pipe, body)
    if body.name:
        pipe.name = body.name
    pipe.bump()
    await ctx.session.flush()
    await ctx.session.refresh(pipe, ["stages"])
    etag(response, pipe.version)
    return await pipeline_out(ctx, pipe)


async def _apply_stages(ctx: Ctx, pipe: Pipeline, body: PipelineIn) -> None:
    try:
        validate_pipeline([StageCategory(s.category) for s in body.stages])
    except PipelineError as exc:
        raise ProblemError(422, "validation-error", str(exc)) from exc
    data = await settings_dict(ctx)
    existing = (
        {
            s.id: s
            for s in (
                await ctx.session.scalars(select(Stage).where(Stage.pipeline_id == pipe.id))
            ).all()
        }
        if pipe.id
        else {}
    )
    keep: set[str] = set()
    for position, item in enumerate(body.stages):
        if item.id and item.id in existing:
            stage = existing[item.id]
            keep.add(stage.id)
        else:
            stage = Stage(id=new_id("stg"), tenant_id=ctx.tenant, pipeline_id=pipe.id)
            ctx.session.add(stage)
        stage.name, stage.name_en, stage.position, stage.category = (
            item.name,
            item.name_en,
            position,
            item.category,
        )
        stage.core_status = CORE_STATUS[StageCategory(item.category)]
        stage.sla_hours = item.sla_hours
        stage.anonymous = (
            item.anonymous
            if item.anonymous is not None
            else (item.category == "screen" and bool(data.get("anonymous_review", True)))
        )
        if item.kit is not None:
            stage.kit = item.kit
    for stage_id, stage in existing.items():
        if stage_id in keep:
            continue
        count = await ctx.session.scalar(
            select(func.count()).select_from(Application).where(Application.stage_id == stage_id)
        )
        if count:
            target = next(
                (s.move_applications_to for s in body.stages if s.move_applications_to), None
            )
            if not target:
                raise conflict(
                    f"stage '{stage.name}' has {count} applications; choose where to move them"
                )
            await ctx.session.execute(
                update(Application).where(Application.stage_id == stage_id).values(stage_id=target)
            )
        await ctx.session.delete(stage)


class ReasonIn(BaseModel):
    code: str
    label_fa: str
    label_en: str
    candidate_facing: bool = False
    active: bool = True


@router.get("/rejection-reasons")
async def reasons(ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    await ensure_org(ctx)
    rows = (
        await ctx.session.scalars(select(RejectionReason).order_by(RejectionReason.position))
    ).all()
    return {
        "items": [
            {
                "code": r.code,
                "label_fa": r.label_fa,
                "label_en": r.label_en,
                "candidate_facing": r.candidate_facing,
                "active": r.active,
            }
            for r in rows
        ]
    }


@router.put("/rejection-reasons")
async def put_reasons(body: list[ReasonIn], ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    existing = {r.code: r for r in (await ctx.session.scalars(select(RejectionReason))).all()}
    for position, item in enumerate(body):
        row = existing.get(item.code)
        if row is None:
            row = RejectionReason(id=new_id("rej"), tenant_id=ctx.tenant, code=item.code)
            ctx.session.add(row)
        row.label_fa, row.label_en, row.candidate_facing, row.active, row.position = (
            item.label_fa,
            item.label_en,
            item.candidate_facing,
            item.active,
            position,
        )
    for code, row in existing.items():
        if code not in {i.code for i in body}:
            row.active = False
    return await reasons(ctx)


@router.get("/settings")
async def get_settings(response: Response, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    row = await org_settings(ctx)
    etag(response, row.version)
    return {**DEFAULT_SETTINGS, **row.data}


@router.get("/settings/approvers")
async def approver_check(ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    await approving.refresh_members(ctx)
    return await approving.steps_check(ctx)


class ReassignIn(BaseModel):
    from_user_id: str
    to_user_id: str
    reason: str | None = Field(default=None, max_length=500)


@router.post("/approvals/{approval_id}/reassign")
async def reassign_approval(
    approval_id: str, body: ReassignIn, ctx: Annotated[Ctx, Depends(admin)]
) -> dict[str, Any]:
    approval = await approving.reassign(
        ctx,
        approval_id,
        from_user_id=body.from_user_id,
        to_user_id=body.to_user_id,
        reason=body.reason,
    )
    return {"id": approval.id, **await approving.state(ctx, approval)}


async def check_hiring_settings(ctx: Ctx, body: dict[str, Any]) -> None:
    if "offer_approval_steps" in body:
        await check_steps(ctx, body)
    for key in ("offer_approver_ids", "job_approver_ids"):
        if key in body:
            if not isinstance(body[key], list):
                raise ProblemError(422, "validation-error", f"{key} is a list of people")
            body[key] = list(dict.fromkeys(str(i) for i in body[key]))
            before = {str(i) for i in (await settings_dict(ctx)).get(key) or []}
            await approving.check_people(ctx, [i for i in body[key] if i not in before])
    if "interviewer_weekly_limit" in body:
        limit = body["interviewer_weekly_limit"]
        if not isinstance(limit, int) or isinstance(limit, bool) or not 0 <= limit <= 60:
            raise ProblemError(422, "validation-error", "the weekly limit is between 0 and 60")
    if "candidate_silent_days" in body:
        days = body["candidate_silent_days"]
        if not isinstance(days, int) or isinstance(days, bool) or not 0 <= days <= 60:
            raise ProblemError(422, "validation-error", "give 0 to 60 days; 0 turns it off")
    if body.get("video_meeting_base"):
        address = urlsplit(str(body["video_meeting_base"]).strip())
        if address.scheme != "https" or not address.hostname or address.query or address.username:
            raise ProblemError(
                422,
                "validation-error",
                "the video address must start with https:// and hold no query",
            )
        body["video_meeting_base"] = address.geturl().rstrip("/")
    for key in ("auto_video_links", "earlier_applicants", "pay_statistics"):
        if key in body and not isinstance(body[key], bool):
            raise ProblemError(422, "validation-error", f"{key} is on or off")


async def check_steps(ctx: Ctx, body: dict[str, Any]) -> None:
    raw = body["offer_approval_steps"]
    if not isinstance(raw, list) or len(raw) > MAX_STEPS:
        raise ProblemError(422, "validation-error", f"give at most {MAX_STEPS} approval steps")
    try:
        steps = parse_steps(raw)
    except ValidationError as exc:
        raise ProblemError(422, "validation-error", str(exc.errors()[0]["msg"])) from exc
    old = parse_steps((await settings_dict(ctx)).get("offer_approval_steps"))
    known = {i for step in old for i in step.approver_ids}
    await approving.check_people(
        ctx, [i for step in steps for i in step.approver_ids if i not in known]
    )
    if len(steps) > len(old):
        limit = (await checked_plan(ctx, "approval_steps")).limits["approval_steps"]
        if limit is not None and len(steps) > limit:
            raise ProblemError(
                402,
                "plan-limit-reached",
                "your plan allows fewer approval steps",
                limit=limit,
                current=len(steps),
                resource="approval_steps",
            )
    body["offer_approval_steps"] = [step.model_dump() for step in steps]


@router.patch("/settings")
async def patch_settings(
    body: dict[str, Any],
    response: Response,
    ctx: Annotated[Ctx, Depends(admin)],
    if_match: IfMatch = None,
) -> dict[str, Any]:
    row = await org_settings(ctx)
    if if_match is not None and if_match.strip('"') != str(row.version):
        raise ProblemError(412, "version-conflict", current_version=row.version)
    unknown = set(body) - set(DEFAULT_SETTINGS)
    if unknown:
        raise ProblemError(422, "validation-error", f"unknown settings: {sorted(unknown)}")
    await check_hiring_settings(ctx, body)
    if "job_feeds" in body:
        try:
            body["job_feeds"] = validate_feed_settings(
                row.data.get("job_feeds") or {}, body["job_feeds"]
            )
        except ValueError as exc:
            raise ProblemError(422, "validation-error", str(exc)) from exc
    if body.get("self_id_form") is False and row.data.get("self_id_form", True):
        ctx.audit("privacy.self_id_disabled", ctx.tenant)
    row.data = {**row.data, **body}
    row.bump()
    ctx.cache.pop("org_settings", None)
    etag(response, row.version)
    ctx.audit("settings.changed", ctx.tenant, {"keys": sorted(body)})
    return {**DEFAULT_SETTINGS, **row.data}


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    scope: str = Field(pattern="^(job_pipeline|applications|candidates|jobs)$")
    filters: dict[str, Any] = Field(default_factory=dict)
    sort: str | None = None
    columns: list[str] = Field(default_factory=list)
    shared: bool = False
    job_id: str | None = None


def _public_filters(scope: str, filters: dict[str, Any]) -> dict[str, Any]:
    if scope == "job_pipeline":
        bands = filters.get("bands")
        return {
            "bands": [b for b in bands if b in ("A", "B", "C", "insufficient")]
            if isinstance(bands, list)
            else [],
            "view": "list" if filters.get("view") == "list" else "board",
            "review_only": filters.get("review_only") is True,
        }
    if scope == "jobs":
        status = filters.get("status")
        if status in ("draft", "pending_approval", "closed", "all", "active"):
            return {"status": status}
        return {"status": "active"}
    return {}


def _view_values(ctx: Ctx, body: ViewIn) -> dict[str, Any]:
    values = body.model_dump()
    if body.scope == "jobs":
        filters = _public_filters(body.scope, body.filters)
        query = body.filters.get("q")
        if isinstance(query, str) and query.strip():
            filters["q"] = query.strip()[:200]
        encrypted = seal(ctx.tenant, {"name": body.name.strip(), "filters": filters})
        values.update(
            name="Private jobs view",
            filters={"sealed": base64.b64encode(encrypted).decode("ascii")},
            shared=False,
            job_id=None,
            columns=[],
            sort=None,
        )
    elif body.shared:
        values.update(filters=_public_filters(body.scope, body.filters), columns=[], sort=None)
    return values


def view_out(v: SavedView) -> dict[str, Any]:
    name, filters = v.name, v.filters
    if v.scope == "jobs":
        saved = unseal(v.tenant_id, base64.b64decode(v.filters["sealed"]))
        name, filters = saved["name"], saved["filters"]
    elif v.shared:
        filters = _public_filters(v.scope, filters)
    return {
        "id": v.id,
        "name": name,
        "scope": v.scope,
        "filters": filters,
        "sort": None if v.shared else v.sort,
        "columns": [] if v.shared else v.columns,
        "shared": v.shared,
        "owner_id": v.owner_id,
        "job_id": v.job_id,
    }


@router.get("/saved-views")
async def saved_views(
    ctx: Annotated[Ctx, Depends(member)], scope: str | None = None
) -> dict[str, Any]:
    stmt = select(SavedView).where(
        SavedView.tenant_id == ctx.tenant,
        (SavedView.owner_id == ctx.principal.sub)
        | (SavedView.shared.is_(True) & (SavedView.scope != "jobs")),
    )
    if scope:
        stmt = stmt.where(SavedView.scope == scope)
    return {
        "items": [
            view_out(v) for v in (await ctx.session.scalars(stmt.order_by(SavedView.name))).all()
        ]
    }


@router.post("/saved-views", status_code=201)
async def create_view(body: ViewIn, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    row = SavedView(
        id=new_id("view"),
        tenant_id=ctx.tenant,
        owner_id=ctx.principal.sub,
        **_view_values(ctx, body),
    )
    ctx.session.add(row)
    return view_out(row)


@router.patch("/saved-views/{view_id}")
async def patch_view(
    view_id: str, body: ViewIn, ctx: Annotated[Ctx, Depends(member)]
) -> dict[str, Any]:
    row = await ctx.session.get(SavedView, view_id)
    if row is None or row.owner_id != ctx.principal.sub:
        raise not_found("view")
    for key, value in _view_values(ctx, body).items():
        setattr(row, key, value)
    return view_out(row)


@router.delete("/saved-views/{view_id}", status_code=204)
async def delete_view(view_id: str, ctx: Annotated[Ctx, Depends(member)]) -> Response:
    row = await ctx.session.get(SavedView, view_id)
    if row is None or row.owner_id != ctx.principal.sub:
        raise not_found("view")
    await ctx.session.delete(row)
    return Response(status_code=204)


class HolidayIn(BaseModel):
    date: date
    title: str = Field(min_length=1, max_length=200)
    title_en: str | None = Field(default=None, max_length=200)


@router.get("/holidays")
async def holidays(ctx: Annotated[Ctx, Depends(member)], year: int | None = None) -> dict[str, Any]:
    jy = year or gregorian_to_jalali(ctx.now.date()).year
    if 1300 <= jy <= 1500:
        await sync_holidays(ctx.session, ctx.platform, jy)
    rows = (
        await ctx.session.scalars(
            select(Holiday)
            .where(
                Holiday.jalali_year == jy,
                (Holiday.tenant_id == ctx.tenant) | Holiday.tenant_id.is_(None),
            )
            .order_by(Holiday.day)
        )
    ).all()
    return {
        "jalali_year": jy,
        "items": [
            {
                "date": h.day,
                "jalali": str(gregorian_to_jalali(h.day)),
                "title": h.title,
                "title_en": h.title_en,
                "source": h.source,
            }
            for h in rows
        ],
    }


@router.put("/holidays")
async def put_holidays(
    body: list[HolidayIn], ctx: Annotated[Ctx, Depends(admin)]
) -> dict[str, Any]:

    await ctx.session.execute(delete(Holiday).where(Holiday.tenant_id == ctx.tenant))
    for item in body:
        ctx.session.add(
            Holiday(
                id=new_id("hol"),
                tenant_id=ctx.tenant,
                day=item.date,
                title=item.title,
                title_en=item.title_en,
                source="org",
                jalali_year=gregorian_to_jalali(item.date).year,
            )
        )
    ctx.cache.pop("calendar", None)
    return await holidays(ctx)


@router.get("/approvals")
async def approvals(ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    return await inbox.approvals_inbox(ctx)


@router.get("/action-drafts/{draft_id}")
async def get_draft(draft_id: str, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    return await inbox.draft_view(ctx, await inbox.get_draft(ctx, draft_id))


@router.post("/action-drafts/{draft_id}/execute")
async def execute_draft(
    draft_id: str,
    ctx: Annotated[Ctx, Depends(member)],
    body: Annotated[dict[str, Any] | None, Body()] = None,
) -> dict[str, Any]:
    draft = await inbox.get_draft(ctx, draft_id, lock=True)
    if draft.job_id:
        job = await ctx.session.get(Job, draft.job_id)
        if not (job is not None):
            raise RuntimeError("invariant violated")
        await authz.ensure_job(
            ctx,
            job,
            Action.APPLICATION_REJECT
            if draft.kind in ("reject", "propose_reject")
            else Action.OFFER_MANAGE,
        )
    return await inbox.execute_draft(ctx, draft, body or {})


@router.post("/action-drafts/{draft_id}/discard")
async def discard_draft(draft_id: str, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    draft = await inbox.discard_draft(ctx, await inbox.get_draft(ctx, draft_id, lock=True))
    return {"id": draft.id, "status": draft.status}


class MailboxIn(BaseModel):
    connection_id: str
    label: str = "Kadr"


@router.get("/mailbox")
async def mailbox(ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    data = await settings_dict(ctx)
    return {"mailbox": data.get("mailbox")}


@router.put("/mailbox")
async def put_mailbox(body: MailboxIn, ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    row = await org_settings(ctx)
    row.data = {**row.data, "mailbox": body.model_dump()}
    row.bump()
    return {"mailbox": body.model_dump()}
