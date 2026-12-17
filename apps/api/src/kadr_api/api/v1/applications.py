import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select

from kadr_api.api.common import (
    IfMatch,
    Limit,
    etag,
    maybe_problem,
    offset_page,
    parse_offset,
    total_of,
)
from kadr_api.context import Ctx, get_ctx, tenant_ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Activity,
    Application,
    BulkOperation,
    Candidate,
    CandidateFile,
    Job,
    Stage,
)
from kadr_api.schemas.applications import (
    ApplicationCreate,
    ApplicationCreated,
    ApplicationOut,
    ApplicationPatch,
    BulkIn,
    BulkMovePreviewIn,
    HireIn,
    MoveIn,
    MoveOut,
    PipelineOut,
    RejectIn,
    ReopenIn,
    RevealIn,
    TransferIn,
)
from kadr_api.security import AppsRead, AppsWrite, Authed
from kadr_api.services import applications as app_service
from kadr_api.services import authz, candidates, compare, privacy, shared_activity, views
from kadr_api.services.careers import mark_received
from kadr_api.services.collab import add_note
from kadr_api.services.jobs import check_etag
from kadr_api.services.messaging import message_candidate
from kadr_api.services.org import members_by_id
from kadr_common.ids import new_id
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1", tags=["applications"])


async def reader(principal: AppsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: AppsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


@router.get("/jobs/{job_id}/pipeline", response_model=PipelineOut)
async def job_pipeline(job_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> PipelineOut:
    job, _ = await authz.load_job(ctx, job_id)
    stages = await app_service.stages_of(ctx, job)
    counts = await app_service.stage_counts(ctx, job.id)
    return PipelineOut(
        id=job.pipeline_id or "",
        name=job.title,
        is_template=False,
        job_id=job.id,
        version=job.version,
        stages=[views.stage_out(s, counts.get(s.id, 0)) for s in stages],
    )


@router.get("/jobs/{job_id}/compare")
async def compare_applications(
    job_id: str,
    ctx: Annotated[Ctx, Depends(reader)],
    ids: Annotated[str, Query(max_length=400)] = "",
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    return await compare.compare(ctx, job, ids.split(","))


@router.get("/jobs/{job_id}/applications")
async def job_applications(
    job_id: str,
    ctx: Annotated[Ctx, Depends(reader)],
    stage_id: str | None = None,
    stage_category: str | None = None,
    band: str | None = None,
    status: str | None = None,
    q: str | None = None,
    limit: Limit = 100,
    cursor: str | None = None,
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    stmt = (
        select(Application, Stage)
        .join(Stage, Stage.id == Application.stage_id)
        .where(Application.job_id == job.id, authz.application_scope(ctx))
    )
    if stage_id:
        stmt = stmt.where(Application.stage_id == stage_id)
    if stage_category:
        stmt = stmt.where(Stage.category == stage_category)
    if band:
        stmt = stmt.where(Application.band == band)
    if status:
        stmt = stmt.where(Application.status.in_(status.split(",")))
    if q:
        stmt = stmt.join(Candidate, Candidate.id == Application.candidate_id).where(
            await authz.searchable_identity(ctx), candidates.search_condition(q)
        )
    offset = parse_offset(cursor)
    rows = [
        (a, s)
        for a, s in (
            await ctx.session.execute(
                stmt.order_by(Application.stage_entered_at.asc(), Application.id.asc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
    ]
    items = await views.cards(ctx, rows)
    return offset_page([i.model_dump(mode="json") for i in items], offset, limit)


@router.post("/jobs/{job_id}/applications", status_code=201, response_model=ApplicationCreated)
async def add_application(
    job_id: str, body: ApplicationCreate, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationCreated:
    job, _ = await authz.load_job(ctx, job_id, Action.JOB_MANAGE)
    email, phone = candidates.ensure_valid_contact(body.email, body.phone)
    if not email and not phone:
        raise ProblemError(422, "validation-error", "an email or mobile number is required")
    candidate, _ = await candidates.upsert_candidate(
        ctx,
        name=body.name,
        emails=[email] if email else [],
        phones=[phone] if phone else [],
        city=body.city,
        headline=body.headline,
        source="manual",
    )
    existing = await candidates.already_applied(ctx, candidate.id, job.id)
    if existing:
        raise ProblemError(409, "duplicate-application", existing_application_id=existing)
    app, _ = await app_service.create_application(
        ctx,
        candidate=candidate,
        job=job,
        source_type=body.source,
        source_channel=body.source_channel,
        referrer_user_id=body.referrer_user_id,
        stage_id=body.stage_id,
        intake_status="pending" if body.resume_file_id else "complete",
    )
    if body.resume_file_id:
        file_row = CandidateFile(
            id=new_id("file"),
            tenant_id=ctx.tenant,
            candidate_id=candidate.id,
            application_id=app.id,
            core_file_id=body.resume_file_id,
            name=body.resume_name or "resume",
            content_type=body.resume_type or "application/pdf",
            kind="resume",
            parse_status="pending",
        )
        ctx.session.add(file_row)
        app.resume_file_id = file_row.id
        ctx.command(
            "intake_items",
            app.id,
            {
                "command": "process_file",
                "application_id": app.id,
                "file_id": file_row.id,
                "core_file_id": body.resume_file_id,
                "source": body.source,
            },
        )
    else:
        await mark_received(ctx, app)
    if body.source == "quick_add":
        app.screening_status = "awaiting_completion"

        await message_candidate(
            ctx,
            app,
            "custom",
            channels=("sms",),
            body={
                "en": "Hi {{candidate.first_name}}, to complete your application for {{job.title}} at {{org.name}}, send your résumé through this link. An AI assistant helps review it and a person decides: {{portal.url}}",
                "fa": "{{candidate.first_name}} عزیز، برای تکمیل درخواست {{job.title}} در {{org.name}} رزومه‌تان را از این لینک بفرستید. هوش مصنوعی در بررسی کمک می‌کند و تصمیم با انسان است: {{portal.url}}",
            },
        )
    if body.note:
        await add_note(ctx, app, job, body=body.note, mentions=[], visibility="team")
    return ApplicationCreated(application_id=app.id, candidate_id=candidate.id, duplicate=False)


@router.get("/applications")
async def all_applications(
    ctx: Annotated[Ctx, Depends(reader)],
    stage_category: str | None = None,
    band: str | None = None,
    source: str | None = None,
    tag: str | None = None,
    owner_id: str | None = None,
    needs_review: bool | None = None,
    stale_days: int | None = None,
    applied_from: datetime | None = None,
    applied_to: datetime | None = None,
    status: str | None = None,
    q: str | None = None,
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    stmt = (
        select(Application, Stage)
        .join(Stage, Stage.id == Application.stage_id)
        .join(Job, Job.id == Application.job_id)
        .where(authz.application_scope(ctx))
    )
    if stage_category:
        stmt = stmt.where(Stage.category == stage_category)
    if band:
        stmt = stmt.where(Application.band == band)
    if source:
        stmt = stmt.where(Application.source_type == source)
    if tag:
        stmt = stmt.where(Application.tags.contains([tag]))
    if owner_id:
        stmt = stmt.where(Application.owner_id == owner_id)
    if needs_review is not None:
        stmt = stmt.where(Application.needs_review.is_(needs_review))
    if stale_days:
        stmt = stmt.where(
            Application.last_activity_at < ctx.now - timedelta(days=stale_days),
            Application.status == "active",
        )
    if applied_from:
        stmt = stmt.where(Application.applied_at >= applied_from)
    if applied_to:
        stmt = stmt.where(Application.applied_at <= applied_to)
    if status:
        stmt = stmt.where(Application.status.in_(status.split(",")))
    if q:
        stmt = stmt.join(Candidate, Candidate.id == Application.candidate_id).where(
            await authz.searchable_identity(ctx), candidates.search_condition(q)
        )
    offset = parse_offset(cursor)
    total = await total_of(ctx.session, stmt.with_only_columns(Application.id))
    rows = [
        (a, s)
        for a, s in (
            await ctx.session.execute(
                stmt.order_by(Application.applied_at.desc(), Application.id.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
    ]
    jobs = {
        j.id: j
        for j in (
            await ctx.session.scalars(
                select(Job).where(Job.id.in_({a.job_id for a, _ in rows} or {"-"}))
            )
        ).all()
    }
    items = await views.cards(ctx, rows, jobs)
    return offset_page([i.model_dump(mode="json") for i in items], offset, limit, total)


@router.get("/applications/{application_id}", response_model=ApplicationOut)
async def get_application(
    application_id: str, response: Response, ctx: Annotated[Ctx, Depends(reader)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    etag(response, app.version)
    ctx.audit("application.viewed", app.id)
    return await views.application_out(ctx, app, job)


@router.patch("/applications/{application_id}", response_model=ApplicationOut)
async def patch_application(
    application_id: str,
    body: ApplicationPatch,
    response: Response,
    ctx: Annotated[Ctx, Depends(writer)],
    if_match: IfMatch = None,
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id, Action.APPLICATION_MOVE)

    check_etag(if_match, app.version)
    data = body.model_dump(exclude_unset=True)
    if "tags" in data and data["tags"] is not None:
        app.tags = sorted(set(data["tags"]))
    if "owner_id" in data:
        app.owner_id = data["owner_id"]
    if data.get("source_type"):
        app.source_type = data["source_type"]
    if "source_channel" in data:
        app.source_channel = data["source_channel"]
    app.bump()
    ctx.activity(
        "application.updated", application_id=app.id, job_id=job.id, meta={"fields": sorted(data)}
    )
    etag(response, app.version)
    return await views.application_out(ctx, app, job)


@router.get("/applications/{application_id}/activity")
async def activity(
    application_id: str,
    ctx: Annotated[Ctx, Depends(reader)],
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    app, _, access = await authz.load_application(ctx, application_id)
    offset = parse_offset(cursor)
    rows = (
        await ctx.session.scalars(
            select(Activity)
            .where(Activity.application_id == app.id)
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
            "ref": a.ref,
            "meta": a.meta,
            "actor": {
                "type": a.actor_type,
                "id": a.actor_id,
                "name": members[a.actor_id].name if a.actor_id in members else None,
            },
        }
        for a in rows
    ]
    return offset_page(items, offset, limit) | {
        "shared": await shared_activity.summary(ctx, app, access)
    }


@router.get("/applications/{application_id}/shared/{activity_id}/review")
async def shared_review(
    application_id: str, activity_id: str, response: Response, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, str]:
    app, _, access = await authz.load_application(ctx, application_id, Action.JOB_MANAGE)
    response.headers["Cache-Control"] = "private, no-store"
    return {"destination": await shared_activity.review(ctx, app, access, activity_id)}


@router.get("/applications/{application_id}/resume")
async def resume(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id, Action.RESUME_VIEW)
    if await app_service.is_anonymous(ctx, app):
        raise ProblemError(403, "identity-hidden")
    file_row = (
        await ctx.session.get(CandidateFile, app.resume_file_id) if app.resume_file_id else None
    )
    if (
        file_row is None
        or file_row.parse_status == "rejected"
        or not file_row.core_file_id
        or file_row.tenant_id != ctx.tenant
        or file_row.candidate_id != app.candidate_id
        or (file_row.application_id is not None and file_row.application_id != app.id)
        or app.status == "withdrawn"
        or (app.source_type == "resana" and not app.resana_application_id)
    ):
        raise not_found("resume")
    try:
        url = await ctx.platform.file_url(
            file_row.core_file_id,
            ttl_seconds=300,
            org_id=ctx.tenant,
            application_id=app.resana_application_id,
        )
    except PlatformError as exc:
        if exc.status in (403, 404):
            raise not_found("resume") from exc
        raise ProblemError(503, "platform-unavailable") from exc
    ctx.audit("resume.downloaded", app.id, {"file": file_row.id})
    ctx.activity("resume.viewed", application_id=app.id, job_id=job.id)
    return {
        "url": url,
        "expires_in": 300,
        "name": file_row.name,
        "content_type": file_row.content_type,
    }


@router.post("/applications/{application_id}/move", response_model=MoveOut)
async def move(application_id: str, body: MoveIn, ctx: Annotated[Ctx, Depends(writer)]) -> MoveOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    return MoveOut.model_validate(
        await app_service.move(ctx, app, job, body.to_stage_id, body.note)
    )


@router.post("/applications/{application_id}/undo")
async def undo(application_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return await app_service.undo(ctx, app, job)


@router.post("/applications/{application_id}/reject", response_model=None)
async def reject(
    application_id: str, body: RejectIn, request: Request, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any] | JSONResponse:
    app, job, _ = await authz.load_application(ctx, application_id)
    result = await app_service.reject(ctx, app, job, body)
    return maybe_problem(request, result) or result


@router.post("/applications/{application_id}/reject/cancel", response_model=ApplicationOut)
async def cancel_reject(
    application_id: str, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    await app_service.cancel_rejection(ctx, app, job)
    return await views.application_out(ctx, app, job)


@router.post("/applications/{application_id}/reopen", response_model=ApplicationOut)
async def reopen(
    application_id: str, body: ReopenIn, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    await app_service.reopen(ctx, app, job, body.stage_id, body.message_body, body.template_id)
    return await views.application_out(ctx, app, job)


@router.post("/applications/{application_id}/hire", response_model=ApplicationOut)
async def hire(
    application_id: str, body: HireIn, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    await app_service.hire(ctx, app, job, body.start_date)
    return await views.application_out(ctx, app, job)


@router.post("/applications/{application_id}/transfer", response_model=ApplicationOut)
async def transfer(
    application_id: str, body: TransferIn, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    await app_service.transfer(ctx, app, job, body.to_job_id, body.rescreen)
    target = await ctx.session.get(Job, body.to_job_id)
    if not (target is not None):
        raise RuntimeError("invariant violated")
    return await views.application_out(ctx, app, target)


@router.post("/applications/{application_id}/follow", status_code=204)
async def follow(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> Response:
    app, _, _ = await authz.load_application(ctx, application_id)
    await app_service.follow(ctx, "application", app.id, on=True)
    return Response(status_code=204)


@router.delete("/applications/{application_id}/follow", status_code=204)
async def unfollow(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> Response:
    app, _, _ = await authz.load_application(ctx, application_id)
    await app_service.follow(ctx, "application", app.id, on=False)
    return Response(status_code=204)


@router.post("/applications/{application_id}/reveal-identity", response_model=ApplicationOut)
async def reveal(
    application_id: str, body: RevealIn, ctx: Annotated[Ctx, Depends(writer)]
) -> ApplicationOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    await app_service.reveal_identity(ctx, app, job, body.reason)
    return await views.application_out(ctx, app, job)


@router.post(
    "/applications/bulk/preview",
    description="Review stage eligibility without creating an operation, activity or notification.",
)
async def preview_bulk_move(
    body: BulkMovePreviewIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    return await app_service.preview_bulk_move(ctx, body)


@router.post("/applications/bulk")
async def bulk(body: BulkIn, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    return await app_service.bulk(ctx, body)


@router.get("/bulk-operations/{operation_id}")
async def bulk_operation(operation_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    op = await ctx.session.get(BulkOperation, operation_id)
    if op is None or op.requested_by != ctx.principal.sub:
        raise not_found("bulk operation")
    if op.action == "export":
        if not isinstance(op.params.get("export_id"), str):
            raise not_found("bulk operation")
        source = await privacy.get_export(ctx, op.params["export_id"])
        if source.kind != "applications_csv":
            raise not_found("bulk operation")
    ok = sum(1 for r in op.results if r.get("ok"))
    return {
        "id": op.id,
        "action": op.action,
        "status": op.status,
        "total": len(op.results),
        "succeeded": ok,
        "failed": len(op.results) - ok,
        "results": op.results,
        **app_service.bulk_export_link(op),
    }


@router.get("/stream")
async def stream(
    request: Request, principal: Authed, job_id: str | None = None
) -> StreamingResponse:
    if principal.org_id is None or principal.role is None:
        raise ProblemError(403, "not-org-member")
    tenant = principal.org_id
    broadcaster = request.app.state.broadcaster
    allowed: set[str] | None = None
    async with request.app.state.sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(request, session, tenant, request.app.state.platform, principal)
        allowed = await authz.visible_job_ids(ctx)
        if job_id:
            await authz.load_job(ctx, job_id)
    queue = broadcaster.subscribe(tenant)

    async def events() -> AsyncIterator[str]:
        try:
            yield "retry: 3000\n\n"
            while not await request.is_disconnected():
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                data = json.loads(payload)
                if job_id and data.get("job_id") != job_id:
                    continue
                if allowed is not None and data.get("job_id") not in allowed:
                    continue
                yield f"event: {data.get('kind', 'message')}\ndata: {payload}\n\n"
        finally:
            broadcaster.unsubscribe(tenant, queue)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
