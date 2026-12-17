from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import not_found
from kadr_api.models import Stage
from kadr_api.security import InterviewsRead, InterviewsWrite
from kadr_api.services import authz, interviews

router = APIRouter(prefix="/v1", tags=["interviews"])


async def reader(principal: InterviewsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: InterviewsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


class SlotIn(BaseModel):
    start: datetime
    end: datetime


class InterviewIn(BaseModel):
    application_id: str
    kind: str = "technical"
    interviewer_ids: list[str] = Field(min_length=1, max_length=8)
    duration_min: int = Field(default=60, ge=15, le=180)
    window_from: datetime | None = None
    window_to: datetime | None = None
    slots_count: int = Field(default=3, ge=1, le=5)
    location_id: str | None = None
    meeting_url: str | None = None
    manual_slots: list[SlotIn] | None = None
    over_limit: bool = False


class CancelIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class InterviewPatch(BaseModel):
    meeting_url: str | None = None
    location_id: str | None = None
    interviewer_ids: list[str] | None = None


class ScorecardIn(BaseModel):
    attributes: list[dict[str, Any]] = Field(min_length=1)
    recommendation: str
    notes: str | None = Field(default=None, max_length=5000)


class KitIn(BaseModel):
    stage_id: str
    duration_min: int = Field(default=60, ge=15, le=180)
    questions: list[str] = Field(default_factory=list)
    attributes: list[dict[str, str]] = Field(default_factory=list)


@router.get("/interviews")
async def list_interviews(
    ctx: Annotated[Ctx, Depends(reader)],
    mine: bool = False,
    job_id: str | None = None,
    status: str | None = None,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    rows = await interviews.list_interviews(
        ctx, mine=mine, job_id=job_id, status=status, start=start, end=end
    )
    return {"items": [await interviews.interview_view(ctx, i, with_kit=False) for i in rows]}


@router.post("/interviews", status_code=201)
async def create_interview(
    body: InterviewIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, body.application_id)
    interview, link = await interviews.create_interview(
        ctx,
        app,
        job,
        kind=body.kind,
        interviewer_ids=body.interviewer_ids,
        duration_min=body.duration_min,
        window_from=body.window_from,
        window_to=body.window_to,
        slots_count=body.slots_count,
        location_id=body.location_id,
        meeting_url=body.meeting_url,
        manual_slots=[s.model_dump() for s in body.manual_slots] if body.manual_slots else None,
        over_limit=body.over_limit,
    )
    await ctx.session.flush()
    view = await interviews.interview_view(ctx, interview)
    return {**view, "slots": link.slots, "link_expires_at": link.expires_at}


@router.get("/interviews/{interview_id}")
async def get_interview(interview_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    interview, _, _ = await interviews.get_interview(ctx, interview_id)
    return await interviews.interview_view(ctx, interview)


@router.patch("/interviews/{interview_id}")
async def patch_interview(
    interview_id: str, body: InterviewPatch, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    interview, app, job = await interviews.get_interview(ctx, interview_id)
    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(interview, "interviewers" if key == "interviewer_ids" else key, value)
    interview.bump()
    return await interviews.interview_view(ctx, interview)


@router.post("/interviews/{interview_id}/cancel")
async def cancel(
    interview_id: str, ctx: Annotated[Ctx, Depends(writer)], body: CancelIn | None = None
) -> dict[str, Any]:
    interview, app, job = await interviews.get_interview(ctx, interview_id)
    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    reason = body.reason if body else None
    await interviews.cancel(ctx, interview, by_candidate=False, reason=reason or None)
    return await interviews.interview_view(ctx, interview)


@router.post("/interviews/{interview_id}/remind")
async def remind(interview_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    interview, app, job = await interviews.get_interview(ctx, interview_id)
    await authz.ensure_job(ctx, job, Action.MESSAGE_SEND, app)
    link = await interviews.remind(ctx, interview, app)
    return {"interview_id": interview.id, "reminded_at": link.reminded_at}


@router.post("/interviews/{interview_id}/no-show")
async def no_show(interview_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    interview, _, _ = await interviews.get_interview(ctx, interview_id)
    await interviews.no_show(ctx, interview)
    return await interviews.interview_view(ctx, interview)


@router.get("/availability")
async def availability(
    ctx: Annotated[Ctx, Depends(reader)],
    interviewer_ids: str = "",
    duration_min: int = 60,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
    count: int = 5,
) -> dict[str, Any]:
    ids = [i for i in interviewer_ids.split(",") if i]
    return {
        "items": await interviews.availability(
            ctx,
            interviewer_ids=ids,
            duration_min=duration_min,
            start=start,
            end=end,
            count=min(max(count, 1), 5),
        )
    }


@router.post("/interviews/{interview_id}/scorecards", status_code=201)
async def submit_scorecard(
    interview_id: str, body: ScorecardIn, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    interview, _, _ = await interviews.get_interview(ctx, interview_id)
    card = await interviews.submit_scorecard(
        ctx,
        interview,
        attributes=body.attributes,
        recommendation=body.recommendation,
        notes=body.notes,
    )
    return {"id": card.id, "submitted_at": card.submitted_at}


@router.get("/interviews/{interview_id}/scorecards")
async def scorecards(interview_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    interview, _, _ = await interviews.get_interview(ctx, interview_id)
    return await interviews.scorecards(ctx, interview)


@router.patch("/scorecards/{scorecard_id}")
async def edit_scorecard(
    scorecard_id: str, body: ScorecardIn, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    card = await interviews.edit_scorecard(
        ctx,
        scorecard_id,
        attributes=body.attributes,
        recommendation=body.recommendation,
        notes=body.notes,
    )
    return {"id": card.id, "edited": True}


@router.get("/applications/{application_id}/debrief")
async def debrief(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return await interviews.debrief(ctx, app, job)


@router.get("/interview-kits")
async def kits(ctx: Annotated[Ctx, Depends(reader)], job_id: str | None = None) -> dict[str, Any]:
    stmt = select(Stage).where(Stage.kit.is_not(None))
    if job_id:
        job, _ = await authz.load_job(ctx, job_id)
        stmt = stmt.where(Stage.pipeline_id == job.pipeline_id)
    rows = (await ctx.session.scalars(stmt)).all()
    return {
        "items": [
            {
                "id": s.id,
                "stage_id": s.id,
                "stage": s.name,
                "pipeline_id": s.pipeline_id,
                **(s.kit or {}),
            }
            for s in rows
        ]
    }


@router.post("/interview-kits", status_code=201)
async def put_kit(body: KitIn, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    stage = await ctx.session.get(Stage, body.stage_id)
    if stage is None:
        raise not_found("stage")
    await authz.ensure_stage_manage(ctx, stage)
    stage.kit = {
        "duration_min": body.duration_min,
        "questions": body.questions,
        "attributes": body.attributes,
        "version": int((stage.kit or {}).get("version", 0)) + 1,
    }
    return {"id": stage.id, **stage.kit}


@router.patch("/interview-kits/{kit_id}")
async def patch_kit(
    kit_id: str, body: KitIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    return await put_kit(
        KitIn(
            stage_id=kit_id,
            duration_min=body.duration_min,
            questions=body.questions,
            attributes=body.attributes,
        ),
        ctx,
    )
