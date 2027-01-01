import hashlib
import re
from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import Ctx
from kadr_api.db import bind_tenant, system_session
from kadr_api.domain.messaging import TemplateError, check_sms_template, render
from kadr_api.domain.notifications import Text, job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.domain.scheduling import WorkCalendar
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateMessage,
    Job,
    MessageTemplate,
    Org,
    PortalToken,
    Stage,
)
from kadr_api.services import authz
from kadr_api.services.candidates import delivery_contacts
from kadr_api.services.org import holidays_between, settings_dict
from kadr_common.ids import new_id, new_token
from kadr_common.jalali import format_datetime
from kadr_common.platform import PlatformClient, PlatformError
from kadr_common.text import first_name, sms_parts, to_fa_digits

HIDDEN = "••••••"
PRIVATE_LINK = re.compile(r"(/p/)[A-Za-z0-9_-]{20,}")

log = structlog.get_logger(__name__)

SMS_PART_COST_IRR = 1_500
UNDO_HOLD = "undo_window"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def without_private_links(text: str | None) -> str | None:
    return PRIVATE_LINK.sub(rf"\1{HIDDEN}", text) if text else text


async def issue_portal_token(ctx: Ctx, app: Application) -> str:
    token = new_token(24)
    ctx.session.add(
        PortalToken(
            id=new_id("prt"),
            tenant_id=ctx.tenant,
            application_id=app.id,
            token_hash=token_hash(token),
            expires_at=ctx.now + timedelta(days=ctx.settings.portal_token_ttl_days),
            created_at=ctx.now,
        )
    )
    return token


def portal_url(ctx: Ctx, token: str, path: str = "", locale: str = "en") -> str:
    prefix = "/fa" if locale == "fa" else ""
    return f"{ctx.settings.careers_base_url}{prefix}/p/{token}{path}"


async def calendar(ctx: Ctx) -> WorkCalendar:
    if "calendar" not in ctx.cache:
        data = await settings_dict(ctx)
        holidays = await holidays_between(
            ctx, ctx.now.date() - timedelta(days=1), ctx.now.date() + timedelta(days=120)
        )
        ctx.cache["calendar"] = WorkCalendar.from_settings(data, holidays)
    value: WorkCalendar = ctx.cache["calendar"]
    return value


async def find_template(
    ctx: Ctx, kind: str, channel: str, locale: str = "en", template_id: str | None = None
) -> MessageTemplate | None:
    if template_id:
        tpl = await ctx.session.get(MessageTemplate, template_id)
        if tpl is None or tpl.tenant_id != ctx.tenant:
            raise not_found("message template")
        return tpl if tpl.channel == channel else None
    rows = (
        await ctx.session.scalars(
            select(MessageTemplate).where(
                MessageTemplate.kind == kind,
                MessageTemplate.channel == channel,
                MessageTemplate.active.is_(True),
            )
        )
    ).all()
    for preferred in (locale, "en", "fa"):
        for row in rows:
            if row.locale == preferred and (
                row.scope == "org" or row.owner_id == ctx.principal.sub
            ):
                return row
    return None


async def context_for(
    ctx: Ctx, app: Application, extra: dict[str, Any] | None = None, *, portal_path: str = ""
) -> dict[str, Any]:
    token = await issue_portal_token(ctx, app)
    base = await message_context(ctx, app, portal_url(ctx, token, portal_path, app.locale))
    for key, value in (extra or {}).items():
        base[key] = {**base.get(key, {}), **value} if isinstance(value, dict) else value
    return base


async def preview_context(ctx: Ctx, app: Application) -> dict[str, Any]:
    from kadr_api.services.applications import display_name, is_anonymous

    base = await message_context(ctx, app, portal_url(ctx, HIDDEN, "", app.locale))
    if await is_anonymous(ctx, app):
        label = display_name(app, None, True, app.locale)
        base["candidate"] = {"first_name": label, "name": label}
    return base


async def message_context(ctx: Ctx, app: Application, address: str) -> dict[str, Any]:
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    job = await ctx.session.get(Job, app.job_id)
    org = await ctx.session.get(Org, ctx.tenant)
    english = app.locale == "en"
    title = (job.title_en or job.title) if job and english else (job.title if job else "")
    org_name = (org.name_en or org.name) if org and english else (org.name if org else "")
    return {
        "candidate": {
            "first_name": first_name(candidate.name) if candidate else "",
            "name": candidate.name if candidate else "",
        },
        "job": {
            "title": title,
            "title_en": (job.title_en if job else None) or (job.title if job else ""),
        },
        "org": {"name": org_name},
        "portal": {"url": address},
    }


async def schedule(
    ctx: Ctx,
    app: Application,
    *,
    kind: str,
    channel: str,
    to: str,
    subject: str | None,
    body: str,
    send_at: datetime | None = None,
    template_id: str | None = None,
    hold_reason: str | None = None,
) -> CandidateMessage:
    when = send_at or ctx.now
    parts = None
    if channel == "sms":
        when = (await calendar(ctx)).next_sms_moment(when)
        parts = sms_parts(body).parts
    msg = CandidateMessage(
        id=new_id("msg"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        direction="out",
        kind=kind,
        template_id=template_id,
        channel=channel,
        to_address=to,
        subject=subject,
        body=body,
        status="scheduled",
        send_at=when,
        sms_parts=parts,
        created_by=ctx.principal.agent_id or ctx.principal.sub,
        hold_reason=hold_reason,
    )
    ctx.session.add(msg)
    ctx.activity(
        "message.scheduled",
        application_id=app.id,
        ref=msg.id,
        meta={"kind": kind, "channel": channel, "send_at": when.isoformat()},
    )
    return msg


async def usable_channels(
    ctx: Ctx,
    wanted: tuple[str, ...],
    *,
    has_email: bool,
    has_phone: bool,
    allow_fallback: bool = True,
) -> tuple[str, ...]:
    reachable = {"email": has_email, "sms": has_phone}
    usable = [
        c
        for c in dict.fromkeys(wanted)
        if reachable.get(c) and await ctx.platform.channel_available(c)
    ]
    if usable or not allow_fallback or not wanted:
        return tuple(usable)
    for channel in ("email", "sms"):
        if (
            channel not in wanted
            and reachable[channel]
            and await ctx.platform.channel_available(channel)
        ):
            return (channel,)
    return ()


def localized(value: Any, locale: str) -> Any:
    if isinstance(value, dict):
        if value and set(value) <= {"en", "fa"}:
            return value.get(locale) or value.get("en") or value.get("fa")
        return {k: localized(v, locale) for k, v in value.items()}
    if isinstance(value, list):
        return [localized(v, locale) for v in value]
    return value


def hours(count: int) -> Text:
    return {"en": f"{count} hours", "fa": f"{to_fa_digits(str(count))} ساعت"}


async def tell_applicant(
    ctx: Ctx,
    app: Application,
    job: Job,
    kind: str,
    portal_path: str | None,
    *,
    interview: dict[str, str | int] | None = None,
    **params: Any,
) -> bool:
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    if candidate is None or not candidate.resana_user_id or not app.resana_application_id:
        return False
    org = await ctx.session.get(Org, ctx.tenant)
    name = {"en": (org.name_en or org.name), "fa": org.name} if org else {"en": "", "fa": ""}
    destination = None
    if portal_path is not None:
        token = await issue_portal_token(ctx, app)
        destination = portal_url(ctx, token, portal_path, app.locale)
    ctx.notify(
        [candidate.resana_user_id],
        kind,
        notice(kind, job=job_name(job), org=name, **params),
        link=destination,
        interview=interview,
    )
    return True


async def message_candidate(
    ctx: Ctx,
    app: Application,
    kind: str,
    *,
    channels: tuple[str, ...] = ("email", "sms"),
    send_at: datetime | None = None,
    template_id: str | None = None,
    extra: dict[str, Any] | None = None,
    body: Text | str | None = None,
    subject: Text | str | None = None,
    hold_reason: str | None = None,
    portal_path: str = "",
    require_contact: bool = False,
    allow_fallback: bool = True,
) -> list[CandidateMessage]:
    locale = app.locale or "en"
    body = localized(body, locale)
    subject = localized(subject, locale)
    if template_id is not None and (not isinstance(template_id, str) or not template_id.strip()):
        raise ProblemError(422, "validation-error", "choose a message template")
    if (body is not None and not isinstance(body, str)) or (
        subject is not None and not isinstance(subject, str)
    ):
        raise ProblemError(422, "validation-error", "choose localized message text")
    use_template = template_id is not None or kind != "custom"
    if not use_template and (not body or not body.strip()):
        return []
    emails, phones = await delivery_contacts(
        ctx.session, app.candidate_id, required=require_contact
    )
    selected = await usable_channels(
        ctx,
        channels,
        has_email=bool(emails),
        has_phone=bool(phones),
        allow_fallback=allow_fallback,
    )
    if not selected:
        return []
    context = await context_for(ctx, app, localized(extra, locale), portal_path=portal_path)
    out: list[CandidateMessage] = []
    for channel in selected:
        to = (emails[:1] if channel == "email" else phones[:1]) or []
        if not to:
            continue
        tpl = await find_template(ctx, kind, channel, locale, template_id) if use_template else None
        raw_body = str(body) if body is not None else (tpl.body if tpl else None)
        if raw_body is None or not raw_body.strip():
            continue
        try:
            if channel == "sms":
                check_sms_template(raw_body)
            text = render(raw_body, context, strict=False)
            if not text.strip():
                continue
            subj = (
                render(
                    str(subject) if subject is not None else (tpl.subject or "" if tpl else ""),
                    context,
                    strict=False,
                )
                or None
            )
        except TemplateError as exc:
            raise ProblemError(422, "validation-error", str(exc)) from exc
        out.append(
            await schedule(
                ctx,
                app,
                kind=kind,
                channel=channel,
                to=to[0],
                subject=subj,
                body=text,
                send_at=send_at,
                template_id=tpl.id if tpl else template_id,
                hold_reason=hold_reason,
            )
        )
    return out


async def cancel(ctx: Ctx, message: CandidateMessage) -> CandidateMessage:
    if message.status != "scheduled":
        raise conflict("only scheduled messages can be cancelled")
    message.status = "cancelled"
    ctx.activity("message.cancelled", application_id=message.application_id, ref=message.id)
    return message


async def cancel_pending(
    ctx: Ctx, app_id: str, *, kinds: set[str] | None = None, hold_reason: str | None = None
) -> int:
    rows = (
        await ctx.session.scalars(
            select(CandidateMessage).where(
                CandidateMessage.application_id == app_id, CandidateMessage.status == "scheduled"
            )
        )
    ).all()
    count = 0
    for row in rows:
        if kinds and row.kind not in kinds:
            continue
        if hold_reason and row.hold_reason != hold_reason:
            continue
        row.status = "cancelled"
        count += 1
    return count


async def preview(
    ctx: Ctx, *, body: str, subject: str | None, channel: str, application_id: str | None
) -> dict[str, Any]:
    if application_id:
        app, _, _ = await authz.load_application(ctx, application_id, Action.MESSAGE_SEND)
        context = await preview_context(ctx, app)
    else:
        context = localized(
            {
                "candidate": {
                    "first_name": {"en": "Sara", "fa": "نگار"},
                    "name": {"en": "Sara Rahimi", "fa": "نگار احمدی"},
                },
                "job": {"title": {"en": "Senior Go Engineer", "fa": "برنامه‌نویس ارشد Go"}},
                "org": {"name": {"en": "Example Co", "fa": "نمونه"}},
                "portal": {"url": portal_url(ctx, HIDDEN, "", ctx.locale)},
                "link": {"deadline": hours(72)},
                "interview": {
                    "when": {"en": "Saturday 11 October, 10:00", "fa": "شنبه ۱۹ مهر، ساعت ۱۰:۰۰"},
                    "where": {"en": "Head office", "fa": "دفتر مرکزی"},
                },
            },
            ctx.locale,
        )
    try:
        if channel == "sms":
            check_sms_template(body)
        text = render(body, context, strict=False)
        subj = render(subject or "", context, strict=False) or None
    except TemplateError as exc:
        raise ProblemError(422, "validation-error", str(exc)) from exc
    result: dict[str, Any] = {"channel": channel, "subject": subj, "body": text}
    if channel == "sms":
        count = sms_parts(text)
        result["sms"] = {
            "encoding": count.encoding,
            "characters": count.characters,
            "parts": count.parts,
            "estimated_cost": {"amount": count.parts * SMS_PART_COST_IRR, "currency": "IRR"},
        }
    return result


SEND_LEASE = timedelta(minutes=5)


async def _claim_due(
    sessionmaker: async_sessionmaker[AsyncSession], now: datetime, batch: int
) -> list[tuple[str, datetime]]:
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(CandidateMessage)
                .where(
                    CandidateMessage.status == "scheduled",
                    CandidateMessage.send_at <= now,
                    CandidateMessage.direction == "out",
                )
                .order_by(CandidateMessage.send_at)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        claimed = []
        for msg in rows:
            app = await session.get(Application, msg.application_id)
            if app is None or (
                app.status == "rejected"
                and msg.kind not in ("reject", "review_result", "new_opening")
            ):
                msg.status = "cancelled"
                continue
            claimed.append((msg.id, msg.send_at))
            msg.send_at = now + SEND_LEASE
        return claimed


async def dispatch_due(
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    *,
    now: datetime,
    batch: int = 100,
) -> int:
    sent = 0
    for message_id, planned in await _claim_due(sessionmaker, now, batch):
        async with system_session(sessionmaker) as session:
            msg = await session.get(CandidateMessage, message_id)
            if msg is None or msg.status != "scheduled":
                continue
            app = await session.get(Application, msg.application_id)
            if app is None or app.tenant_id != msg.tenant_id:
                msg.status = "cancelled"
                continue
            emails, phones = await delivery_contacts(session, app.candidate_id)
            eligible = emails if msg.channel == "email" else phones if msg.channel == "sms" else []
            if msg.to_address not in eligible:
                msg.status = "cancelled"
                msg.error = "contact-review-required"
                msg.send_at = planned
                continue
            order: dict[str, Any] = {
                "channel": msg.channel,
                "to": msg.to_address or "",
                "subject": msg.subject,
                "body": msg.body,
                "idempotency_key": msg.id,
                "reply_to_ref": msg.application_id,
            }
            tenant_id = msg.tenant_id
        change: dict[str, Any] = {"send_at": planned}
        try:
            res = await platform.send_message(tenant_id, **order)
            change |= {"status": "sent", "comms_message_id": res.message_id, "sent_at": now}
            sent += 1
        except PlatformError as exc:
            change["error"] = exc.detail[:300]
            if exc.status >= 500 or exc.status == 0:
                change["send_at"] = now + timedelta(minutes=2)
            else:
                change["status"] = "failed"
        async with system_session(sessionmaker) as session:
            msg = await session.get(CandidateMessage, message_id, with_for_update=True)
            if msg is not None:
                for field, value in change.items():
                    setattr(msg, field, value)
    return sent


async def record_delivery(
    session: AsyncSession, tenant_id: str, comms_message_id: str, status: str
) -> CandidateMessage | None:
    await bind_tenant(session, tenant_id)
    msg = await session.scalar(
        select(CandidateMessage).where(CandidateMessage.comms_message_id == comms_message_id)
    )
    if msg is None:
        return None
    msg.status = "delivered" if status == "delivered" else "failed"
    return msg


def format_when(moment: datetime, locale: str = "en") -> str:
    return format_datetime(moment, locale)


DRAFT_KINDS = ("ack", "reviewing", "invite", "reminder", "followup", "reply", "reject")
_FALLBACK_KIND = {"followup": "custom", "reply": "custom"}


async def draft_message(
    ctx: Ctx,
    app: Application,
    *,
    kind: str,
    notes: str | None,
    candidate_message: str | None,
    tone: str,
    locale: str | None,
) -> dict[str, Any]:
    lang = locale or app.locale or "en"
    english = lang == "en"
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    job = await ctx.session.get(Job, app.job_id)
    org = await ctx.session.get(Org, ctx.tenant)
    stage = await ctx.session.get(Stage, app.stage_id)
    title = ((job.title_en or job.title) if english else job.title) if job else ""
    company = ((org.name_en or org.name) if english else org.name) if org else ""
    stage_name = ((stage.name_en or stage.name) if english else stage.name) if stage else None
    first = first_name(candidate.name) if candidate else ""
    try:
        if kind == "reject":
            res = await ctx.platform.ai(
                "prompts/kadr/rejection_drafter",
                {
                    "first_name": first,
                    "job_title": title,
                    "company": company,
                    "stage": stage_name,
                    "tone": tone,
                },
                org_id=ctx.tenant,
                locale=lang,
            )
            subject = None
        else:
            res = await ctx.platform.ai(
                "prompts/kadr/message_drafter",
                {
                    "kind": kind,
                    "first_name": first,
                    "job_title": title,
                    "company": company,
                    "placeholders": ["{{ portal.url }}"],
                    "notes": notes,
                    "candidate_message": candidate_message,
                },
                org_id=ctx.tenant,
                locale=lang,
            )
            subject = str(res.output.get("subject") or "") or None
        return {
            "available": True,
            "kind": kind,
            "locale": lang,
            "subject": subject,
            "body": str(res.output.get("body") or ""),
            "prompt_version": res.prompt_version,
            "model": res.model_version,
        }
    except PlatformError as exc:
        log.warning("message.draft_unavailable", application_id=app.id, status=exc.status)
    tpl = await find_template(ctx, _FALLBACK_KIND.get(kind, kind), "email", lang)
    return {
        "available": False,
        "kind": kind,
        "locale": lang,
        "subject": tpl.subject if tpl else None,
        "body": tpl.body if tpl else "",
        "prompt_version": None,
        "model": None,
    }
