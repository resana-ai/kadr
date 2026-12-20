import base64
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.text import normalize_email, normalize_phone, sms_parts
from kadr_platform import outbox
from kadr_platform.crypto import contact_hash, random_token
from kadr_platform.errors import ProblemError, invalid
from kadr_platform.i18n import Translator
from kadr_platform.models import (
    InboundAddress,
    Message,
    Notification,
    NotificationPreference,
    Org,
    User,
)
from kadr_platform.providers.mail import Attachment, MailError, OutgoingMail
from kadr_platform.providers.sms import SmsError
from kadr_platform.runtime import Runtime
from kadr_platform.services import billing
from kadr_platform.templating import EmailContent, render_email

log = structlog.get_logger(__name__)

CHANNELS = ("email", "sms")
RETRY_DELAYS = (30, 120, 600, 1800, 3600, 7200)
DEFAULT_EMAIL_KINDS = ("mention", "approval_requested", "offer_decision", "interview_assigned")


def destination(channel: str, to: str) -> str:
    if channel == "email":
        value = normalize_email(to)
    elif channel == "sms":
        value = normalize_phone(to)
    else:
        raise invalid(f"unsupported channel {channel}")
    if not value:
        raise invalid(f"{to!r} is not a valid {channel} destination", field="to")
    return value


async def enqueue(
    session: AsyncSession,
    *,
    product: str,
    channel: str,
    to: str,
    body: str,
    subject: str | None = None,
    html: str | None = None,
    org_id: str | None = None,
    locale: str = "en",
    recipient_name: str | None = None,
    attachments: list[Attachment] | None = None,
    reply_ref: str | None = None,
    transactional: bool = True,
    retain_recipient: bool = True,
    idempotency_key: str | None = None,
) -> Message:
    if channel not in CHANNELS:
        raise invalid(f"unsupported channel {channel}", field="channel")
    if idempotency_key:
        existing = await session.scalar(
            select(Message).where(Message.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing
    address = destination(channel, to)
    if channel == "sms" and org_id:
        await billing.consume(
            session,
            org_id=org_id,
            product=product,
            unit="sms",
            quantity=max(sms_parts(body).parts, 1),
        )
    now = datetime.now(UTC)
    message = Message(
        id=new_id("msg"),
        org_id=org_id,
        product=product,
        channel=channel,
        recipient=address,
        recipient_hash=contact_hash(address),
        recipient_name=recipient_name,
        subject=subject,
        body=body,
        html=html,
        locale=locale,
        attachments=[
            {
                "filename": a.filename,
                "content_type": a.content_type,
                "data": base64.b64encode(a.data).decode(),
                "method": a.inline_method or "",
            }
            for a in attachments or []
        ],
        reply_ref=reply_ref,
        reply_token=random_token(12).replace("-", "x").replace("_", "y").lower()[:16],
        transactional=transactional,
        retain_recipient=retain_recipient,
        status="queued",
        attempts=0,
        next_attempt_at=now,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    session.add(message)
    await session.flush()
    await session.execute(text("SELECT pg_notify('platform_messages', :id)"), {"id": message.id})
    return message


async def send_platform_email(
    session: AsyncSession,
    rt: Runtime,
    *,
    to: str,
    locale: str,
    content: EmailContent,
    name: str | None = None,
    attachments: list[Attachment] | None = None,
    org_id: str | None = None,
) -> Message:
    t = Translator(locale)
    brand = rt.settings.brand_name_fa if t.locale == "fa" else rt.settings.brand_name_en
    text_body, html = render_email(content, t, brand=brand)
    return await enqueue(
        session,
        product="platform",
        channel="email",
        to=to,
        subject=content.subject,
        body=text_body,
        html=html,
        org_id=org_id,
        locale=t.locale,
        recipient_name=name,
        attachments=attachments,
    )


async def _org_name(session: AsyncSession, org_id: str | None, locale: str) -> str | None:
    if not org_id:
        return None
    org = await session.get(Org, org_id)
    if org is None:
        return None
    return org.name_en if locale == "en" and org.name_en else org.name


async def _deliver_email(session: AsyncSession, rt: Runtime, message: Message) -> str:
    settings = rt.settings
    html = message.html
    if html is None and message.product != "platform":
        t = Translator(message.locale)
        brand = settings.brand_name_fa if t.locale == "fa" else settings.brand_name_en
        _, html = render_email(
            EmailContent(
                subject=message.subject or brand,
                heading=message.subject or brand,
                preformatted=message.body,
                org_name=await _org_name(session, message.org_id, t.locale),
            ),
            t,
            brand=brand,
        )
    headers = {"Auto-Submitted": "auto-generated"}
    if not message.transactional:
        headers["List-Unsubscribe"] = f"<mailto:u-{message.reply_token}@{settings.inbound_domain}>"
    if message.product != "platform":
        headers["X-Resana-Product"] = message.product
    mail = OutgoingMail(
        to=message.recipient or "",
        to_name=message.recipient_name,
        subject=message.subject or "",
        text=message.body,
        html=html,
        reply_to=f"r-{message.reply_token}@{settings.inbound_domain}",
        envelope_from=f"b-{message.reply_token}@{settings.inbound_domain}",
        message_id=f"<{message.id}@{settings.inbound_domain}>",
        headers=headers,
        attachments=[
            Attachment(
                filename=a["filename"],
                content_type=a["content_type"],
                data=base64.b64decode(a["data"]),
                inline_method=a.get("method") or None,
            )
            for a in message.attachments
        ],
    )
    return await rt.mailer.send(mail)


async def _deliver_sms(rt: Runtime, message: Message) -> str:
    if rt.sms is None:
        raise SmsError("no SMS provider is configured", permanent=True)
    return await rt.sms.send(message.recipient or "", message.body)


async def dispatch_due(rt: Runtime, *, limit: int = 20) -> int:
    now = datetime.now(UTC)
    handled = 0
    async with rt.sessionmaker() as session, session.begin():
        due = (
            await session.scalars(
                select(Message)
                .where(Message.status.in_(("queued", "retrying")), Message.next_attempt_at <= now)
                .order_by(Message.next_attempt_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for message in due:
            handled += 1
            message.attempts += 1
            try:
                if message.channel == "email":
                    ref = await _deliver_email(session, rt, message)
                    message.provider = "smtp"
                else:
                    ref = await _deliver_sms(rt, message)
                    message.provider = rt.sms.name if rt.sms else None
            except (MailError, SmsError) as exc:
                await _failed(session, message, str(exc), permanent=exc.permanent)
                continue
            message.status = "delivered"
            message.provider_ref = ref[:200]
            message.sent_at = message.delivered_at = datetime.now(UTC)
            message.error = None
            if not message.retain_recipient:
                message.recipient = None
            if message.product != "platform":
                await outbox.emit(
                    session,
                    "core.message.delivered",
                    key=message.id,
                    org_id=message.org_id,
                    data={
                        "message_id": message.id,
                        "status": "delivered",
                        "channel": message.channel,
                        "product": message.product,
                        "provider": message.provider,
                    },
                )
    return handled


async def _failed(session: AsyncSession, message: Message, error: str, *, permanent: bool) -> None:
    message.error = error[:1000]
    if permanent or message.attempts > len(RETRY_DELAYS):
        message.status = "failed"
        message.next_attempt_at = None
        log.warning("comms.message_failed", message_id=message.id, error=error[:200])
        if message.product != "platform":
            await outbox.emit(
                session,
                "core.message.failed",
                key=message.id,
                org_id=message.org_id,
                data={
                    "message_id": message.id,
                    "status": "failed",
                    "channel": message.channel,
                    "product": message.product,
                    "reason": "permanent" if permanent else "retries_exhausted",
                },
            )
        return
    message.status = "retrying"
    message.next_attempt_at = datetime.now(UTC) + timedelta(
        seconds=RETRY_DELAYS[message.attempts - 1]
    )


def localized(value: str | dict[str, str], locale: str) -> str:
    if isinstance(value, str):
        return value
    return value.get(locale) or value.get("en") or next(iter(value.values()), "")


async def notify_users(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str | None,
    product: str,
    user_ids: list[str],
    kind: str,
    title: str | dict[str, str],
    body: str | dict[str, str] | None,
    link: str | None,
) -> int:
    now = datetime.now(UTC)
    users = {
        u.id: u
        for u in (await session.scalars(select(User).where(User.id.in_(user_ids)))).all()
        if u.disabled_at is None
    }
    prefs = {
        p.user_id: p
        for p in (
            await session.scalars(
                select(NotificationPreference).where(NotificationPreference.user_id.in_(users))
            )
        ).all()
    }
    for user in users.values():
        heading = localized(title, user.locale)
        message = localized(body, user.locale) if body else None
        note = Notification(
            id=new_id("ntf"),
            org_id=org_id,
            user_id=user.id,
            product=product,
            kind=kind,
            title=heading,
            body=message,
            link=link,
            created_at=now,
        )
        session.add(note)
        pref = prefs.get(user.id)
        kinds = pref.email_kinds if pref is not None else list(DEFAULT_EMAIL_KINDS)
        if kind in kinds and user.email_verified_at is not None:
            t = Translator(user.locale)
            await send_platform_email(
                session,
                rt,
                to=user.email,
                name=user.name,
                locale=user.locale,
                org_id=org_id,
                content=EmailContent(
                    subject=heading,
                    heading=heading,
                    paragraphs=[message] if message else [],
                    button=(t("email.notification.open"), link) if link else None,
                    footnote=t("email.notification.footnote"),
                    org_name=await _org_name(session, org_id, user.locale),
                ),
            )
            note.emailed_at = now
    await session.flush()
    await session.execute(
        text("SELECT pg_notify('platform_notifications', :ids)"), {"ids": ",".join(users)}
    )
    return len(users)


async def list_notifications(
    session: AsyncSession, *, user_id: str, org_id: str | None, limit: int, product: str | None
) -> tuple[list[Notification], int]:
    query = select(Notification).where(Notification.user_id == user_id)
    if org_id:
        query = query.where(Notification.org_id == org_id)
    if product:
        query = query.where(Notification.product == product)
    items = (
        await session.scalars(query.order_by(Notification.created_at.desc()).limit(limit))
    ).all()
    unread = await session.scalar(
        select(func.count()).select_from(query.where(Notification.read_at.is_(None)).subquery())
    )
    return list(items), int(unread or 0)


async def mark_read(session: AsyncSession, *, user_id: str, ids: list[str] | None) -> None:
    stmt = update(Notification).where(
        Notification.user_id == user_id, Notification.read_at.is_(None)
    )
    if ids:
        stmt = stmt.where(Notification.id.in_(ids))
    await session.execute(stmt.values(read_at=datetime.now(UTC)))


async def inbound_address(
    session: AsyncSession, rt: Runtime, *, org_id: str, product: str, ref: str
) -> dict[str, str]:
    existing = await session.scalar(
        select(InboundAddress).where(
            InboundAddress.org_id == org_id,
            InboundAddress.product == product,
            InboundAddress.ref == ref,
            InboundAddress.disabled_at.is_(None),
        )
    )
    if existing is None:
        org = await session.get(Org, org_id)
        if org is None:
            raise ProblemError(404, "not_found", "organization not found")
        local = f"{org.slug[:24]}-{random_token(6).lower().replace('_', '').replace('-', '')[:8]}"
        existing = InboundAddress(
            local_part=local, org_id=org_id, product=product, ref=ref, created_at=datetime.now(UTC)
        )
        session.add(existing)
        await session.flush()
    return {"address": f"{existing.local_part}@{rt.settings.inbound_domain}", "ref": ref}


def message_view(message: Message) -> dict[str, Any]:
    return {
        "message_id": message.id,
        "status": "sent" if message.status in ("queued", "retrying") else message.status,
        "channel": message.channel,
    }
