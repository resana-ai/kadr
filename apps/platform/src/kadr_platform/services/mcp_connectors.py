import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit
from kadr_platform.crypto import CryptoError, seal, unseal
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import McpConnector, Membership, Product, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import webhooks

log = structlog.get_logger(__name__)

ADMIN_ROLES = ("owner", "admin")
PROTOCOL = "2025-06-18"
SLUG = re.compile(r"^[a-z][a-z0-9-]{1,23}$")
TOOL_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
HEADER = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,79}$")
RESERVED = frozenset({"resana", "core", "platform", "mcp", "copilot", "integrations"})
FORBIDDEN_HEADERS = frozenset(
    {"host", "content-length", "content-type", "accept", "cookie", "mcp-session-id"}
)
TRUST = ("ask", "reads", "trusted")
MAX_CONNECTORS = 10
MAX_TOOLS = 40
DESCRIPTION_LIMIT = 300
SCHEMA_LIMIT = 4000
RESPONSE_LIMIT = 1_000_000
STALE = timedelta(minutes=15)
TIMEOUT = 30.0
PURPOSE = "mcp-connector"


def _now() -> datetime:
    return datetime.now(UTC)


def view(row: McpConnector) -> dict[str, Any]:
    return {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "url": row.url,
        "header_name": row.header_name,
        "has_secret": bool(row.secret),
        "trust": row.trust,
        "enabled": bool(row.enabled),
        "tools": [
            {
                "name": str(tool.get("name")),
                "description": str(tool.get("description") or ""),
                "class": str(tool.get("class") or "outward"),
            }
            for tool in row.tools or []
        ],
        "refreshed_at": row.refreshed_at.isoformat() if row.refreshed_at else None,
        "last_error": row.last_error,
    }


async def _admin(session: AsyncSession, org_id: str, user: User) -> None:
    role = await session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user.id)
    )
    if role is None:
        raise not_found("organization")
    if role not in ADMIN_ROLES:
        raise forbidden("only owners and admins connect outside tools")


async def listing(session: AsyncSession, org_id: str) -> list[McpConnector]:
    return list(
        (
            await session.scalars(
                select(McpConnector)
                .where(McpConnector.org_id == org_id)
                .order_by(McpConnector.created_at)
            )
        ).all()
    )


async def active(session: AsyncSession, org_id: str) -> list[McpConnector]:
    return [row for row in await listing(session, org_id) if row.enabled]


async def find(session: AsyncSession, org_id: str, slug: str) -> McpConnector | None:
    row: McpConnector | None = await session.scalar(
        select(McpConnector).where(McpConnector.org_id == org_id, McpConnector.slug == slug)
    )
    return row


async def _url(rt: Runtime, raw: Any) -> str:
    url = str(raw or "").strip()
    parts = urlsplit(url)
    allow_private = rt.settings.webhook_allow_private
    if parts.scheme not in ("https", "http") or not parts.hostname or len(url) > 500:
        raise invalid("the address must be an absolute https URL", field="url")
    if parts.scheme == "http" and not allow_private:
        raise invalid("the address must use https", field="url")
    if parts.username or parts.password or parts.fragment:
        raise invalid("put the secret in the header field, not in the address", field="url")
    try:
        await webhooks._public_address(parts.hostname, allow_private)
    except ProblemError as exc:
        raise invalid("the address must point to a public server", field="url") from exc
    return url


def _header(raw: Any) -> str | None:
    name = str(raw or "").strip()
    if not name:
        return None
    if not HEADER.match(name) or name.lower() in FORBIDDEN_HEADERS:
        raise invalid("that header cannot be used for the secret", field="header_name")
    return name


def _trust(raw: Any) -> str:
    trust = str(raw or "reads")
    if trust not in TRUST:
        raise invalid(f"trust is one of {', '.join(TRUST)}", field="trust")
    return trust


def _name(raw: Any) -> str:
    name = " ".join(str(raw or "").split())
    if not 2 <= len(name) <= 120:
        raise invalid("name is 2 to 120 characters", field="name")
    return name


async def create(
    session: AsyncSession, rt: Runtime, *, org_id: str, user: User, values: dict[str, Any]
) -> McpConnector:
    await _admin(session, org_id, user)
    slug = str(values.get("slug") or "").strip().lower()
    if not SLUG.match(slug):
        raise invalid(
            "slug is 2 to 24 lowercase letters, digits and dashes, starting with a letter",
            field="slug",
        )
    if slug in RESERVED or await session.get(Product, slug) is not None:
        raise ProblemError(409, "conflict", f"{slug} is already the name of a product")
    if await find(session, org_id, slug) is not None:
        raise ProblemError(409, "conflict", f"a connector named {slug} already exists")
    count = await session.scalar(
        select(func.count()).select_from(McpConnector).where(McpConnector.org_id == org_id)
    )
    if int(count or 0) >= MAX_CONNECTORS:
        raise ProblemError(
            409, "limit_reached", f"a company connects at most {MAX_CONNECTORS} servers"
        )
    header = _header(values.get("header_name"))
    secret = str(values.get("secret") or "").strip()
    if secret and len(secret) > 4000:
        raise invalid("the secret is too long", field="secret")
    now = _now()
    row = McpConnector(
        id=new_id("mcc"),
        org_id=org_id,
        slug=slug,
        name=_name(values.get("name")),
        url=await _url(rt, values.get("url")),
        header_name=header or ("Authorization" if secret else None),
        secret=None,
        trust=_trust(values.get("trust")),
        enabled=bool(values.get("enabled", True)),
        tools=[],
        created_by=user.id,
        created_at=now,
        updated_at=now,
    )
    if secret:
        row.secret = seal(secret, purpose=PURPOSE, context=row.id)
    session.add(row)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.connector_created",
        subject=row.id,
        meta={"slug": slug, "host": urlsplit(row.url).hostname, "trust": row.trust},
    )
    await session.flush()
    return row


async def update(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str,
    user: User,
    slug: str,
    values: dict[str, Any],
) -> McpConnector:
    await _admin(session, org_id, user)
    row = await find(session, org_id, slug)
    if row is None:
        raise not_found("connector")
    if values.get("name") is not None:
        row.name = _name(values["name"])
    if values.get("url") is not None:
        url = await _url(rt, values["url"])
        if url != row.url:
            row.url = url
            row.tools = []
            row.refreshed_at = None
    if values.get("trust") is not None:
        row.trust = _trust(values["trust"])
    if values.get("enabled") is not None:
        row.enabled = bool(values["enabled"])
    if "header_name" in values and values["header_name"] is not None:
        row.header_name = _header(values["header_name"])
    if values.get("secret") is not None:
        secret = str(values["secret"]).strip()
        if len(secret) > 4000:
            raise invalid("the secret is too long", field="secret")
        row.secret = seal(secret, purpose=PURPOSE, context=row.id) if secret else None
        if secret and not row.header_name:
            row.header_name = "Authorization"
    row.updated_at = _now()
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.connector_updated",
        subject=row.id,
        meta={
            "slug": slug,
            "fields": sorted(k for k, v in values.items() if v is not None and k != "secret"),
            "secret_changed": values.get("secret") is not None,
        },
    )
    await session.flush()
    return row


async def delete(session: AsyncSession, *, org_id: str, user: User, slug: str) -> None:
    await _admin(session, org_id, user)
    row = await find(session, org_id, slug)
    if row is None:
        raise not_found("connector")
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.connector_deleted",
        subject=row.id,
        meta={"slug": slug},
    )
    await session.delete(row)
    await session.flush()


def _headers(row: McpConnector) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": PROTOCOL,
        "User-Agent": "resana-core/1.0",
    }
    if row.header_name and row.secret:
        try:
            secret = unseal(row.secret, purpose=PURPOSE, context=row.id)
        except CryptoError as exc:
            raise ProblemError(
                502, "connector_error", "the connector's secret cannot be read; save it again"
            ) from exc
        if row.header_name.lower() == "authorization" and " " not in secret:
            secret = f"Bearer {secret}"
        headers[row.header_name] = secret
    return headers


def _decode(kind: str, text: str) -> dict[str, Any]:
    if "text/event-stream" in kind:
        found: dict[str, Any] | None = None
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    payload = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if isinstance(payload, dict) and ("result" in payload or "error" in payload):
                    found = payload
        if found is None:
            raise ProblemError(502, "connector_error", "the server sent no answer")
        return found
    try:
        body = json.loads(text)
    except ValueError as exc:
        raise ProblemError(502, "connector_error", "the server did not answer with JSON") from exc
    if not isinstance(body, dict):
        raise ProblemError(502, "connector_error", "the server did not answer with an object")
    return body


async def _post(
    rt: Runtime, row: McpConnector, headers: dict[str, str], message: dict[str, Any]
) -> tuple[httpx.Headers, str]:
    host = urlsplit(row.url).hostname or ""
    try:
        await webhooks._public_address(host, rt.settings.webhook_allow_private)
    except ProblemError as exc:
        raise ProblemError(
            502, "connector_error", "the address no longer points to a public server"
        ) from exc
    try:
        async with rt.http.stream(
            "POST",
            row.url,
            json=message,
            headers=headers,
            timeout=TIMEOUT,
            follow_redirects=False,
        ) as response:
            if response.status_code >= 400:
                raise ProblemError(
                    502, "connector_error", f"the server answered {response.status_code}"
                )
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > RESPONSE_LIMIT:
                    raise ProblemError(502, "connector_error", "the server's answer is too large")
                chunks.append(chunk)
            text = b"".join(chunks).decode("utf-8", errors="replace")
            return response.headers, text
    except httpx.HTTPError as exc:
        raise ProblemError(502, "connector_error", "the server did not answer") from exc


async def rpc(
    rt: Runtime, row: McpConnector, method: str, params: dict[str, Any]
) -> dict[str, Any]:
    headers = _headers(row)
    opened, text = await _post(
        rt,
        row,
        headers,
        {
            "jsonrpc": "2.0",
            "id": new_id("rpc"),
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "resana-core", "version": "1.0"},
            },
        },
    )
    hello = _decode(opened.get("content-type", ""), text)
    if "error" in hello:
        detail = str((hello["error"] or {}).get("message") or "refused")
        raise ProblemError(
            502, "connector_error", f"the server refused the session: {detail}"[:300]
        )
    session_id = opened.get("mcp-session-id")
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    try:
        await _post(rt, row, headers, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    except ProblemError:
        log.info("mcp_connector.initialized_ignored", connector=row.slug)
    answered, text = await _post(
        rt,
        row,
        headers,
        {"jsonrpc": "2.0", "id": new_id("rpc"), "method": method, "params": params},
    )
    body = _decode(answered.get("content-type", ""), text)
    if "error" in body:
        detail = str((body["error"] or {}).get("message") or "tool error")
        raise ProblemError(502, "tool_error", detail[:300])
    result = body.get("result")
    return result if isinstance(result, dict) else {}


def _tool(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    name = str(item.get("name") or "")
    if not TOOL_NAME.match(name):
        return None
    schema = item.get("inputSchema")
    if not isinstance(schema, dict) or len(json.dumps(schema)) > SCHEMA_LIMIT:
        schema = {"type": "object"}
    annotations = item.get("annotations")
    hints: dict[str, Any] = annotations if isinstance(annotations, dict) else {}
    return {
        "name": name,
        "description": " ".join(str(item.get("description") or "").split())[:DESCRIPTION_LIMIT],
        "inputSchema": schema,
        "class": "read" if hints.get("readOnlyHint") is True else "outward",
    }


async def refresh(session: AsyncSession, rt: Runtime, row: McpConnector) -> McpConnector:
    try:
        listed = await rpc(rt, row, "tools/list", {})
    except ProblemError as exc:
        row.last_error = exc.detail[:300]
        row.refreshed_at = _now()
        await session.flush()
        log.warning("mcp_connector.refresh_failed", connector=row.slug, error=exc.detail)
        return row
    tools = [tool for tool in (_tool(item) for item in listed.get("tools") or []) if tool]
    row.tools = tools[:MAX_TOOLS]
    row.last_error = None
    row.refreshed_at = _now()
    await session.flush()
    return row


async def fresh(session: AsyncSession, rt: Runtime, row: McpConnector) -> McpConnector:
    if row.refreshed_at is None or _now() - row.refreshed_at > STALE:
        return await refresh(session, rt, row)
    return row


def tool_class(row: McpConnector, name: str) -> str | None:
    for tool in row.tools or []:
        if tool.get("name") == name:
            return str(tool.get("class") or "outward")
    return None


def needs_approval(row: McpConnector, cls: str, autonomy: str | None) -> bool:
    if row.trust == "ask":
        return True
    if cls == "read":
        return False
    if row.trust == "trusted":
        return autonomy != "trusted"
    return True
