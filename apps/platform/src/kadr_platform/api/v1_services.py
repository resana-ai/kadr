from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import select

from kadr_common.ids import new_id
from kadr_platform.deps import (
    Authed,
    Caller,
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
from kadr_platform.errors import ProblemError, forbidden, invalid
from kadr_platform.models import MarketApplication, MarketJob, Message, StoredFile
from kadr_platform.providers.embeddings import EmbeddingUnavailableError
from kadr_platform.services import ai, billing, comms, documents, files

router = APIRouter(prefix="/platform/v1", tags=["services"])


def localized(value: str | dict[str, str] | None, locale: str) -> str:
    if isinstance(value, dict):
        return value.get(locale) or next(iter(value.values()), "")
    return value or ""


class UsageIn(BaseModel):
    product: str | None = None
    unit: str = Field(validation_alias=AliasChoices("unit", "metric", "meter"))
    quantity: int = Field(default=1, ge=1, le=1_000_000)
    org_id: str | None = Field(default=None, validation_alias=AliasChoices("org_id", "tenant"))


class Recipient(BaseModel):
    user_id: str | None = None
    phone: str | None = None
    email: str | None = None
    locale: str = "fa"


class NotifyIn(BaseModel):
    product: str | None = None
    user_ids: list[str] = Field(default_factory=list, max_length=500)
    kind: str | None = Field(default=None, max_length=60)
    title: str | dict[str, str] | None = None
    body: str | dict[str, str] | None = None
    link: str | None = Field(default=None, max_length=1000)
    recipient: Recipient | None = None
    template: str | None = Field(default=None, max_length=120)
    data: dict[str, Any] = Field(default_factory=dict)
    channels: list[str] = Field(default_factory=list)
    org_id: str | None = None

    def targets(self) -> list[str]:
        if self.user_ids:
            return self.user_ids
        if self.recipient and self.recipient.user_id:
            return [self.recipient.user_id]
        return []

    def resolved_kind(self) -> str:
        return (self.kind or self.template or "notice")[:60]

    def resolved_title(self) -> str | dict[str, str]:
        if self.title:
            return self.title
        for key in ("title", "subject", "heading"):
            if isinstance(self.data.get(key), str | dict):
                found: str | dict[str, str] = self.data[key]
                return found
        name = (self.template or "notice").rsplit(".", 1)[-1].replace("_", " ").strip()
        return name[:1].upper() + name[1:] if name else "Notice"

    def resolved_body(self) -> str | dict[str, str] | None:
        if self.body:
            return self.body
        for key in ("message", "body", "text", "summary"):
            value = self.data.get(key)
            if isinstance(value, str | dict):
                found: str | dict[str, str] = value
                return found
        return None

    def resolved_link(self) -> str | None:
        link = self.link or self.data.get("link")
        return str(link)[:1000] if link else None


class ReadIn(BaseModel):
    ids: list[str] | None = None


class MessageIn(BaseModel):
    product: str | None = None
    channel: str = "email"
    to: str = Field(validation_alias=AliasChoices("to", "chat_id"))
    subject: str | None = None
    body: str = Field(validation_alias=AliasChoices("body", "text"))
    org_id: str | None = None
    html: str | None = None
    locale: str = "en"
    recipient_name: str | None = None
    reply_ref: str | None = None
    transactional: bool = True
    retain_recipient: bool = True


class InboundIn(BaseModel):
    product: str | None = None
    ref: str


class FileIn(BaseModel):
    name: str = Field(validation_alias=AliasChoices("name", "filename", "file_name"))
    content_type: str
    size: int
    product: str | None = None
    purpose: str | None = None
    org_id: str | None = None


class ParseIn(BaseModel):
    file_id: str
    retain: bool = True
    kind: str = "resume"
    locale: str = "en"


class RenderIn(BaseModel):
    html: str | None = None
    title: str | None = Field(default=None, validation_alias=AliasChoices("title", "file_name"))
    format: str = "pdf"
    template: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    locale: str = "fa"

    def resolved_title(self) -> str:
        return (self.title or self.template or "document")[:120]


class CompletionIn(BaseModel):
    prompt_id: str
    input: dict[str, Any] = Field(default_factory=dict)
    locale: str = "en"
    response_format: str = "json"


class PromptIn(BaseModel):
    title: str
    system: str
    user: str
    output_schema: dict[str, Any]
    params: dict[str, Any] = Field(default_factory=dict)


class EmbeddingsIn(BaseModel):
    input: list[str] = Field(min_length=1, max_length=128)


class MatchIn(BaseModel):
    criteria: list[dict[str, Any]]
    text: str


@router.get("/capabilities")
async def capabilities(who: Authed, rt: Rt) -> dict[str, Any]:
    return {
        "channels": {"email": rt.mailer.configured, "sms": rt.sms is not None},
        "ai": rt.llm.configured,
        "embeddings": rt.embedder is not None,
        "payments": rt.payments is not None,
        "malware_scan": rt.scanner is not None,
        "ocr": documents.ocr_available(rt),
        "storage": rt.storage.name,
    }


@router.get("/entitlements")
async def entitlements(
    who: Authed,
    session: Db,
    org: OrgHeader = None,
    product: str | None = None,
    org_id: str | None = None,
    tenant: str | None = None,
) -> dict[str, Any]:
    scoped = await org_scope(session, who, pick_org(org, org_id, tenant))
    resolved = await billing.resolve_product(session, product, who.product)
    result = await billing.entitlements(session, scoped, resolved)
    result["features"] = sorted(k for k, v in result["limits"].items() if v is None or v > 0)
    return result


@router.post("/usage", status_code=202)
async def usage(
    body: UsageIn, who: ServiceCaller, session: Db, org: OrgHeader = None, key: IdemHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, pick_org(org, body.org_id))
    accepted = await billing.record_usage(
        session,
        org_id=org_id,
        product=who.product or "",
        unit=body.unit,
        quantity=body.quantity,
        key=key,
    )
    return {"accepted": True, "replayed": not accepted}


@router.get("/plans")
async def plans(session: Db, product: str | None = None) -> dict[str, Any]:
    product = await billing.resolve_product(session, product)
    return {
        "items": [
            {
                "id": p.id,
                "plan": p.id.removeprefix(f"{product}-"),
                "name": {"fa": p.name_fa, "en": p.name_en},
                "price_month_irr": p.price_month_irr,
                "price_year_irr": p.price_year_irr,
                "limits": p.limits,
                "default": p.is_default,
            }
            for p in await billing.plans(session, product)
        ]
    }


@router.post("/notifications", status_code=202)
async def notify(
    body: NotifyIn, who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    candidate = pick_org(org, body.org_id)
    org_id = await org_scope(session, who, candidate) if candidate else None
    targets = body.targets()
    count = 0
    if targets:
        count = await comms.notify_users(
            session,
            rt,
            org_id=org_id,
            product=who.product or "",
            user_ids=targets,
            kind=body.resolved_kind(),
            title=body.resolved_title(),
            body=body.resolved_body(),
            link=body.resolved_link(),
        )
    elif body.recipient and (body.recipient.email or body.recipient.phone):
        locale = body.recipient.locale if body.recipient.locale in ("fa", "en") else "fa"
        subject = localized(body.resolved_title(), locale)
        content = localized(body.resolved_body(), locale) or subject
        link = body.resolved_link()
        await comms.enqueue(
            session,
            product=who.product or "",
            channel="email" if body.recipient.email else "sms",
            to=body.recipient.email or body.recipient.phone or "",
            subject=subject,
            body=f"{content}\n{link}" if link else content,
            html=None,
            org_id=org_id,
            locale=locale,
            recipient_name=None,
            reply_ref=None,
            transactional=True,
            retain_recipient=False,
            idempotency_key=None,
        )
        count = 1
    return {"accepted": count, "id": new_id("ntf")}


@router.get("/notifications")
async def my_notifications(
    who: UserCaller,
    session: Db,
    org: OrgHeader,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    product: str | None = None,
) -> dict[str, Any]:
    items, unread = await comms.list_notifications(
        session, user_id=who.me.id, org_id=org, limit=limit, product=product
    )
    return {
        "items": [
            {
                "id": n.id,
                "org_id": n.org_id,
                "product": n.product,
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": n.link,
                "created_at": n.created_at.isoformat(),
                "read": n.read_at is not None,
            }
            for n in items
        ],
        "unread": unread,
    }


@router.post("/notifications/read", status_code=204)
async def read_notifications(who: UserCaller, session: Db, body: ReadIn | None = None) -> Response:
    await comms.mark_read(session, user_id=who.me.id, ids=body.ids if body else None)
    return Response(status_code=204)


@router.post("/messages", status_code=202)
async def send_message(
    body: MessageIn, who: ServiceCaller, session: Db, org: OrgHeader = None, key: IdemHeader = None
) -> dict[str, Any]:
    candidate = pick_org(org, body.org_id)
    org_id = await org_scope(session, who, candidate) if candidate else None
    message = await comms.enqueue(
        session,
        product=who.product or "",
        channel=body.channel,
        to=body.to,
        subject=body.subject,
        body=body.body,
        html=body.html,
        org_id=org_id,
        locale=body.locale,
        recipient_name=body.recipient_name,
        reply_ref=body.reply_ref,
        transactional=body.transactional,
        retain_recipient=body.retain_recipient,
        idempotency_key=f"{who.product}:{key}" if key else None,
    )
    return comms.message_view(message)


@router.get("/messages/{message_id}")
async def message_status(message_id: str, who: ServiceCaller, session: Db) -> dict[str, Any]:
    message = await session.get(Message, message_id)
    if message is None or message.product != who.product:
        raise ProblemError(404, "not_found", "message not found")
    return {**comms.message_view(message), "attempts": message.attempts, "error": message.error}


@router.post("/inbound-addresses")
async def inbound(
    body: InboundIn, who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, str]:
    org_id = await org_scope(session, who, org)
    return await comms.inbound_address(
        session, rt, org_id=org_id, product=who.product or "", ref=body.ref
    )


@router.post("/files", status_code=201)
async def create_file(
    body: FileIn, who: Authed, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    candidate = pick_org(org, body.org_id)
    org_id = await org_scope(session, who, candidate) if candidate else None
    stored, url = await files.create_upload(
        session,
        rt,
        org_id=org_id,
        product=who.product_or_platform,
        name=body.name,
        content_type=body.content_type,
        size=body.size,
        owner_user_id=who.user.id if who.user else None,
    )
    return {
        "file_id": stored.id,
        "upload_url": url,
        "method": "PUT",
        "expires_at": stored.upload_expires_at.isoformat(),
        "part_size": rt.settings.max_upload_bytes,
        "max_bytes": rt.settings.max_upload_bytes,
    }


@router.put("/files/{file_id}/content", status_code=204)
async def upload(
    file_id: str, request: Request, session: Db, rt: Rt, exp: str = "", sig: str = ""
) -> Response:
    if not files.check_signature(file_id, action="put", exp=exp, sig=sig):
        raise ProblemError(403, "invalid_signature", "the upload link is invalid or expired")
    stored = await session.get(StoredFile, file_id, with_for_update=True)
    if stored is None:
        raise ProblemError(404, "not_found", "file not found")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > rt.settings.max_upload_bytes:
            raise ProblemError(
                413, "too_large", "the file is too large", max_bytes=rt.settings.max_upload_bytes
            )
    await files.receive_content(session, rt, stored, bytes(data))
    return Response(status_code=204)


@router.get("/files/{file_id}/content")
async def download(
    file_id: str, session: Db, rt: Rt, exp: str = "", sig: str = "", dl: str = ""
) -> Response:
    if not files.check_signature(file_id, action="get", exp=exp, sig=sig):
        raise ProblemError(403, "invalid_signature", "the download link is invalid or expired")
    stored = await files.load(session, file_id)
    data = await files.read(rt, stored)
    disposition = (
        "attachment"
        if dl
        or stored.content_type not in ("application/pdf", "image/png", "image/jpeg", "image/webp")
        else "inline"
    )
    return Response(
        data,
        media_type=stored.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(stored.name)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


async def _file_for(session: Db, who: Caller, file_id: str) -> StoredFile:
    stored = await files.load(session, file_id)
    if who.user is not None and stored.owner_user_id == who.me.id:
        return stored
    if stored.org_id is not None:
        await org_scope(session, who, stored.org_id)
        return stored
    if who.kind == "service":
        if stored.product == who.product:
            return stored
        linked = await session.scalar(
            select(MarketApplication.id)
            .join(MarketJob, MarketJob.id == MarketApplication.job_id)
            .where(MarketApplication.file_id == file_id, MarketJob.product == who.product)
            .limit(1)
        )
        if linked is not None:
            return stored
    raise forbidden("you cannot access this file")


@router.get("/files/{file_id}")
async def file_info(file_id: str, who: Authed, session: Db) -> dict[str, Any]:
    return files.info(await _file_for(session, who, file_id))


@router.get("/files/{file_id}/url")
async def file_url(
    file_id: str,
    who: Authed,
    session: Db,
    rt: Rt,
    ttl: Annotated[int, Query(ge=30, le=86400)] = 300,
    download: bool = False,
) -> dict[str, Any]:
    stored = await _file_for(session, who, file_id)
    return {"url": files.signed_url(rt, stored.id, ttl, download=download), "ttl": ttl}


@router.delete("/files/{file_id}", status_code=204)
async def delete_file(file_id: str, who: Authed, session: Db, rt: Rt) -> Response:
    stored = await _file_for(session, who, file_id)
    await files.delete(session, rt, stored)
    return Response(status_code=204)


@router.post("/documents/parse")
async def parse(body: ParseIn, who: Authed, session: Db, rt: Rt) -> dict[str, Any]:
    stored = await _file_for(session, who, body.file_id)
    result = await documents.parse(
        session, rt, stored, product=who.product_or_platform, locale=body.locale
    )
    if not body.retain:
        await files.delete(session, rt, stored)
    return result


@router.post("/documents/render")
async def render(
    body: RenderIn, who: Authed, session: Db, rt: Rt, org: OrgHeader = None, key: IdemHeader = None
) -> JSONResponse:
    org_id = await org_scope(session, who, org) if org else None
    if body.format != "pdf":
        raise invalid("only pdf rendering is supported", field="format")

    async def compute() -> dict[str, Any]:
        return await documents.render(
            session,
            rt,
            html=body.html
            or documents.html_from_data(body.resolved_title(), body.data, body.locale),
            title=body.resolved_title(),
            org_id=org_id,
            product=who.product_or_platform,
        )

    return await idempotent(
        session, scope=f"render:{who.product}:{org_id}", key=key, status_code=200, compute=compute
    )


@router.put("/ai/prompts/{prompt_id:path}")
async def register_prompt(
    prompt_id: str, body: PromptIn, who: ServiceCaller, session: Db
) -> dict[str, Any]:
    version = await ai.register_prompt(
        session,
        product=who.product or "",
        prompt_id=prompt_id,
        spec=body.model_dump(),
        registered_by=who.client_id,
    )
    return {"prompt_id": version.prompt_id, "version": version.version, "digest": version.digest}


@router.post("/ai/chat/completions")
async def completions(
    body: CompletionIn, who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org) if org else None
    product = who.product or ""
    if not body.prompt_id.startswith(f"prompts/{product}/"):
        raise forbidden("a product can only run its own prompts")
    return await ai.run_prompt(
        session,
        rt,
        prompt_id=body.prompt_id,
        payload=body.input,
        product=product,
        org_id=org_id,
        locale=body.locale,
    )


@router.post("/ai/embeddings")
async def embeddings(body: EmbeddingsIn, who: ServiceCaller, rt: Rt) -> dict[str, Any]:
    if rt.embedder is None:
        raise ProblemError(503, "ai_unavailable", "no embedding model is configured")
    try:
        model, vectors = await rt.embedder.embed(body.input)
    except EmbeddingUnavailableError as exc:
        raise ProblemError(503, "ai_unavailable", "the embedding service is not available") from exc
    return {"model": model, "data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}


@router.post("/match/score")
async def match(body: MatchIn, who: ServiceCaller, rt: Rt) -> dict[str, Any]:
    return await ai.match_score(rt, criteria=body.criteria, text=body.text)
