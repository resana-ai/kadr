from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_platform import audit
from kadr_platform.deps import (
    Authed,
    Db,
    IdemHeader,
    OrgHeader,
    Rt,
    ServiceCaller,
    UserCaller,
    idempotent,
    org_scope,
    pick_org,
)
from kadr_platform.errors import invalid
from kadr_platform.models import AuditEvent, WebhookSubscription
from kadr_platform.services import (
    billing,
    calendar,
    connectors,
    holidays,
    marketplace,
    products,
    webhooks,
)

router = APIRouter(prefix="/platform/v1", tags=["integrations"])


class ConnectIn(BaseModel):
    provider: str
    bot_token: str
    channel: str


class FreeBusyIn(BaseModel):
    user_ids: list[str] = Field(max_length=50)
    start: datetime = Field(alias="from")
    end: datetime = Field(alias="to")
    include_off_hours: bool = False


class WebhookIn(BaseModel):
    product: str | None = None
    url: str
    events: list[str]
    description: str | None = None
    org_id: str | None = None


class AuditIn(BaseModel):
    product: str | None = None
    actor: dict[str, Any]
    action: str
    subject: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class AvailabilityIn(BaseModel):
    timezone: str = "Asia/Tehran"
    weekly: dict[str, list[list[str]]]
    time_off: list[dict[str, str]] = Field(default_factory=list)


class ApplicationStatusIn(BaseModel):
    status: str
    product_ref: str | None = None


@router.get("/connections")
async def list_connections(who: Authed, session: Db, org: OrgHeader) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return {
        "items": [connectors.view(c) for c in await connectors.list_connections(session, org_id)]
    }


@router.post("/connections", status_code=201)
async def create_connection(
    body: ConnectIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    connection = await connectors.connect_messenger(
        session,
        rt,
        org_id=org_id,
        actor=who.me,
        provider=body.provider,
        token=body.bot_token,
        channel=body.channel,
    )
    return connectors.view(connection)


@router.delete("/connections/{connection_id}", status_code=204)
async def delete_connection(
    connection_id: str, who: UserCaller, session: Db, org: OrgHeader
) -> Response:
    org_id = await org_scope(session, who, org)
    await connectors.revoke(session, org_id=org_id, actor=who.me, connection_id=connection_id)
    return Response(status_code=204)


@router.post("/connectors/calendar/free_busy")
async def free_busy(
    body: FreeBusyIn, who: ServiceCaller, session: Db, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return {
        "busy": await calendar.free_busy(
            session,
            org_id=org_id,
            user_ids=body.user_ids,
            start=body.start,
            end=body.end,
            include_off_hours=body.include_off_hours,
        )
    }


@router.post("/connectors/{provider}/{action}")
async def connector(
    provider: str,
    action: str,
    body: dict[str, Any],
    who: ServiceCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader,
    key: IdemHeader,
) -> JSONResponse:
    org_id = await org_scope(session, who, org)

    async def compute() -> dict[str, Any]:
        return await connectors.run(
            session,
            rt,
            org_id=org_id,
            provider=provider,
            action=action,
            body=body,
            product=who.product or "",
        )

    return await idempotent(
        session,
        scope=f"connector:{org_id}:{provider}:{action}",
        key=key,
        status_code=200,
        compute=compute,
    )


@router.get("/webhook-subscriptions")
async def list_webhooks(
    who: Authed,
    session: Db,
    org: OrgHeader = None,
    product: str | None = None,
    org_id: str | None = None,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, pick_org(org, org_id))
    product = await billing.resolve_product(session, product, who.product)
    rows = (
        await session.scalars(
            select(WebhookSubscription)
            .where(
                WebhookSubscription.org_id == org_id,
                WebhookSubscription.product == product,
                WebhookSubscription.status != "deleted",
            )
            .order_by(WebhookSubscription.created_at)
        )
    ).all()
    return {"items": [webhooks.view(r) for r in rows]}


@router.post("/webhook-subscriptions", status_code=201)
async def create_webhook(
    body: WebhookIn, who: Authed, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, pick_org(org, body.org_id))
    sub, secret = await webhooks.create(
        session,
        rt,
        org_id=org_id,
        product=await billing.resolve_product(session, body.product, who.product),
        url=body.url,
        events=body.events,
        actor=who.actor,
        description=body.description,
    )
    return webhooks.view(sub, secret=secret)


@router.delete("/webhook-subscriptions/{sub_id}", status_code=204)
async def delete_webhook(sub_id: str, who: Authed, session: Db, org: OrgHeader = None) -> Response:
    org_id = await org_scope(session, who, org)
    sub = await webhooks.get(session, org_id, sub_id)
    sub.status = "deleted"
    await audit.record(
        session,
        org_id=org_id,
        product=sub.product,
        actor=who.actor,
        action="webhook.deleted",
        subject=sub.id,
    )
    return Response(status_code=204)


@router.post("/webhook-subscriptions/{sub_id}/test")
async def test_webhook(
    sub_id: str, who: Authed, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    sub = await webhooks.get(session, org_id, sub_id)
    return webhooks.delivery_view(await webhooks.send_test(session, rt, sub))


@router.post("/webhook-subscriptions/{sub_id}/rotate-secret")
async def rotate_webhook(
    sub_id: str, who: Authed, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    sub = await webhooks.get(session, org_id, sub_id)
    return webhooks.view(sub, secret=await webhooks.rotate(session, sub, who.actor))


@router.get("/webhook-subscriptions/{sub_id}/deliveries")
async def webhook_deliveries(
    sub_id: str, who: Authed, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    sub = await webhooks.get(session, org_id, sub_id)
    return {"items": [webhooks.delivery_view(d) for d in await webhooks.deliveries(session, sub)]}


@router.post("/jobs", status_code=201)
async def upsert_job(
    body: dict[str, Any], who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    job = await marketplace.upsert_job(session, org_id=org_id, product=who.product or "", body=body)
    return {
        "id": job.id,
        "status": job.status,
        "url": f"{rt.settings.public_url.rstrip('/')}/jobs/{job.id}",
        "published_at": job.published_at.isoformat() if job.published_at else None,
    }


@router.patch("/jobs/{job_id}")
async def patch_job(
    job_id: str, body: dict[str, Any], who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    job = await marketplace.patch_job(session, org_id=org_id, job_id=job_id, body=body)
    return {
        "id": job.id,
        "status": job.status,
        "url": f"{rt.settings.public_url.rstrip('/')}/jobs/{job.id}",
    }


@router.get("/applications/{application_id}")
async def get_application(
    application_id: str,
    who: ServiceCaller,
    session: Db,
    org: OrgHeader,
    grant_id: str | None = None,
) -> dict[str, Any]:
    return await marketplace.product_view(
        session, application_id=application_id, org_id=org, grant_id=grant_id
    )


@router.post("/applications/{application_id}/status")
async def application_status(
    application_id: str, body: ApplicationStatusIn, who: ServiceCaller, session: Db
) -> dict[str, Any]:
    changed = await marketplace.sync_status(
        session,
        product=who.product or "",
        application_id=application_id,
        product_status=body.status,
        product_ref=body.product_ref,
    )
    return {"changed": changed}


@router.get("/reference/holidays")
async def reference_holidays(
    who: Authed, session: Db, year: Annotated[int, Query(ge=1300, le=2100)], region: str = "IR"
) -> dict[str, Any]:
    return {
        "items": await holidays.compute(session, year, region),
        "region": region,
        "year": year,
        "calendar": holidays.calendar_of(year),
    }


@router.post("/audit/events", status_code=202)
async def audit_event(
    body: AuditIn, who: ServiceCaller, session: Db, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org) if org else None
    if not body.action:
        raise invalid("action is required", field="action")
    event = await audit.record(
        session,
        org_id=org_id,
        product=who.product or "",
        actor=body.actor,
        action=body.action,
        subject=body.subject,
        meta=body.meta,
    )
    return {"accepted": True, "id": event.id, "hash": event.hash}


@router.get("/audit/events")
async def audit_events(
    who: Authed,
    session: Db,
    org: OrgHeader,
    product: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    query = select(AuditEvent).where(AuditEvent.org_id == org_id)
    if product:
        query = query.where(AuditEvent.product == product)
    rows = (await session.scalars(query.order_by(AuditEvent.id.desc()).limit(limit))).all()
    return {
        "items": [
            {
                "id": r.id,
                "product": r.product,
                "actor": r.actor,
                "action": r.action,
                "subject": r.subject,
                "meta": r.meta,
                "at": r.at.isoformat(),
                "hash": r.hash,
            }
            for r in rows
        ]
    }


@router.put("/products/{product_id}")
async def register_product(
    product_id: str, manifest: dict[str, Any], who: ServiceCaller, session: Db
) -> dict[str, Any]:
    product = await products.register(
        session,
        product_id=product_id,
        client_id=who.client_id,
        client_product=who.product,
        manifest=manifest,
    )
    return {
        "id": product.id,
        "scopes": [s["name"] for s in product.scopes],
        "webhook_events": product.webhook_events,
    }


@router.get("/products")
async def list_products(session: Db) -> dict[str, Any]:
    return {
        "items": [
            {"id": p.id, "name": {"fa": p.name_fa, "en": p.name_en}, "app_url": p.app_url}
            for p in await products.catalog(session)
        ]
    }


@router.get("/calendar/availability")
async def my_availability(who: UserCaller, session: Db) -> dict[str, Any]:
    row = await calendar.availability_of(session, who.me)
    return {"timezone": row.timezone, "weekly": row.weekly, "time_off": row.time_off}


@router.put("/calendar/availability")
async def set_availability(body: AvailabilityIn, who: UserCaller, session: Db) -> dict[str, Any]:
    row = await calendar.set_availability(
        session, who.me, weekly=body.weekly, time_off=body.time_off, timezone=body.timezone
    )
    return {"timezone": row.timezone, "weekly": row.weekly, "time_off": row.time_off}
