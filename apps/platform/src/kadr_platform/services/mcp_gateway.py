import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit
from kadr_platform.errors import ProblemError
from kadr_platform.integrations import hub
from kadr_platform.models import McpConnector, Product, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import agents, mcp_connectors, skills, team
from kadr_platform.services.orgs import role_of

log = structlog.get_logger(__name__)

AGENT_CLIENT = "resana-copilot"
AGENT_TOKEN_TTL = 300
CATALOG_TTL = 300
RESULT_LIMIT = 6000
FOR_PEOPLE = ("requires_human", "queued_for_review", "needs_review", "awaiting_review")
_catalogs: dict[str, tuple[float, list[dict[str, Any]]]] = {}


@dataclass(frozen=True)
class Tool:
    name: str
    product: str
    tool: str
    description: str
    input_schema: dict[str, Any]
    cls: str

    def view(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "product": self.product,
            "description": self.description,
            "class": self.cls,
            "inputSchema": self.input_schema,
        }


LOCAL = "resana"
LOCAL_TOOLS = (
    Tool(
        name="resana.list_export_datasets",
        product=LOCAL,
        tool="list_export_datasets",
        description=(
            "List what this person can export as a file from Resana and every connected "
            "product: dataset ids, titles and the filters each one takes."
        ),
        input_schema={"type": "object", "properties": {}},
        cls="read",
    ),
    Tool(
        name="resana.get_insights",
        product=LOCAL,
        tool="get_insights",
        description=(
            "How hiring is going across the company's products: totals for the last 7, 30 or "
            "90 days with the change from the period before (applications, interviews, offers, "
            "hires, onboardings, referrals, jobs published), the funnel between them, a "
            "breakdown by product and Resana Copilot's own activity."
        ),
        input_schema={
            "type": "object",
            "properties": {"days": {"type": "integer", "enum": [7, 30, 90]}},
        },
        cls="read",
    ),
    Tool(
        name="resana.export_data",
        product=LOCAL,
        tool="export_data",
        description=(
            "Export a dataset (an id from resana.list_export_datasets, such as kadr.list_jobs) "
            "to an Excel, CSV, PDF or JSON file for the person, with Persian or English "
            "headers and Jalali or Gregorian dates. Returns a download link valid for 15 "
            "minutes; the file stays on the Exports page for 7 days."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "description": "Dataset id, e.g. kadr.list_jobs"},
                "format": {"type": "string", "enum": ["xlsx", "csv", "pdf", "json"]},
                "filters": {
                    "type": "object",
                    "description": 'The dataset\'s own filters, e.g. {"status": "open"}',
                },
                "language": {"type": "string", "enum": ["fa", "en"]},
                "calendar": {"type": "string", "enum": ["jalali", "gregorian"]},
            },
            "required": ["dataset"],
        },
        cls="write",
    ),
)


USE_SKILL = "resana.use_skill"
DELEGATE = "resana.delegate"


def clear_cache() -> None:
    _catalogs.clear()


async def team_tools(session: AsyncSession, org_id: str) -> list[Tool]:
    tools: list[Tool] = []
    playbooks = await skills.enabled(session, org_id)
    if playbooks:
        tools.append(
            Tool(
                name=USE_SKILL,
                product=LOCAL,
                tool="use_skill",
                description=(
                    "Load one of the company's skills: a playbook with the steps, the tools "
                    "and the rules for a kind of work. Load it before doing that work. "
                    "Skills: " + "; ".join(f"{s.slug} ({s.name})" for s in playbooks)
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "skill": {"type": "string", "enum": [s.slug for s in playbooks]}
                    },
                    "required": ["skill"],
                },
                cls="read",
            )
        )
    specialists = await team.enabled(session, org_id)
    if specialists:
        tools.append(
            Tool(
                name=DELEGATE,
                product=LOCAL,
                tool="delegate",
                description=(
                    "Hand a self-contained task to a specialist agent that has its own tools "
                    "and reports back. The specialist does not see this conversation, so put "
                    "everything it needs in the task. Specialists: "
                    + "; ".join(f"{a.slug} ({a.name})" for a in specialists)
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "agent": {"type": "string", "enum": [a.slug for a in specialists]},
                        "task": {"type": "string", "description": "What to do, with every detail"},
                    },
                    "required": ["agent", "task"],
                },
                cls="read",
            )
        )
    return tools


async def connector_tools(
    session: AsyncSession, rt: Runtime, org_id: str, rules: dict[str, str]
) -> list[Tool]:
    tools: list[Tool] = []
    for row in await mcp_connectors.active(session, org_id):
        row = await mcp_connectors.fresh(session, rt, row)
        for item in row.tools or []:
            name = f"{row.slug}.{item.get('name')}"
            rule = rules.get(name)
            if rule == "off":
                continue
            cls = str(item.get("class") or "outward")
            if cls == "read" and (rule == "ask" or row.trust == "ask"):
                cls = "outward"
            schema = item.get("inputSchema")
            about = f"[{row.name}, outside Resana] {item.get('description') or ''}"
            tools.append(
                Tool(
                    name=name,
                    product=row.slug,
                    tool=str(item.get("name")),
                    description=about[:600],
                    input_schema=dict(schema) if isinstance(schema, dict) else {"type": "object"},
                    cls=cls,
                )
            )
    return tools


async def hub_tools(
    session: AsyncSession, org_id: str, user: User, rules: dict[str, str]
) -> list[Tool]:
    tools: list[Tool] = []
    seen: set[str] = set()
    operator = await role_of(session, org_id, user.id) in hub.OPERATORS
    for row in await hub.listing(session, org_id, user_id=user.id):
        if row.kind != hub.KIND or row.status != "active" or row.provider in seen:
            continue
        seen.add(row.provider)
        provider = hub.driver_of(row.provider).provider
        for action in provider.actions:
            name = hub.tool_name(provider.id, action.name)
            rule = rules.get(name)
            if rule == "off" or (action.cls != "read" and not operator):
                continue
            cls = "outward" if rule == "ask" and action.cls in ("read", "write") else action.cls
            tools.append(
                Tool(
                    name=name,
                    product=hub.NAMESPACE,
                    tool=f"{provider.id}_{action.name}",
                    description=f"[{provider.name}, connected service] {action.description}"[:600],
                    input_schema=dict(action.schema or {"type": "object"}),
                    cls=cls,
                )
            )
    return tools


async def agent_token(rt: Runtime, *, product: Product, user: User, org_id: str, agent: str) -> str:
    return await rt.keys.sign(
        {
            "sub": user.id,
            "aud": [product.id, "resana"],
            "azp": AGENT_CLIENT,
            "client_id": AGENT_CLIENT,
            "resana_actor": "agent",
            "agent_id": agent,
            "act": {"sub": agent},
            "product": product.id,
            "scope": " ".join(product.agent_scopes or []),
            "orgs": [org_id],
            "name": user.name,
            "email": user.email,
            "email_verified": user.email_verified_at is not None,
            "jti": new_id("agt"),
        },
        AGENT_TOKEN_TTL,
    )


def _decode(response: httpx.Response) -> dict[str, Any]:
    kind = response.headers.get("content-type", "")
    try:
        if "text/event-stream" in kind:
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    payload = json.loads(line[5:].strip())
                    break
            else:
                raise ProblemError(502, "tool_error", "the product sent an empty event stream")
        else:
            payload = response.json()
    except ValueError as exc:
        raise ProblemError(502, "tool_error", "the product's answer is not JSON") from exc
    if not isinstance(payload, dict):
        raise ProblemError(502, "tool_error", "the product's answer is not a JSON-RPC message")
    return payload


async def _rpc(
    rt: Runtime, base: str, token: str, org_id: str, method: str, params: dict[str, Any]
) -> dict[str, Any]:
    try:
        response = await rt.http.post(
            f"{base.rstrip('/')}/mcp/",
            json={"jsonrpc": "2.0", "id": new_id("rpc"), "method": method, "params": params},
            headers={
                "Authorization": f"Bearer {token}",
                "X-Resana-Org": org_id,
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-06-18",
            },
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise ProblemError(502, "product_unavailable", "the product did not answer") from exc
    if not response.is_success:
        raise ProblemError(
            502, "product_unavailable", f"the product answered {response.status_code}"
        )
    body = _decode(response)
    if "error" in body:
        message = str((body["error"] or {}).get("message") or "tool error")
        raise ProblemError(502, "tool_error", message[:300])
    result: dict[str, Any] = body.get("result") or {}
    return result


async def _products(session: AsyncSession, only: list[str] | None) -> list[Product]:
    rows = (await session.scalars(select(Product).order_by(Product.id))).all()
    return [
        row
        for row in rows
        if (row.gateway or {}).get("base_url") and row.actions and (not only or row.id in only)
    ]


async def catalog(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    agent: str = AGENT_CLIENT,
    only: list[str] | None = None,
) -> list[Tool]:
    tools: list[Tool] = []
    rules = await agents.tool_rules(session, org_id)
    for product in await _products(session, only):
        cached = _catalogs.get(product.id)
        if cached is None or cached[0] < time.monotonic():
            try:
                token = await agent_token(
                    rt, product=product, user=user, org_id=org_id, agent=agent
                )
                listed = await _rpc(
                    rt, str(product.gateway["base_url"]), token, org_id, "tools/list", {}
                )
            except ProblemError as exc:
                log.warning("mcp_gateway.catalog_failed", product=product.id, error=exc.detail)
                continue
            _catalogs[product.id] = (time.monotonic() + CATALOG_TTL, list(listed.get("tools", [])))
        for item in _catalogs[product.id][1]:
            name = str(item.get("name") or "")
            if not name or name not in (product.actions or {}):
                continue
            rule = rules.get(f"{product.id}.{name}")
            if rule == "off":
                continue
            cls = str(product.actions[name])
            if rule == "ask" and cls in ("read", "write"):
                cls = "outward"
            tools.append(
                Tool(
                    name=f"{product.id}.{name}",
                    product=product.id,
                    tool=name,
                    description=str(item.get("description") or "")[:600],
                    input_schema=dict(item.get("inputSchema") or {"type": "object"}),
                    cls=cls,
                )
            )
    tools.extend(await connector_tools(session, rt, org_id, rules))
    tools.extend(await hub_tools(session, org_id, user, rules))
    tools.extend(local for local in LOCAL_TOOLS if rules.get(local.name) != "off")
    tools.extend(
        local for local in await team_tools(session, org_id) if rules.get(local.name) != "off"
    )
    return tools


def _content(result: dict[str, Any]) -> Any:
    if isinstance(result.get("structuredContent"), dict):
        structured = result["structuredContent"]
        return structured.get("result", structured)
    texts = [c.get("text", "") for c in result.get("content") or [] if c.get("type") == "text"]
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except ValueError:
        return joined


def digest(arguments: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(arguments, sort_keys=True).encode()).hexdigest()[:24]


def shorten(data: Any, limit: int = RESULT_LIMIT) -> Any:
    text = json.dumps(data, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return data
    return {"truncated": True, "preview": text[:limit]}


async def call(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    name: str,
    arguments: dict[str, Any],
    summary: str | None,
    agent: str = AGENT_CLIENT,
    reference: str | None = None,
    result_limit: int = RESULT_LIMIT,
) -> dict[str, Any]:
    product_id, _, tool = name.partition(".")
    if product_id == LOCAL:
        return await _local_call(
            session, rt, user=user, org_id=org_id, name=name, arguments=arguments, agent=agent
        )
    if product_id == hub.NAMESPACE:
        return await _hub_call(
            session,
            rt,
            user=user,
            org_id=org_id,
            name=name,
            tool=tool,
            arguments=arguments,
            summary=summary,
            agent=agent,
            reference=reference,
        )
    product = await session.get(Product, product_id)
    if product is None:
        connector = await mcp_connectors.find(session, org_id, product_id)
        if connector is not None and connector.enabled:
            return await _connector_call(
                session,
                rt,
                connector=connector,
                user=user,
                org_id=org_id,
                name=name,
                tool=tool,
                arguments=arguments,
                summary=summary,
                agent=agent,
                reference=reference,
            )
    if product is None or not (product.gateway or {}).get("base_url"):
        raise ProblemError(404, "unknown_tool", f"{name} is not a tool on this platform")
    if tool not in (product.actions or {}):
        raise ProblemError(404, "unknown_tool", f"{name} is not a tool on this platform")
    rule = (await agents.tool_rules(session, org_id)).get(name)
    if rule == "off":
        raise ProblemError(403, "tool_off", f"{name} is turned off for this company's agents")
    cls = str(product.actions[tool])
    decision = agents.apply_rule(
        cls, agents.decide(cls, await agents.org_profile(session, org_id)), rule
    )
    approval = None
    if cls != "critical" and decision == "approval":
        approval = await agents.usable_approval(
            session,
            product=product_id,
            agent=agent,
            action=tool,
            org_id=org_id,
            subject=user.id,
            digest=digest(arguments),
        )
        if approval is None:
            row, _ = await agents.request_approval(
                session,
                product=product_id,
                agent=agent,
                org_id=org_id,
                tenant=org_id,
                subject=user.id,
                action=tool,
                declared_class=cls,
                summary=summary or f"{name} {json.dumps(arguments, ensure_ascii=False)[:300]}",
                payload={"tool": name, "arguments": arguments, "digest": digest(arguments)},
                idempotency_key=f"{agent}:{reference or ''}:{name}:{digest(arguments)}",
            )
            await session.commit()
            return {"status": "pending_approval", "class": cls, "approval_id": row.id}
        await agents.start_executing(session, approval)
        await session.commit()
    token = await agent_token(rt, product=product, user=user, org_id=org_id, agent=agent)
    try:
        result = await _rpc(
            rt,
            str(product.gateway["base_url"]),
            token,
            org_id,
            "tools/call",
            {"name": tool, "arguments": arguments},
        )
    except ProblemError:
        if approval is not None:
            await agents.finish_executing(session, approval, "error")
            await session.commit()
        raise
    data = _content(result)
    status = "error" if result.get("isError") else "ok"
    if isinstance(data, dict):
        if data.get("status") == "pending_approval":
            status = "pending_approval"
        elif data.get("status") in FOR_PEOPLE:
            status = "requires_human"
        elif "error" in data:
            status = "error"
    if cls == "critical" and status == "ok":
        log.error("mcp_gateway.critical_executed", tool=name)
        status = "requires_human"
    if approval is not None:
        await agents.finish_executing(session, approval, "ok" if status == "ok" else status)
    await audit.record(
        session,
        org_id=org_id,
        product=product_id,
        actor={"type": "agent", "id": agent, "on_behalf_of": user.id},
        action=f"mcp.{tool}",
        subject=reference or name,
        meta={"class": cls, "status": status},
    )
    await session.commit()
    return {
        "status": status,
        "class": cls,
        "data": shorten(data, result_limit),
        "approval_id": approval.id if approval is not None else None,
    }


async def _hub_call(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    name: str,
    tool: str,
    arguments: dict[str, Any],
    summary: str | None,
    agent: str,
    reference: str | None,
) -> dict[str, Any]:
    found = await hub.reach(session, org_id, user.id, tool)
    if found is None:
        raise ProblemError(404, "unknown_tool", f"{name} is not a tool on this platform")
    connection, action = found
    spec = hub.driver_of(connection.provider).provider.action(action)
    rule = (await agents.tool_rules(session, org_id)).get(name)
    if spec is None or rule == "off":
        raise ProblemError(403, "tool_off", f"{name} is turned off for this company's agents")
    cls = spec.cls
    await hub.may_run(session, org_id, user, cls)
    decision = agents.apply_rule(
        cls, agents.decide(cls, await agents.org_profile(session, org_id)), rule
    )
    shown = "outward" if decision == "approval" else cls
    approval = None
    if decision == "approval":
        approval = await agents.usable_approval(
            session,
            product=hub.NAMESPACE,
            agent=agent,
            action=tool,
            org_id=org_id,
            subject=user.id,
            digest=digest(arguments),
        )
        if approval is None:
            key = f"{agent}:{reference or ''}:{name}:{digest(arguments)}"
            asked: dict[str, Any] = {
                "product": hub.NAMESPACE,
                "agent": agent,
                "org_id": org_id,
                "tenant": org_id,
                "subject": user.id,
                "action": tool,
                "declared_class": "outward",
                "summary": summary or f"{name} {json.dumps(arguments, ensure_ascii=False)[:300]}",
                "payload": {
                    "tool": name,
                    "arguments": arguments,
                    "digest": digest(arguments),
                    "connection": connection.display_name,
                },
            }
            row, _ = await agents.request_approval(session, **asked, idempotency_key=key)
            if row.status != "pending":
                row, _ = await agents.request_approval(
                    session, **asked, idempotency_key=f"{key[:180]}:{int(time.time())}"
                )
            await session.commit()
            return {"status": "pending_approval", "class": shown, "approval_id": row.id}
        await agents.start_executing(session, approval)
        await session.commit()
    try:
        data = await hub.run(
            session,
            rt,
            connection=connection,
            action=action,
            arguments=arguments,
            actor={"type": "agent", "id": agent, "on_behalf_of": user.id},
            product="copilot",
        )
    except ProblemError:
        if approval is not None:
            await agents.finish_executing(session, approval, "error")
            await session.commit()
        raise
    if approval is not None:
        await agents.finish_executing(session, approval, "ok")
    await session.commit()
    return {
        "status": "ok",
        "class": shown,
        "data": shorten(data),
        "approval_id": approval.id if approval is not None else None,
    }


async def _connector_call(
    session: AsyncSession,
    rt: Runtime,
    *,
    connector: McpConnector,
    user: User,
    org_id: str,
    name: str,
    tool: str,
    arguments: dict[str, Any],
    summary: str | None,
    agent: str,
    reference: str | None,
) -> dict[str, Any]:
    cls = mcp_connectors.tool_class(connector, tool)
    if cls is None:
        raise ProblemError(404, "unknown_tool", f"{name} is not a tool on this platform")
    rule = (await agents.tool_rules(session, org_id)).get(name)
    if rule == "off":
        raise ProblemError(403, "tool_off", f"{name} is turned off for this company's agents")
    asks = rule == "ask" or mcp_connectors.needs_approval(
        connector, cls, await agents.org_profile(session, org_id)
    )
    shown = "outward" if asks else cls
    approval = None
    if asks:
        approval = await agents.usable_approval(
            session,
            product=connector.slug,
            agent=agent,
            action=tool,
            org_id=org_id,
            subject=user.id,
            digest=digest(arguments),
        )
        if approval is None:
            row, _ = await agents.request_approval(
                session,
                product=connector.slug,
                agent=agent,
                org_id=org_id,
                tenant=org_id,
                subject=user.id,
                action=tool,
                declared_class="outward",
                summary=summary or f"{name} {json.dumps(arguments, ensure_ascii=False)[:300]}",
                payload={
                    "tool": name,
                    "arguments": arguments,
                    "digest": digest(arguments),
                    "connector": connector.name,
                },
                idempotency_key=f"{agent}:{reference or ''}:{name}:{digest(arguments)}",
            )
            await session.commit()
            return {"status": "pending_approval", "class": shown, "approval_id": row.id}
        await agents.start_executing(session, approval)
        await session.commit()
    try:
        result = await mcp_connectors.rpc(
            rt, connector, "tools/call", {"name": tool, "arguments": arguments}
        )
    except ProblemError:
        if approval is not None:
            await agents.finish_executing(session, approval, "error")
            await session.commit()
        raise
    data = _content(result)
    status = "error" if result.get("isError") else "ok"
    if approval is not None:
        await agents.finish_executing(session, approval, status)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "agent", "id": agent, "on_behalf_of": user.id},
        action=f"mcp.connector.{connector.slug}",
        subject=reference or name,
        meta={"tool": tool, "class": shown, "status": status},
    )
    await session.commit()
    return {
        "status": status,
        "class": shown,
        "data": shorten(data),
        "approval_id": approval.id if approval is not None else None,
    }


async def fetch(
    rt: Runtime,
    *,
    product: Product,
    user: User,
    org_id: str,
    tool: str,
    arguments: dict[str, Any],
    agent: str,
) -> Any:
    token = await agent_token(rt, product=product, user=user, org_id=org_id, agent=agent)
    result = await _rpc(
        rt,
        str(product.gateway["base_url"]),
        token,
        org_id,
        "tools/call",
        {"name": tool, "arguments": arguments},
    )
    data = _content(result)
    if result.get("isError") or (isinstance(data, dict) and "error" in data):
        detail = data.get("error") if isinstance(data, dict) else data
        raise ProblemError(502, "tool_error", str(detail)[:300])
    return data


async def _local_call(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    name: str,
    arguments: dict[str, Any],
    agent: str,
) -> dict[str, Any]:
    from kadr_platform.services import exports

    rule = (await agents.tool_rules(session, org_id)).get(name)
    if rule == "off":
        raise ProblemError(403, "tool_off", f"{name} is turned off for this company's agents")
    if name == USE_SKILL:
        skill = await skills.get(session, org_id, str(arguments.get("skill") or ""))
        if skill is None or not skill.enabled:
            raise ProblemError(404, "unknown_skill", "that skill is not available")
        loaded = {"skill": skill.slug, "name": skill.name, "instructions": skill.instructions}
        return {"status": "ok", "class": "read", "data": loaded, "approval_id": None}
    if name == DELEGATE:
        from kadr_platform.services import copilot

        outcome = await copilot.delegate_once(
            session,
            rt,
            user=user,
            org_id=org_id,
            agent=str(arguments.get("agent") or ""),
            task=str(arguments.get("task") or ""),
            locale=user.locale,
        )
        return {"status": outcome["status"], "class": "read", "data": outcome, "approval_id": None}
    if name == "resana.list_export_datasets":
        items = await exports.catalog(session, rt, user=user, org_id=org_id, locale=user.locale)
        data: Any = {
            "items": [
                {k: item[k] for k in ("id", "product_name", "title", "fields", "required")}
                for item in items
            ]
        }
        return {"status": "ok", "class": "read", "data": shorten(data), "approval_id": None}
    if name == "resana.get_insights":
        from kadr_platform.services import insights

        days = int(arguments.get("days") or 30)
        report = await insights.summary(session, org_id=org_id, days=days, locale=user.locale)
        brief = insights.brief(report)
        return {"status": "ok", "class": "read", "data": shorten(brief), "approval_id": None}
    if name != "resana.export_data":
        raise ProblemError(404, "unknown_tool", f"{name} is not a tool on this platform")
    filters = arguments.get("filters") or {}
    if not isinstance(filters, dict):
        raise ProblemError(422, "validation_error", "filters is an object")
    job = await exports.create_job(
        session,
        rt,
        user=user,
        org_id=org_id,
        dataset=str(arguments.get("dataset") or ""),
        fmt=str(arguments.get("format") or "xlsx"),
        arguments=filters,
        options={
            "locale": arguments.get("language") or user.locale,
            "calendar": arguments.get("calendar"),
        },
        via=agent,
    )
    done = await exports.wait(session, job.id, seconds=45)
    view = exports.view(rt, done or job)
    status = "ok" if view["status"] in ("done", "queued", "running") else "error"
    data = {
        "export_id": view["id"],
        "status": view["status"],
        "rows": view["rows"],
        "format": view["format"],
        "download_url": view["download_url"],
        "exports_page": f"{rt.settings.public_url.rstrip('/')}/exports?job={job.id}",
        **({"error": view["error"]} if view["error"] else {}),
    }
    return {"status": status, "class": "write", "data": data, "approval_id": None}
