import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.text import normalize_email, normalize_phone
from kadr_platform import outbox
from kadr_platform.crypto import contact_hash
from kadr_platform.errors import invalid, not_found
from kadr_platform.i18n import Translator
from kadr_platform.models import DsrRequest, Grant, Product, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import comms, files
from kadr_platform.templating import EmailContent


async def create_grant(
    session: AsyncSession,
    *,
    org_id: str,
    product: str,
    purpose: str,
    resource: str | None,
    user_id: str | None = None,
    contact: str | None = None,
    scope: list[str] | None = None,
) -> Grant:
    if not user_id and not contact:
        raise invalid("a grant needs a user or a verified contact")
    grant = Grant(
        id=new_id("grt"),
        subject_type="user" if user_id else "contact",
        user_id=user_id,
        contact_hash=contact_hash(contact) if contact else None,
        org_id=org_id,
        product=product,
        purpose=purpose,
        resource=resource,
        scope=scope or [],
        created_at=datetime.now(UTC),
    )
    session.add(grant)
    await session.flush()
    await outbox.emit(
        session,
        "core.consent.granted",
        key=grant.id,
        org_id=org_id,
        data={"grant_id": grant.id, "purpose": purpose, "product": product, "resource": resource},
    )
    return grant


async def check(session: AsyncSession, grant_id: str) -> Grant | None:
    grant = await session.get(Grant, grant_id)
    if grant is None or grant.revoked_at is not None:
        return None
    return grant


async def revoke(session: AsyncSession, grant: Grant) -> None:
    if grant.revoked_at is not None:
        return
    grant.revoked_at = datetime.now(UTC)
    await outbox.emit(
        session,
        "core.consent.revoked",
        key=grant.id,
        org_id=grant.org_id,
        data={
            "grant_id": grant.id,
            "purpose": grant.purpose,
            "product": grant.product,
            "resource": grant.resource,
        },
    )


def _subject(user: User | None, email: str | None, phone: str | None) -> tuple[dict[str, Any], str]:
    emails = sorted(
        {
            e
            for e in (normalize_email(user.email) if user else None, normalize_email(email or ""))
            if e
        }
    )
    phones = sorted(
        {
            p
            for p in (
                normalize_phone(user.phone or "") if user and user.phone else None,
                normalize_phone(phone or ""),
            )
            if p
        }
    )
    if not emails and not phones:
        raise invalid("a verified email or mobile number is required")
    key = emails[0] if emails else phones[0]
    subject: dict[str, Any] = {"emails": emails, "phones": phones}
    if user:
        subject["user_id"] = user.id
    return subject, contact_hash(key)


async def request_dsr(
    session: AsyncSession,
    *,
    kind: str,
    user: User | None,
    email: str | None = None,
    phone: str | None = None,
) -> DsrRequest:
    if kind not in ("access", "delete"):
        raise invalid("kind must be access or delete", field="kind")
    subject, digest = _subject(user, email, phone)
    products = [
        p.id for p in (await session.scalars(select(Product).where(Product.dsr.is_(True)))).all()
    ]
    request = DsrRequest(
        id=new_id("dsrr"),
        kind=kind,
        user_id=user.id if user else None,
        contact_hash=digest,
        subject={
            "emails": subject["emails"],
            "phones": subject["phones"],
            **({"user_id": user.id} if user else {}),
        },
        status="open",
        expected_products=products,
        results={},
        created_at=datetime.now(UTC),
    )
    session.add(request)
    await session.flush()
    await outbox.emit(
        session,
        "core.dsr.requested",
        key=request.id,
        data={"dsr_id": request.id, "kind": kind, "subject": subject, "products": products},
    )
    return request


async def record_result(
    session: AsyncSession,
    rt: Runtime,
    *,
    dsr_id: str,
    product: str,
    status: str,
    summary: dict[str, Any],
) -> DsrRequest:
    request = await session.get(DsrRequest, dsr_id, with_for_update=True)
    if request is None:
        raise not_found("data request")
    results = dict(request.results)
    results[product] = {"status": status, "summary": summary, "at": datetime.now(UTC).isoformat()}
    request.results = results
    if set(request.expected_products) <= set(results) and request.status == "open":
        await complete(session, rt, request)
    return request


async def complete(session: AsyncSession, rt: Runtime, request: DsrRequest) -> None:
    request.status = "completed"
    request.completed_at = datetime.now(UTC)
    user = await session.get(User, request.user_id) if request.user_id else None
    if request.kind == "access":
        export = {
            "request_id": request.id,
            "generated_at": request.completed_at.isoformat(),
            "account": {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "phone": user.phone,
                "locale": user.locale,
                "created_at": user.created_at.isoformat() if user.created_at else None,
            }
            if user
            else None,
            "products": request.results,
        }
        stored = await files.store_bytes(
            session,
            rt,
            org_id=None,
            product="platform",
            name=f"data-export-{request.id}.json",
            content_type="application/json",
            data=json.dumps(export, ensure_ascii=False, indent=2).encode(),
            owner_user_id=request.user_id,
            retain_days=30,
        )
        request.export_file_id = stored.id
    to = user.email if user else (request.subject.get("emails") or [None])[0]
    if to:
        t = Translator(user.locale if user else "en")
        await comms.send_platform_email(
            session,
            rt,
            to=to,
            locale=t.locale,
            content=EmailContent(
                subject=t(f"email.dsr.{request.kind}.subject"),
                heading=t(f"email.dsr.{request.kind}.heading"),
                paragraphs=[t(f"email.dsr.{request.kind}.body")],
                button=(t("email.dsr.button"), f"{rt.settings.public_url}/account/privacy")
                if user
                else None,
            ),
        )
