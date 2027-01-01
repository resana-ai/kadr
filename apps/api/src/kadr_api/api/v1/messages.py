from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.messaging import TemplateError, check_sms_template, variables
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, forbidden, not_found
from kadr_api.models import CandidateMessage, MessageTemplate
from kadr_api.security import AppsRead, AppsWrite
from kadr_api.services import authz, messaging
from kadr_common.ids import new_id

router = APIRouter(prefix="/v1", tags=["messages"])


async def reader(principal: AppsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: AppsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


class SendIn(BaseModel):
    kind: str = "custom"
    channels: list[Literal["email", "sms"]] = Field(default=["email"])
    template_id: str | None = None
    subject: str | None = None
    body: str | None = Field(default=None, max_length=5000)


class DraftIn(BaseModel):
    kind: Literal["ack", "reviewing", "invite", "reminder", "followup", "reply", "reject"]
    notes: str | None = Field(default=None, max_length=2000)
    candidate_message: str | None = Field(default=None, max_length=4000)
    tone: Literal["warm", "formal", "brief"] = "warm"
    locale: Literal["fa", "en"] | None = None


class PreviewIn(BaseModel):
    channel: Literal["email", "sms"] = "email"
    template_id: str | None = None
    subject: str | None = None
    body: str | None = None
    application_id: str | None = None


class TemplateIn(BaseModel):
    kind: str
    channel: Literal["email", "sms"]
    locale: Literal["fa", "en"] = "en"
    name: str = ""
    subject: str | None = None
    body: str = Field(min_length=2, max_length=5000)
    scope: Literal["org", "personal"] = "personal"
    active: bool = True


def msg_view(m: CandidateMessage) -> dict[str, Any]:
    return {
        "id": m.id,
        "direction": m.direction,
        "kind": m.kind,
        "channel": m.channel,
        "subject": messaging.without_private_links(m.subject),
        "body": messaging.without_private_links(m.body),
        "status": m.status,
        "send_at": m.send_at,
        "sent_at": m.sent_at,
        "sms_parts": m.sms_parts,
        "error": m.error,
        "created_at": m.created_at,
        "hold_reason": m.hold_reason,
    }


def tpl_view(t: MessageTemplate) -> dict[str, Any]:
    return {
        "id": t.id,
        "kind": t.kind,
        "channel": t.channel,
        "locale": t.locale,
        "name": t.name,
        "subject": t.subject,
        "body": t.body,
        "scope": t.scope,
        "owner_id": t.owner_id,
        "active": t.active,
        "is_default": t.is_default,
        "version": t.version,
        "variables": variables(t.body),
    }


@router.post("/applications/{application_id}/messages", status_code=201)
async def send(
    application_id: str, body: SendIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, _, _ = await authz.load_application(ctx, application_id, Action.MESSAGE_SEND)
    msgs = await messaging.message_candidate(
        ctx,
        app,
        body.kind,
        channels=tuple(body.channels),
        allow_fallback=False,
        require_contact=True,
        template_id=body.template_id,
        body=body.body,
        subject=body.subject,
    )
    if not msgs:
        raise ProblemError(
            422, "validation-error", "no contact for the chosen channels or no template"
        )
    return {"items": [msg_view(m) for m in msgs]}


@router.post("/applications/{application_id}/messages/draft")
async def draft(
    application_id: str, body: DraftIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    app, _, _ = await authz.load_application(ctx, application_id, Action.MESSAGE_SEND)
    return await messaging.draft_message(
        ctx,
        app,
        kind=body.kind,
        notes=body.notes,
        candidate_message=body.candidate_message,
        tone=body.tone,
        locale=body.locale,
    )


@router.get("/applications/{application_id}/messages")
async def list_messages(
    application_id: str, ctx: Annotated[Ctx, Depends(reader)]
) -> dict[str, Any]:
    app, _, _ = await authz.load_application(ctx, application_id, Action.MESSAGE_SEND)
    rows = (
        await ctx.session.scalars(
            select(CandidateMessage)
            .where(CandidateMessage.application_id == app.id)
            .order_by(CandidateMessage.created_at.desc())
        )
    ).all()
    return {"items": [msg_view(m) for m in rows]}


@router.post("/messages/preview")
async def preview(body: PreviewIn, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    text, subject = body.body, body.subject
    if body.template_id:
        tpl = await ctx.session.get(MessageTemplate, body.template_id)
        if tpl is None:
            raise not_found("template")
        text, subject = tpl.body, tpl.subject
    if not text:
        raise ProblemError(422, "validation-error", "body or template_id is required")
    return await messaging.preview(
        ctx, body=text, subject=subject, channel=body.channel, application_id=body.application_id
    )


@router.delete("/messages/{message_id}")
async def cancel(message_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    msg = await ctx.session.get(CandidateMessage, message_id)
    if msg is None:
        raise not_found("message")
    await authz.load_application(ctx, msg.application_id, Action.MESSAGE_SEND)
    return msg_view(await messaging.cancel(ctx, msg))


@router.get("/message-templates")
async def templates(
    ctx: Annotated[Ctx, Depends(reader)], kind: str | None = None, channel: str | None = None
) -> dict[str, Any]:
    stmt = select(MessageTemplate).where(
        (MessageTemplate.scope == "org") | (MessageTemplate.owner_id == ctx.principal.sub)
    )
    if kind:
        stmt = stmt.where(MessageTemplate.kind == kind)
    if channel:
        stmt = stmt.where(MessageTemplate.channel == channel)
    rows = (
        await ctx.session.scalars(stmt.order_by(MessageTemplate.kind, MessageTemplate.channel))
    ).all()
    return {"items": [tpl_view(t) for t in rows]}


@router.post("/message-templates", status_code=201)
async def create_template(body: TemplateIn, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    if body.scope == "org" and authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise forbidden("organisation templates are managed by admins")
    if body.channel == "sms":
        try:
            check_sms_template(body.body)
        except TemplateError as exc:
            raise ProblemError(422, "validation-error", str(exc)) from exc
    row = MessageTemplate(
        id=new_id("mt"),
        tenant_id=ctx.tenant,
        owner_id=ctx.principal.sub if body.scope == "personal" else None,
        **body.model_dump(),
    )
    ctx.session.add(row)
    return tpl_view(row)


@router.patch("/message-templates/{template_id}")
async def update_template(
    template_id: str, body: TemplateIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    row = await ctx.session.get(MessageTemplate, template_id)
    if row is None:
        raise not_found("template")
    if row.owner_id != ctx.principal.sub and authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise forbidden()
    if body.channel == "sms":
        try:
            check_sms_template(body.body)
        except TemplateError as exc:
            raise ProblemError(422, "validation-error", str(exc)) from exc
    for key, value in body.model_dump(exclude={"scope"}).items():
        setattr(row, key, value)
    row.bump()
    return tpl_view(row)


@router.delete("/message-templates/{template_id}", status_code=204)
async def delete_template(template_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> Response:
    row = await ctx.session.get(MessageTemplate, template_id)
    if row is None:
        raise not_found("template")
    if row.owner_id != ctx.principal.sub and authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise forbidden()
    row.active = False
    return Response(status_code=204)
