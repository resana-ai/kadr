from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import delete, func, select

from kadr_api.context import PublicSession
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CareersSite,
    Holiday,
    JobPosting,
    Outbox,
    ScreeningResult,
)
from kadr_api.security import Authed, Principal
from kadr_api.services.candidates import reindex as reindex_candidate
from kadr_common.events import internal_command
from kadr_common.ids import new_id

router = APIRouter(prefix="/v1/ops", tags=["ops"])

REPLAYABLE_MODES = frozenset({"resana", "api", "own_channel"})


async def ops(principal: Authed) -> Principal:
    if "kadr.ops" not in principal.scopes:
        raise ProblemError(403, "forbidden", "ops role required")
    return principal


@router.get("/tenants/{tenant_id}/health")
async def tenant_health(
    tenant_id: str, session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:
    failed = await session.scalar(
        select(func.count())
        .select_from(JobPosting)
        .where(JobPosting.tenant_id == tenant_id, JobPosting.status == "failed")
    )
    backlog = await session.scalar(
        select(func.count())
        .select_from(Outbox)
        .where(Outbox.tenant_id == tenant_id, Outbox.published_at.is_(None))
    )
    pending = await session.scalar(
        select(func.count())
        .select_from(Application)
        .where(
            Application.tenant_id == tenant_id,
            Application.screening_status.in_(["pending_ai", "pending_quota"]),
        )
    )
    return {
        "tenant_id": tenant_id,
        "failed_publications": failed,
        "outbox_backlog": backlog,
        "screening_waiting": pending,
    }


@router.post("/tenants/{tenant_id}/reindex")
async def reindex(
    tenant_id: str, session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:

    rows = (await session.scalars(select(Candidate).where(Candidate.tenant_id == tenant_id))).all()
    for cand in rows:
        reindex_candidate(cand)
    return {"tenant_id": tenant_id, "reindexed": len(rows)}


@router.post("/publications/{publication_id}/replay")
async def replay(
    publication_id: str, session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:
    posting = await session.get(JobPosting, publication_id)
    if posting is None:
        raise not_found("publication")
    if posting.mode not in REPLAYABLE_MODES:
        raise ProblemError(
            409, "conflict", f"{posting.mode} postings are not sent by the publisher"
        )

    topic, key, event = internal_command(
        "publication_commands",
        source="//kadr.resana.ai/ops",
        tenant_id=posting.tenant_id,
        key=posting.job_id,
        data={
            "command": "publish",
            "job_id": posting.job_id,
            "publication_id": posting.id,
            "channel": posting.channel,
            "mode": posting.mode,
            "scheduled_at": None,
        },
    )
    session.add(
        Outbox(
            id=event.id, tenant_id=posting.tenant_id, topic=topic, key=key, payload=event.to_bytes()
        )
    )
    posting.status = "queued"
    return {"publication_id": posting.id, "status": "queued"}


async def _set_suspended(session: Any, slug: str, value: bool) -> dict[str, Any]:
    site = await session.scalar(select(CareersSite).where(CareersSite.slug == slug))
    if site is None:
        raise not_found("careers site")
    site.suspended = value
    return {"slug": slug, "suspended": value}


@router.post("/careers-sites/{slug}/suspend")
async def suspend(
    slug: str, session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:
    return await _set_suspended(session, slug, True)


@router.post("/careers-sites/{slug}/restore")
async def restore(
    slug: str, session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:
    return await _set_suspended(session, slug, False)


@router.get("/screening/metrics")
async def screening_metrics(
    session: PublicSession, _: Annotated[Principal, Depends(ops)]
) -> dict[str, Any]:
    total = await session.scalar(
        select(func.count())
        .select_from(ScreeningResult)
        .where(ScreeningResult.review_status != "pending")
    )
    overridden = await session.scalar(
        select(func.count())
        .select_from(ScreeningResult)
        .where(ScreeningResult.review_status == "overridden")
    )
    bands = dict(
        (
            await session.execute(
                select(ScreeningResult.band, func.count()).group_by(ScreeningResult.band)
            )
        ).all()
    )
    return {
        "reviewed": total,
        "override_rate": round((overridden or 0) / total, 4) if total else None,
        "band_distribution": {k: int(v) for k, v in bands.items()},
    }


class HolidayIn(BaseModel):
    date: date
    title: str


@router.put("/holidays/{jalali_year}")
async def publish_holidays(
    jalali_year: int,
    body: list[HolidayIn],
    session: PublicSession,
    _: Annotated[Principal, Depends(ops)],
) -> dict[str, Any]:
    await session.execute(
        delete(Holiday).where(Holiday.tenant_id.is_(None), Holiday.jalali_year == jalali_year)
    )
    for item in body:
        session.add(
            Holiday(
                id=new_id("hol"),
                tenant_id=None,
                day=item.date,
                title=item.title,
                source="official",
                jalali_year=jalali_year,
            )
        )
    return {"jalali_year": jalali_year, "count": len(body)}
