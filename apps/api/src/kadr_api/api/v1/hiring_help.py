from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from kadr_api.context import Ctx, get_ctx
from kadr_api.security import AppsRead, AppsWrite, InterviewsRead, OffersRead
from kadr_api.services import advice, authz, panel, pay, rediscovery

router = APIRouter(prefix="/v1")


async def apps_reader(principal: AppsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def apps_writer(principal: AppsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def interviews_reader(principal: InterviewsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def offers_reader(principal: OffersRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


Reader = Annotated[Ctx, Depends(apps_reader)]
Writer = Annotated[Ctx, Depends(apps_writer)]


class AgainIn(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=20, max_length=4000)


class HideStep(BaseModel):
    key: str = Field(pattern=r"^[a-z_]{3,30}:[A-Za-z0-9_:]{4,90}$")


@router.get("/me/next-steps", tags=["next steps"])
async def next_steps(
    ctx: Reader, job_id: str | None = None, application_id: str | None = None
) -> dict[str, Any]:
    return await advice.next_steps(ctx, job_id=job_id, application_id=application_id)


@router.post("/me/next-steps/hide", status_code=204, tags=["next steps"])
async def hide_step(body: HideStep, ctx: Reader) -> Response:
    await advice.hide(ctx, body.key)
    return Response(status_code=204)


@router.get("/jobs/{job_id}/earlier-applicants", tags=["earlier applicants"])
async def earlier_applicants(job_id: str, ctx: Reader) -> dict[str, Any]:
    job = await rediscovery.managed_job(ctx, job_id)
    return {
        "items": await rediscovery.listing(ctx, job),
        "checked_at": job.earlier_checked_at,
        "criteria_ready": bool(await rediscovery.job_criteria(ctx, job)),
    }


@router.post("/jobs/{job_id}/earlier-applicants/find", tags=["earlier applicants"])
async def find_earlier(job_id: str, ctx: Writer) -> dict[str, Any]:
    job = await rediscovery.managed_job(ctx, job_id)
    result = await rediscovery.find(ctx, job)
    return {**result, "items": await rediscovery.listing(ctx, job), "checked_at": ctx.now}


@router.get("/jobs/{job_id}/earlier-applicants/{row_id}/draft", tags=["earlier applicants"])
async def draft_invitation(job_id: str, row_id: str, ctx: Reader) -> dict[str, Any]:
    return await rediscovery.draft(ctx, await rediscovery.managed_job(ctx, job_id), row_id)


@router.post("/jobs/{job_id}/earlier-applicants/{row_id}/invite", tags=["earlier applicants"])
async def invite_earlier(job_id: str, row_id: str, body: AgainIn, ctx: Writer) -> dict[str, Any]:
    job = await rediscovery.managed_job(ctx, job_id)
    row = await rediscovery.invite(ctx, job, row_id, body.subject, body.body)
    return {"id": row.id, "status": row.status, "decided_at": row.decided_at}


@router.post(
    "/jobs/{job_id}/earlier-applicants/{row_id}/dismiss",
    status_code=204,
    tags=["earlier applicants"],
)
async def dismiss_earlier(job_id: str, row_id: str, ctx: Writer) -> Response:
    await rediscovery.dismiss(ctx, await rediscovery.managed_job(ctx, job_id), row_id)
    return Response(status_code=204)


@router.get("/applications/{application_id}/interviewers", tags=["interviews"])
async def interviewers(
    application_id: str,
    ctx: Annotated[Ctx, Depends(interviews_reader)],
    duration_min: Annotated[int, Query(ge=15, le=180)] = 60,
    start: Annotated[datetime | None, Query(alias="from")] = None,
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    first = max(start or ctx.now, ctx.now + timedelta(hours=2))
    return await panel.suggest(
        ctx, app, job, duration_min=duration_min, start=first, end=first + timedelta(days=7)
    )


@router.get("/applications/{application_id}/pay-check", tags=["offers"])
async def pay_check(
    application_id: str,
    ctx: Annotated[Ctx, Depends(offers_reader)],
    amount: Annotated[int, Query(gt=0, le=10**13)],
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return await pay.check(ctx, app, job, amount)
