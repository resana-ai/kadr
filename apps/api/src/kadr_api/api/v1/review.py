from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import ActionDraft, Application, Candidate, Job, ReviewRequest, Tag
from kadr_api.schemas.applications import (
    NoteIn,
    NoteOut,
    NotePatch,
    ScreeningOut,
    ScreeningReviewIn,
    VoteIn,
)
from kadr_api.security import AppsRead, AppsWrite
from kadr_api.services import authz, collab, screening
from kadr_api.services.applications import display_name, is_anonymous
from kadr_api.services.inbox import draft_view, visible_drafts
from kadr_api.services.org import members_by_id
from kadr_api.services.portal import resolve_review
from kadr_common.ids import new_id

router = APIRouter(prefix="/v1", tags=["screening & collaboration"])


async def reader(principal: AppsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: AppsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


@router.get("/applications/{application_id}/screening", response_model=ScreeningOut)
async def get_screening(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> ScreeningOut:
    app, _, _ = await authz.load_application(ctx, application_id)
    result = await screening.current_result(ctx, app.id)
    anon = await is_anonymous(ctx, app)
    if result is None:
        return ScreeningOut(
            application_id=app.id,
            status=app.screening_status,
            band=None,
            match_score=None,
            anonymized=anon,
            criteria=[],
            knockouts=app.knockout_flags,
            review={"status": "none"},
            model_version=None,
            prompt_version=None,
            criteria_version=None,
            created_at=None,
        )
    candidate = await ctx.session.get(Candidate, app.candidate_id) if anon else None
    return ScreeningOut.model_validate(
        {
            "application_id": app.id,
            "status": app.screening_status,
            "band": result.override_band or result.band,
            "match_score": result.match_score,
            "anonymized": anon,
            "criteria": screening.shown_criteria(result, candidate, anon),
            "knockouts": result.knockouts,
            "review": {
                "status": result.review_status,
                "by": result.reviewed_by,
                "override_band": result.override_band,
                "override_reason": result.override_reason,
                "ai_band": result.band,
                "at": result.reviewed_at,
            },
            "model_version": result.model_version,
            "prompt_version": result.prompt_version,
            "criteria_version": result.criteria_version,
            "created_at": result.created_at,
        }
    )


@router.post("/applications/{application_id}/screening/review")
async def review_screening(
    application_id: str, body: ScreeningReviewIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    result = await screening.review(
        ctx,
        app,
        job,
        decision=body.decision,
        band=body.band,
        reason_code=body.reason_code,
        note=body.note,
    )
    return {"application_id": app.id, "review_status": result.review_status, "band": app.band}


@router.post("/applications/{application_id}/screening/rerun")
async def rerun(application_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id, Action.JOB_MANAGE)
    ctx.command(
        "screening_requests",
        app.id,
        {"command": "screen", "application_id": app.id, "job_id": job.id, "reason": "manual_rerun"},
    )
    app.screening_status = "pending"
    return {"application_id": app.id, "screening_status": "pending"}


@router.get("/review-queue")
async def review_queue(
    ctx: Annotated[Ctx, Depends(reader)],
    job_id: str | None = None,
    sort: str = "oldest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    rows_from: Annotated[int, Query(ge=1)] = 1,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Visible candidate name or application number"),
    ] = None,
) -> dict[str, Any]:
    access = (await authz.load_job(ctx, job_id))[1] if job_id else None
    result = await screening.review_queue(
        ctx, job_id=job_id, sort=sort, limit=limit, rows_from=rows_from, q=q
    )
    if access is not None:
        result["can_review"] = access.allows(Action.APPLICATION_MOVE) and (
            "kadr.applications:write" in ctx.principal.scopes
        )
    return result


@router.get("/rejection-proposals")
async def rejection_proposals(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    rows = (
        await ctx.session.scalars(
            select(ActionDraft)
            .where(
                ActionDraft.status == "pending",
                ActionDraft.kind.in_(["propose_reject", "reject"]),
                visible_drafts(ctx),
            )
            .order_by(ActionDraft.created_at, ActionDraft.id)
        )
    ).all()
    return {"items": [await draft_view(ctx, d) for d in rows]}


@router.get("/review-requests")
async def review_requests(
    ctx: Annotated[Ctx, Depends(reader)], status: str | None = None
) -> dict[str, Any]:
    stmt = (
        select(ReviewRequest, Application, Job)
        .join(Application, Application.id == ReviewRequest.application_id)
        .join(Job, Job.id == Application.job_id)
        .where(authz.application_scope(ctx))
        .order_by(ReviewRequest.due_at, ReviewRequest.id)
    )
    if status:
        stmt = stmt.where(ReviewRequest.status == status)
    rows = (await ctx.session.execute(stmt)).all()
    out = []
    for r, app, job in rows:
        anon = await is_anonymous(ctx, app)
        cand = None if anon else await ctx.session.get(Candidate, app.candidate_id)
        out.append(
            {
                "id": r.id,
                "application_id": r.application_id,
                "job_id": app.job_id,
                "display_name": display_name(app, cand, anon, ctx.locale),
                "job_title": job.title if job else "",
                "job_title_en": job.title_en if job else None,
                "status": r.status,
                "reason": None if anon else r.reason,
                "reviewer_id": r.reviewer_id,
                "previous_decider_id": r.previous_decider_id,
                "due_at": r.due_at,
                "overdue": r.status != "resolved" and r.due_at < ctx.now,
                "outcome": r.outcome,
                "created_at": r.created_at,
            }
        )
    return {"items": out}


class AssignIn(BaseModel):
    reviewer_id: str


@router.post("/review-requests/{request_id}/assign")
async def assign_review(
    request_id: str, body: AssignIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    row = await ctx.session.get(ReviewRequest, request_id)
    if row is None:
        raise not_found("review request")
    app, job, _ = await authz.load_application(ctx, row.application_id, Action.JOB_MANAGE)
    if body.reviewer_id == row.previous_decider_id:
        team = await members_by_id(ctx)
        if len(team) > 1:
            raise ProblemError(
                422, "validation-error", "assign someone other than the previous decision maker"
            )
    row.reviewer_id = body.reviewer_id
    row.status = "assigned"
    ctx.notify(
        [body.reviewer_id],
        "review_request",
        notice("review_assigned", job=job_name(job)),
        link=f"/applications/{app.id}",
    )
    return {"id": row.id, "status": row.status, "reviewer_id": row.reviewer_id}


class ResolveIn(BaseModel):
    outcome: str = Field(pattern="^(upheld|reopened)$")
    resolution: str = Field(min_length=10, max_length=3000)


@router.post("/review-requests/{request_id}/resolve")
async def resolve(
    request_id: str, body: ResolveIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    row = await ctx.session.get(ReviewRequest, request_id)
    if row is None:
        raise not_found("review request")
    await authz.load_application(ctx, row.application_id)
    row = await resolve_review(ctx, request_id, outcome=body.outcome, resolution=body.resolution)
    return {"id": row.id, "status": row.status, "outcome": row.outcome}


async def _note_out(ctx: Ctx, note: Any, outside: list[str] | None = None) -> NoteOut:
    members = await members_by_id(ctx)
    return NoteOut.model_validate(
        {
            "id": note.id,
            "application_id": note.application_id,
            "author": {
                "type": note.author_type,
                "id": note.author_id,
                "name": members[note.author_id].name
                if note.author_id in members
                else (
                    ("دستیار هوشمند" if ctx.locale == "fa" else "Assistant")
                    if note.author_type == "agent"
                    else note.author_id
                ),
            },
            "body": note.body,
            "mentions": note.mentions,
            "visibility": note.visibility,
            "edited": bool(note.history),
            "created_at": note.created_at,
            "updated_at": note.updated_at,
            "mentioned_outside_team": outside or [],
        }
    )


@router.get("/applications/{application_id}/notes")
async def list_notes(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return {
        "items": [
            (await _note_out(ctx, n)).model_dump(mode="json")
            for n in await collab.list_notes(ctx, app, job)
        ]
    }


@router.post("/applications/{application_id}/notes", status_code=201, response_model=NoteOut)
async def add_note(
    application_id: str, body: NoteIn, ctx: Annotated[Ctx, Depends(writer)]
) -> NoteOut:
    app, job, _ = await authz.load_application(ctx, application_id)
    note, outside = await collab.add_note(
        ctx, app, job, body=body.body, mentions=body.mentions, visibility=body.visibility
    )
    await ctx.session.flush()
    return await _note_out(ctx, note, outside)


@router.patch("/notes/{note_id}", response_model=NoteOut)
async def edit_note(note_id: str, body: NotePatch, ctx: Annotated[Ctx, Depends(writer)]) -> NoteOut:
    note = await collab.edit_note(ctx, note_id, body.body)
    return await _note_out(ctx, note)


@router.delete("/notes/{note_id}", status_code=204)
async def delete_note(note_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> Response:
    await collab.edit_note(ctx, note_id, None, delete=True)
    return Response(status_code=204)


@router.get("/applications/{application_id}/votes")
async def get_votes(application_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return await collab.votes(ctx, app, job)


@router.post("/applications/{application_id}/votes")
async def vote(
    application_id: str, body: VoteIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    return await collab.cast_vote(ctx, app, job, body.vote)


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str = "sky"


@router.get("/tags")
async def tags(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(Tag).order_by(Tag.name))).all()
    return {"items": [{"id": t.id, "name": t.name, "color": t.color} for t in rows]}


@router.post("/tags", status_code=201)
async def create_tag(body: TagIn, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:

    existing = await ctx.session.scalar(select(Tag).where(Tag.name == body.name))
    if existing:
        return {"id": existing.id, "name": existing.name, "color": existing.color}
    row = Tag(id=new_id("tag"), tenant_id=ctx.tenant, name=body.name, color=body.color)
    ctx.session.add(row)
    return {"id": row.id, "name": row.name, "color": row.color}
