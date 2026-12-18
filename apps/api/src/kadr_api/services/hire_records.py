from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.context import SOURCE, Ctx
from kadr_api.models import (
    Activity,
    Application,
    Candidate,
    Department,
    Job,
    Offer,
    Outbox,
)
from kadr_api.services.candidates import delivery_contacts
from kadr_common.events import CloudEvent
from kadr_common.onboarding import START_CHANGED, StartChange
from kadr_common.platform import PlatformClient

HIRES_TOPIC = "kadr-int.hires"
PURPOSE = "pazira.onboarding"
SHARED = ["name", "phone", "role", "department", "employment_type", "start_date"]


def queue(session: AsyncSession, app: Application) -> None:
    event = CloudEvent(
        source=SOURCE,
        type=f"{HIRES_TOPIC}.record",
        subject=app.id,
        tenantid=app.tenant_id,
        data={"application_id": app.id},
    )
    session.add(
        Outbox(
            id=event.id,
            tenant_id=app.tenant_id,
            topic=HIRES_TOPIC,
            key=app.id,
            payload=event.to_bytes(),
        )
    )


async def send(session: AsyncSession, platform: PlatformClient, event: CloudEvent) -> bool:
    app = await session.get(Application, str(event.data["application_id"]))
    if app is None or app.tenant_id != event.tenantid or app.status != "hired":
        return False
    candidate = await session.get(Candidate, app.candidate_id)
    job = await session.get(Job, app.job_id)
    offer = await session.scalar(
        select(Offer)
        .where(Offer.application_id == app.id, Offer.status == "accepted")
        .order_by(Offer.updated_at.desc())
        .limit(1)
    )
    _, phones = await delivery_contacts(session, app.candidate_id)
    phone = phones[0] if phones else None
    agreed = offer is not None and bool((offer.acceptance or {}).get("onboarding_consent"))
    if candidate is None or candidate.deleted_at or job is None or not phone or not agreed:
        return False
    department = await session.get(Department, job.department_id) if job.department_id else None
    grant_id = await platform.create_grant(
        app.tenant_id,
        subject=f"hire:kadr:{app.id}",
        contact=phone,
        purpose=PURPOSE,
        data=SHARED,
        idempotency_key=event.id,
    )
    record: dict[str, Any] = {
        "name": candidate.name,
        "mobile": phone,
        "position_title": job.title,
        "start_date": app.start_date or (offer.start_date if offer else None),
        "department": department.name if department else None,
        "employment_type": offer.employment_type if offer else None,
        "resana_user_id": candidate.resana_user_id,
        "consent_grant_id": grant_id,
    }
    await platform.put_hire(app.tenant_id, app.id, record)
    return True


async def apply_start(ctx: Ctx, change: StartChange) -> bool:
    app = await ctx.session.get(Application, change.source_ref.ref_id, with_for_update=True)
    if not app or app.tenant_id != ctx.tenant or app.status != "hired" or app.withdrawn_at:
        return False
    if app.start_date != change.previous_start_date.isoformat():
        return False
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    if not candidate or candidate.deleted_at:
        return False
    offer = await ctx.session.scalar(
        select(Offer)
        .where(
            Offer.tenant_id == ctx.tenant,
            Offer.application_id == app.id,
            Offer.status == "accepted",
        )
        .order_by(Offer.updated_at.desc())
        .limit(1)
        .with_for_update()
    )
    if not offer or (offer.acceptance or {}).get("onboarding_consent") is not True:
        return False
    latest = await ctx.session.scalar(
        select(Activity)
        .where(
            Activity.tenant_id == ctx.tenant,
            Activity.application_id == app.id,
            Activity.actor_id == "pazira",
            Activity.kind == START_CHANGED,
        )
        .order_by(Activity.meta["version"].as_integer().desc())
        .limit(1)
    )
    if latest and (latest.ref != change.new_hire_id or latest.meta["version"] >= change.version):
        return False
    app.start_date = change.start_date.isoformat()
    app.bump()
    details = {"version": change.version, "event_id": change.event_id, "start_date": app.start_date}
    ctx.activity(
        START_CHANGED,
        application_id=app.id,
        job_id=app.job_id,
        ref=change.new_hire_id,
        actor={"type": "service", "id": "pazira"},
        meta=details,
    )
    ctx.audit(START_CHANGED, app.id, details)
    return True
