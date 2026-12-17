from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_api.api.common import etag
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError
from kadr_api.models import JobPosting
from kadr_api.schemas.jobs import ChannelChoice
from kadr_api.security import JobsRead, PublicationsWrite
from kadr_api.services import authz, feeds, publishing
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1", tags=["publications"])


async def reader(principal: JobsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: PublicationsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


class PublishIn(BaseModel):
    channels: list[ChannelChoice] = Field(min_length=1)
    scheduled_at: datetime | None = None


class PostingPatch(BaseModel):
    variant_text: str | None = Field(default=None, max_length=5000)
    scheduled_at: datetime | None = None
    expires_at: datetime | None = None
    cost_amount: int | None = Field(default=None, ge=0)


class MarkPostedIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)


def posting_view(ctx: Ctx, p: JobPosting) -> dict[str, Any]:
    return {
        "id": p.id,
        "job_id": p.job_id,
        "channel": p.channel,
        "label": p.channel_label,
        "mode": p.mode,
        "status": p.status,
        "connection_id": p.connection_id,
        "scheduled_at": p.scheduled_at,
        "variant_text": p.variant_text,
        "url": p.url,
        "external_ref": p.external_ref,
        "tracking_code": p.tracking_code,
        "tracking_url": publishing.tracking_url(ctx, p.tracking_code),
        "stats": {
            "views": p.views,
            "clicks": p.clicks,
            "applies": p.applies,
            "unknown": p.mode == "guided_manual" and p.status == "awaiting_manual",
        },
        "cost": {"amount": p.cost_amount, "currency": "IRR"} if p.cost_amount is not None else None,
        "expires_at": p.expires_at,
        "failure_count": p.failure_count,
        "last_error": p.last_error,
        "manual_kit": p.manual_kit if p.mode == "guided_manual" else None,
        "links": publishing.board_links(p),
        "synced_at": (p.manual_kit or {}).get("synced_at") if p.mode == "companion" else None,
        "posted_at": p.posted_at,
        "removed_at": p.removed_at,
        "created_at": p.created_at,
        "version": p.version,
    }


@router.get("/channels")
async def channels(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    return {"items": await publishing.catalog(ctx)}


@router.get("/jobs/{job_id}/companion")
async def job_companion(job_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(JobPosting.job_id == job.id, JobPosting.mode == "companion")
        )
    ).all()
    refs = {p.id for p in rows}
    try:
        status = await ctx.platform.companion_status(ctx.tenant)
        tasks = [t for t in await ctx.platform.companion_tasks(ctx.tenant) if t.get("ref") in refs]
    except PlatformError:
        return {"available": False, "status": None, "tasks": []}
    return {
        "available": True,
        "status": status,
        "tasks": [
            {
                "id": t["id"],
                "publication_id": t["ref"],
                "kind": t["kind"],
                "provider": t["provider"],
                "status": t["status"],
                "progress": t.get("progress"),
                "attention": t.get("attention"),
                "error": t.get("error"),
                "created_at": t.get("created_at"),
            }
            for t in tasks
        ],
    }


@router.post("/publications/{publication_id}/sync", status_code=202)
async def sync_applicants(
    publication_id: str, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if posting.mode != "companion" or posting.status != "published":
        raise ProblemError(409, "conflict", "only a job posted by the browser companion is read")
    if not publishing.board_links(posting).get("applicants_url"):
        raise ProblemError(
            409, "conflict", "the page that lists this job's applicants is not known yet"
        )
    ctx.command(
        "publication_commands",
        job.id,
        {"command": "sync_applicants", "job_id": job.id, "publication_id": posting.id},
    )
    return {"id": posting.id, "queued": True}


@router.get("/feeds")
async def job_feeds(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    return await feeds.overview(ctx)


@router.post("/jobs/{job_id}/publications", status_code=201)
async def publish(
    job_id: str, body: PublishIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    created = await publishing.publish(ctx, job, body.channels, scheduled_at=body.scheduled_at)
    return {
        "job_id": job.id,
        "job_status": job.status,
        "publications": [posting_view(ctx, p) for p in created],
    }


@router.get("/jobs/{job_id}/publications")
async def list_publications(job_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id)
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(JobPosting.job_id == job.id).order_by(JobPosting.created_at)
        )
    ).all()
    return {"items": [posting_view(ctx, p) for p in rows]}


@router.get("/publications/{publication_id}")
async def get_publication(
    publication_id: str, response: Response, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    await authz.ensure_job(ctx, job, Action.JOB_VIEW)
    etag(response, posting.version)
    return posting_view(ctx, posting)


@router.patch("/publications/{publication_id}")
async def patch_publication(
    publication_id: str,
    body: PostingPatch,
    response: Response,
    ctx: Annotated[Ctx, Depends(writer)],
) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    posting = await publishing.update_posting(
        ctx, posting, job, body.model_dump(exclude_unset=True)
    )
    etag(response, posting.version)
    return posting_view(ctx, posting)


@router.post("/publications/{publication_id}/mark-posted")
async def mark_posted(
    publication_id: str, body: MarkPostedIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    return posting_view(ctx, await publishing.mark_posted(ctx, posting, job, body.url))


@router.post("/publications/{publication_id}/retry")
async def retry(publication_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    return posting_view(ctx, await publishing.retry(ctx, posting, job))


@router.delete("/publications/{publication_id}")
async def remove(publication_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    posting, job = await publishing.get_posting(ctx, publication_id)
    return posting_view(ctx, await publishing.remove(ctx, posting, job))
