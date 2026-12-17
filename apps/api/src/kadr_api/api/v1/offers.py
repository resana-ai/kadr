from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from kadr_api.api.common import IfMatch, etag, parse_offset, total_of
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.lifecycle import OfferStatus
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, forbidden, not_found
from kadr_api.models import Offer, OfferTemplate
from kadr_api.schemas.common import Money
from kadr_api.security import OffersRead, OffersWrite
from kadr_api.services import authz, offers
from kadr_api.services.jobs import check_etag
from kadr_common.ids import new_id

router = APIRouter(prefix="/v1", tags=["offers"])


async def reader(principal: OffersRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: OffersWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


class OfferIn(BaseModel):
    template_id: str | None = None
    salary: Money
    benefits: str | None = Field(default=None, max_length=2000)
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    employment_type: Literal["full_time", "part_time", "contract", "internship"] = "full_time"
    probation_months: int = Field(default=3, ge=0, le=6)
    location_id: str | None = None
    expires_at: datetime | None = None


class OfferPatch(BaseModel):
    template_id: str | None = None
    salary: Money | None = None
    benefits: str | None = None
    start_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    employment_type: Literal["full_time", "part_time", "contract", "internship"] | None = None
    probation_months: int | None = Field(default=None, ge=0, le=6)
    location_id: str | None = None
    expires_at: datetime | None = None


class DecisionIn(BaseModel):
    comment: str | None = None


class SendIn(BaseModel):
    channels: list[Literal["email", "sms"]] = Field(default=["email", "sms"])
    expires_at: datetime | None = None


class WithdrawIn(BaseModel):
    reason: str | None = None


class RecordIn(BaseModel):
    response: Literal["accepted", "declined"]
    evidence: str = Field(min_length=5, max_length=2000)
    reason_code: str | None = None


class OfferTemplateIn(BaseModel):
    name: str
    locale: Literal["fa", "en"] = "en"
    body_html: str = Field(min_length=20)
    requires_approval: bool = True


@router.post("/applications/{application_id}/offers", status_code=201)
async def create(
    application_id: str, body: OfferIn, response: Response, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, job, _ = await authz.load_application(ctx, application_id)
    offer = await offers.create_offer(
        ctx, app, job, body.model_dump(mode="json") | {"expires_at": body.expires_at}
    )
    await ctx.session.flush()
    etag(response, offer.version)
    return await offers.view(ctx, offer, app, job)


@router.get("/offers")
async def list_offers(
    ctx: Annotated[Ctx, Depends(reader)],
    status: str | None = None,
    q: Annotated[
        str | None, Query(max_length=120, description="Job title in either language")
    ] = None,
    job_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    cursor: Annotated[str | None, Query(pattern=r"^[0-9]{1,9}$")] = None,
    through: Annotated[
        AwareDatetime | None,
        Query(
            description="Include entries created on or before this instant. Pass the first row's created_at while paging to exclude new arrivals."
        ),
    ] = None,
) -> dict[str, Any]:
    statuses = [s.strip() for s in status.split(",")] if status and status != "all" else []
    if any(value not in OfferStatus for value in statuses):
        raise ProblemError(422, "validation-error", "invalid offer status")
    stmt = await offers.queue(ctx, statuses=statuses, job_id=job_id, q=q)
    if through is not None:
        stmt = stmt.where(Offer.created_at <= through)
    offset = parse_offset(cursor)
    total = await total_of(ctx.session, stmt.with_only_columns(Offer.id))
    found = list((await ctx.session.scalars(stmt.offset(offset).limit(limit))).all())
    return {
        "items": await offers.views(ctx, found),
        "next_cursor": str(offset + limit) if offset + len(found) < total and found else None,
        "total": total,
    }


@router.get("/offers/{offer_id}")
async def get_offer(
    offer_id: str, response: Response, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    if not await offers.is_approver(ctx, offer):
        await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    etag(response, offer.version)
    return await offers.view(ctx, offer, app, job)


@router.patch("/offers/{offer_id}")
async def patch_offer(
    offer_id: str,
    body: OfferPatch,
    response: Response,
    ctx: Annotated[Ctx, Depends(writer)],
    if_match: IfMatch = None,
) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)

    check_etag(if_match, offer.version)
    data = body.model_dump(mode="json", exclude_unset=True)
    if "expires_at" in data:
        data["expires_at"] = body.expires_at
    await offers.edit(ctx, offer, app, job, data)
    etag(response, offer.version)
    return await offers.view(ctx, offer, app, job)


@router.get("/offers/{offer_id}/preview")
async def preview(offer_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    if not await offers.is_approver(ctx, offer):
        await authz.ensure_job(ctx, job, Action.OFFER_AMOUNT_VIEW, app)
    if offer.doc_hash is None:
        await offers.render_document(ctx, offer, app, job)
    return {
        "html": offer.rendered_html,
        "document_url": await offers.download_url(ctx, offer),
        "doc_hash": offer.doc_hash,
    }


@router.post("/offers/{offer_id}/submit")
async def submit(offer_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    await offers.submit(ctx, offer, app, job)
    return await offers.view(ctx, offer, app, job)


@router.post("/offers/{offer_id}/approve")
async def approve(
    offer_id: str, body: DecisionIn, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    await offers.decide(ctx, offer, app, job, approve=True, comment=body.comment)
    return await offers.view(ctx, offer, app, job)


@router.post("/offers/{offer_id}/request-changes")
async def request_changes(
    offer_id: str, body: DecisionIn, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    await offers.decide(ctx, offer, app, job, approve=False, comment=body.comment)
    return await offers.view(ctx, offer, app, job)


@router.post("/offers/{offer_id}/send")
async def send(offer_id: str, body: SendIn, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    await offers.send(
        ctx, offer, app, job, channels=tuple(body.channels), expires_at=body.expires_at
    )
    return await offers.view(ctx, offer, app, job)


@router.post("/offers/{offer_id}/withdraw")
async def withdraw(
    offer_id: str, body: WithdrawIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    offer, app, job = await offers.load(ctx, offer_id)
    await offers.withdraw(ctx, offer, app, job, body.reason)
    return await offers.view(ctx, offer, app, job)


@router.post("/offers/{offer_id}/record-response")
async def record_response(
    offer_id: str, body: RecordIn, request: Request, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human")
    offer, app, job = await offers.load(ctx, offer_id)
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    if body.response == "accepted":
        await offers.accept(
            ctx, offer, app, job, via="recorded", otp_ref=None, ip=None, evidence=body.evidence
        )
    else:
        await offers.decline(ctx, offer, app, job, reason_code=body.reason_code, via="recorded")
    return await offers.view(ctx, offer, app, job)


@router.get("/offer-templates")
async def templates(ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(OfferTemplate).order_by(OfferTemplate.name))).all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "locale": t.locale,
                "body_html": t.body_html,
                "requires_approval": t.requires_approval,
                "version": t.version,
            }
            for t in rows
        ]
    }


@router.post("/offer-templates", status_code=201)
async def create_template(
    body: OfferTemplateIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    if authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise forbidden("offer templates are managed by admins")
    row = OfferTemplate(id=new_id("tpl"), tenant_id=ctx.tenant, **body.model_dump())
    ctx.session.add(row)
    return {"id": row.id, **body.model_dump()}


@router.patch("/offer-templates/{template_id}")
async def patch_template(
    template_id: str, body: OfferTemplateIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    if authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise forbidden("offer templates are managed by admins")
    row = await ctx.session.get(OfferTemplate, template_id)
    if row is None:
        raise not_found("template")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.bump()
    return {"id": row.id, **body.model_dump(), "version": row.version}
