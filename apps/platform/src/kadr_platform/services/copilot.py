import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform.agentic import bench, deep, driver
from kadr_platform.agentic.prompting import DELEGATE_WAIT, GOAL_LIMIT, TASK_MINIMUM
from kadr_platform.agentic.prompting import LOAD_LIMIT as LOAD_LIMIT
from kadr_platform.agentic.prompting import LOAD_TOOLS as LOAD_TOOLS
from kadr_platform.agentic.prompting import MAX_STEPS as MAX_STEPS
from kadr_platform.agentic.prompting import SHELF_LINE as SHELF_LINE
from kadr_platform.agentic.prompting import _full_line as _full_line
from kadr_platform.agentic.prompting import _load_tools as _load_tools
from kadr_platform.agentic.prompting import _loader as _loader
from kadr_platform.agentic.prompting import _prompt as _prompt
from kadr_platform.agentic.prompting import _short_line as _short_line
from kadr_platform.agentic.prompting import _unread as _unread
from kadr_platform.agentic.prompting import opened as opened
from kadr_platform.agentic.prompting import shelved as shelved
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import Approval, CopilotRun, CopilotSettings, Membership, Org, User
from kadr_platform.providers.llm import LlmRequest, LlmUnavailableError
from kadr_platform.runtime import Runtime
from kadr_platform.services import agents, mcp_gateway, skills, team
from kadr_platform.services.ai import Masker

log = structlog.get_logger(__name__)

STALE = timedelta(minutes=10)
ADMIN_ROLES = ("owner", "admin")
MODELS = ("resana-chat", "resana-reasoning", "resana-fast")
RULES = ("ask", "off")
MAX_RULES = 200
TOOL_NAME = re.compile(r"^[a-z][a-z0-9_-]*\.[A-Za-z][A-Za-z0-9_-]*$")
PRODUCT_ID = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")

settings_for = bench.settings_for


def _now() -> datetime:
    return datetime.now(UTC)


def plan(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for step in reversed(steps):
        result = step.get("result")
        if step.get("tool") == deep.PLAN and isinstance(result, dict):
            return [dict(todo) for todo in result.get("todos") or [] if isinstance(todo, dict)]
    return []


def view(run: CopilotRun) -> dict[str, Any]:
    status = run.status
    if status == "running" and _now() - run.updated_at > STALE:
        status = "failed"
    return {
        "id": run.id,
        "org_id": run.org_id,
        "goal": run.goal,
        "locale": run.locale,
        "status": status,
        "steps": run.steps,
        "answer": run.answer,
        "pending_approval_id": run.pending_approval_id,
        "model": run.model,
        "automation_id": run.automation_id,
        "agent": run.agent,
        "parent_id": run.parent_id,
        "skills": list(run.skills or []),
        "plan": plan(run.steps),
        "created_at": run.created_at.isoformat(),
        "updated_at": run.updated_at.isoformat(),
    }


async def detail(session: AsyncSession, run: CopilotRun) -> dict[str, Any]:
    children = (
        await session.scalars(
            select(CopilotRun).where(CopilotRun.parent_id == run.id).order_by(CopilotRun.created_at)
        )
    ).all()
    return {**view(run), "children": [view(child) for child in children]}


async def role_in(session: AsyncSession, org_id: str, user_id: str) -> str | None:
    role = await session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user_id)
    )
    return str(role) if role else None


BRIEFING_TTL = 900
BRIEFING_HOURLY = 30
BRIEFING_PER_PRODUCT = 3
BRIEFING_READS = 10
BRIEFING_DATA = 12000
BRIEFING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["headline", "items"],
    "properties": {
        "headline": {"type": "string"},
        "items": {
            "type": "array",
            "maxItems": 4,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["product", "title", "detail", "goal"],
                "properties": {
                    "product": {"type": "string"},
                    "title": {"type": "string"},
                    "detail": {"type": "string"},
                    "goal": {"type": "string"},
                },
            },
        },
    },
}
BRIEFING = (
    "You are Resana Copilot, briefing {name}, a busy hiring manager at {org}, on what the hiring "
    "products report right now. Write a warm, plain one-sentence headline, then at most four "
    "items that need attention or are the best next steps, most important first. Each item has "
    "the product it is about (one of: {products}), a title of a few words, one sentence of "
    "detail with the facts that matter (counts, job titles, names, dates) taken only from the "
    "data, and a goal: one sentence the person could hand to the copilot to act on it. Speak "
    "about the work, never about tools, endpoints, fields or data formats, and put statuses in "
    "plain words instead of codes. Skip a product with "
    "nothing to report unless starting there is a useful next step. Write everything in "
    "{language}."
)


def _quiet_read(tool: mcp_gateway.Tool) -> bool:
    return (
        tool.cls == "read"
        and tool.product != mcp_gateway.LOCAL
        and not (tool.input_schema or {}).get("required")
    )


async def _read(rt: Runtime, user: User, org_id: str, tool: mcp_gateway.Tool) -> Any:
    async with rt.sessionmaker() as session:
        try:
            out = await mcp_gateway.call(
                session,
                rt,
                user=user,
                org_id=org_id,
                name=tool.name,
                arguments={},
                summary=None,
                reference="briefing",
            )
        except ProblemError as exc:
            log.info("copilot.briefing_read_failed", tool=tool.name, error=exc.detail)
            return None
    return out["data"] if out["status"] == "ok" else None


RAW_ID = re.compile(r"\s*[(\[]?\s*(?:ID\s*:?\s*)?\b[a-z]{1,5}_[0-9A-HJKMNP-TV-Z]{26}\b\s*[)\]]?")
CODE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")


SPACE_BEFORE_MARK = re.compile(r"\s+([,.;:،؛])")


def plain(text: str) -> str:
    cleaned = RAW_ID.sub(" ", text)
    cleaned = CODE.sub(lambda match: match.group(0).replace("_", " "), cleaned)
    return SPACE_BEFORE_MARK.sub(r"\1", " ".join(cleaned.split()))


def _briefing_item(item: dict[str, Any], products: list[str]) -> dict[str, str]:
    product = str(item.get("product") or "").strip().lower()
    return {
        "product": product if product in products else "",
        "title": plain(str(item.get("title") or ""))[:120],
        "detail": plain(str(item.get("detail") or ""))[:400],
        "goal": str(item.get("goal") or "").strip()[:600],
    }


async def briefing(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    locale: str,
    refresh: bool = False,
    product: str | None = None,
) -> dict[str, Any]:
    if await role_in(session, org_id, user.id) is None:
        raise not_found("organization")
    if not rt.llm.configured:
        raise ProblemError(503, "ai_unavailable", "no language model is configured")
    if product is not None and not PRODUCT_ID.match(product):
        raise invalid("product is a product id such as kadr", field="product")
    locale = "fa" if locale == "fa" else "en"
    key = f"copilot:briefing:{org_id}:{user.id}:{locale}:{product or 'all'}"
    if not refresh:
        cached = await rt.cache.get(key)
        if isinstance(cached, dict):
            return {**cached, "cached": True}
    allowed, retry = await rt.limiter.hit(
        f"copilot-briefing:{user.id}", limit=BRIEFING_HOURLY, window_seconds=3600
    )
    if not allowed:
        raise ProblemError(
            429, "rate_limited", f"too many fresh briefings; try again in {retry} seconds"
        )
    config = await settings_for(session, org_id)
    tools = await mcp_gateway.catalog(
        session, rt, user=user, org_id=org_id, only=list(config.products or []) or None
    )
    if product is not None:
        tools = [tool for tool in tools if tool.product == product]
    picked: list[mcp_gateway.Tool] = []
    per_product: dict[str, int] = {}
    for tool in tools:
        if not _quiet_read(tool) or per_product.get(tool.product, 0) >= BRIEFING_PER_PRODUCT:
            continue
        per_product[tool.product] = per_product.get(tool.product, 0) + 1
        picked.append(tool)
    picked = picked[:BRIEFING_READS]
    gate = asyncio.Semaphore(4)

    async def guarded(tool: mcp_gateway.Tool) -> Any:
        async with gate:
            return await _read(rt, user, org_id, tool)

    results = await asyncio.gather(*(guarded(tool) for tool in picked))
    data = {
        tool.name: value for tool, value in zip(picked, results, strict=True) if value is not None
    }
    if not data:
        empty: dict[str, Any] = {
            "headline": "",
            "items": [],
            "sources": [],
            "model": None,
            "generated_at": _now().isoformat(),
        }
        await rt.cache.set(key, empty, ttl_seconds=BRIEFING_TTL)
        return {**empty, "cached": False}
    org = await session.get(Org, org_id)
    products = sorted({tool.product for tool in tools}) or [product or "kadr"]
    masker = Masker.new()
    text = masker.mask(json.dumps(data, ensure_ascii=False, default=str)[:BRIEFING_DATA])
    try:
        result = await rt.llm.complete(
            LlmRequest(
                system=BRIEFING.format(
                    org=(org.name_en or org.name) if org is not None else org_id,
                    name=user.name or user.email,
                    products=", ".join(products),
                    language="Persian" if locale == "fa" else "English",
                ),
                user=f"Today is {_now().date().isoformat()}.\n\nData:\n{text}",
                schema=BRIEFING_SCHEMA,
                schema_name="copilot_briefing",
                temperature=0.2,
                max_tokens=1400,
                prefer=config.model or None,
                tags=("product:resana", "feature:copilot-briefing", f"org:{org_id}"),
                end_user=org_id,
            )
        )
    except LlmUnavailableError as exc:
        raise ProblemError(503, "ai_unavailable", "the language model is not available") from exc
    output = masker.unmask(result.output)
    items = [
        _briefing_item(item, products)
        for item in output.get("items") or []
        if isinstance(item, dict) and item.get("goal")
    ][:4]
    view = {
        "headline": plain(str(output.get("headline") or ""))[:300],
        "items": items,
        "sources": sorted(data),
        "model": result.model,
        "generated_at": _now().isoformat(),
    }
    await rt.cache.set(key, view, ttl_seconds=BRIEFING_TTL)
    return {**view, "cached": False}


def settings_view(row: CopilotSettings) -> dict[str, Any]:
    return {
        "org_id": row.org_id,
        "autonomy": row.autonomy,
        "products": list(row.products or []),
        "max_steps": row.max_steps,
        "instructions": row.instructions or "",
        "model": row.model or MODELS[0],
        "tool_rules": dict(row.tool_rules or {}),
    }


def _rules(raw: Any) -> dict[str, str]:
    rules: dict[str, str] = {}
    for name, rule in dict(raw or {}).items():
        if rule in (None, "", "default"):
            continue
        if not TOOL_NAME.match(str(name)) or rule not in RULES:
            raise invalid(f"{name}: a tool rule is ask or off", field="tool_rules")
        rules[str(name)] = str(rule)
    if len(rules) > MAX_RULES:
        raise invalid(f"at most {MAX_RULES} tool rules", field="tool_rules")
    return rules


async def save_settings(
    session: AsyncSession, *, org_id: str, user: User, values: dict[str, Any]
) -> CopilotSettings:
    if await role_in(session, org_id, user.id) not in ADMIN_ROLES:
        raise forbidden("only owners and admins change the copilot's settings")
    row = await session.get(CopilotSettings, org_id)
    if row is None:
        row = skills.default_settings(org_id)
        session.add(row)
    if "autonomy" in values:
        autonomy = str(values["autonomy"] or "ask")
        if autonomy not in agents.AUTONOMY:
            raise invalid("autonomy must be ask or trusted", field="autonomy")
        row.autonomy = autonomy
    if "products" in values:
        row.products = [str(p) for p in values["products"] or []][:10]
    if "max_steps" in values:
        steps = int(values["max_steps"] or 8)
        if not 1 <= steps <= MAX_STEPS:
            raise invalid(f"max_steps must be between 1 and {MAX_STEPS}", field="max_steps")
        row.max_steps = steps
    if "instructions" in values:
        text = str(values["instructions"] or "").strip()
        row.instructions = text[:2000] or None
    if "model" in values:
        model = str(values["model"] or MODELS[0])
        if model not in MODELS:
            raise invalid(f"model must be one of {', '.join(MODELS)}", field="model")
        row.model = model
    if "tool_rules" in values:
        row.tool_rules = _rules(values["tool_rules"])
    row.updated_by = user.id
    row.updated_at = _now()
    await session.flush()
    return row


async def load(session: AsyncSession, run_id: str, user: User) -> CopilotRun:
    run = await session.get(CopilotRun, run_id)
    if run is None:
        raise not_found("run")
    if run.user_id != user.id and await role_in(session, run.org_id, user.id) not in ADMIN_ROLES:
        raise not_found("run")
    return run


async def recent(session: AsyncSession, *, org_id: str, user: User) -> list[CopilotRun]:
    return list(
        (
            await session.scalars(
                select(CopilotRun)
                .where(
                    CopilotRun.org_id == org_id,
                    CopilotRun.user_id == user.id,
                    CopilotRun.parent_id.is_(None),
                )
                .order_by(CopilotRun.created_at.desc())
                .limit(20)
            )
        ).all()
    )


async def _specialist(session: AsyncSession, org_id: str, slug: str | None) -> team.Agent | None:
    if not slug:
        return None
    found = await team.get(session, org_id, slug)
    if found is None or not found.enabled:
        raise invalid("that agent is not available in this company", field="agent")
    return found


async def start(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str,
    user: User,
    goal: str,
    locale: str,
    background: bool = True,
    automation_id: str | None = None,
    agent: str | None = None,
    skill: str | None = None,
    mode: str | None = None,
) -> CopilotRun:
    if await role_in(session, org_id, user.id) is None:
        raise not_found("organization")
    chosen = mode or rt.settings.copilot_mode
    if chosen not in driver.MODES:
        raise invalid("mode is steps or deep", field="mode")
    specialist = await _specialist(session, org_id, agent)
    loaded: list[str] = []
    if skill:
        playbook = await skills.get(session, org_id, skill)
        if playbook is None or not playbook.enabled:
            raise invalid("that skill is not available in this company", field="skill")
        loaded = [playbook.slug]
    if not rt.llm.configured:
        raise ProblemError(503, "ai_unavailable", "no language model is configured")
    now = _now()
    run = CopilotRun(
        id=new_id("cop"),
        org_id=org_id,
        user_id=user.id,
        goal=goal.strip()[:GOAL_LIMIT],
        locale="fa" if locale == "fa" else "en",
        status="running",
        steps=[],
        automation_id=automation_id,
        agent=specialist.slug if specialist is not None else None,
        skills=loaded,
        created_at=now,
        updated_at=now,
    )
    session.add(run)
    await session.commit()
    if background:
        driver.spawn(rt, run.id, mode=chosen)
    else:
        await driver.drive(rt, run.id, inline=True, mode=chosen)
        await session.refresh(run)
    return run


async def delegate_once(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    agent: str,
    task: str,
    locale: str,
) -> dict[str, Any]:
    if len(task.strip()) < TASK_MINIMUM:
        raise invalid("describe the task for the specialist in a sentence", field="task")
    run = await start(
        session, rt, org_id=org_id, user=user, goal=task, locale=locale, agent=agent or "none"
    )
    deadline = asyncio.get_running_loop().time() + DELEGATE_WAIT
    while run.status == "running" and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.5)
        await session.refresh(run)
    link = f"{rt.settings.issuer.rstrip('/')}/copilot?run={run.id}"
    status = {"done": "ok", "failed": "error"}.get(run.status, run.status)
    return {
        "status": status,
        "agent": run.agent,
        "run_id": run.id,
        "answer": run.answer,
        "link": link,
    }


async def decide(
    session: AsyncSession,
    rt: Runtime,
    *,
    run: CopilotRun,
    user: User,
    approval_id: str,
    decision: str,
    background: bool = True,
) -> CopilotRun:
    if run.parent_id:
        parent = await session.get(
            CopilotRun, run.parent_id, populate_existing=True, with_for_update=True
        )
        if (
            parent is None
            or parent.status != "waiting_approval"
            or parent.pending_approval_id != approval_id
        ):
            raise ProblemError(409, "not_waiting", "this run is not waiting for that approval")
    await session.refresh(run, with_for_update=True)
    if run.status != "waiting_approval" or run.pending_approval_id != approval_id:
        raise ProblemError(409, "not_waiting", "this run is not waiting for that approval")
    handed = next(
        (
            s
            for s in reversed(run.steps)
            if s.get("child_run_id") and s.get("approval_id") == approval_id
        ),
        None,
    )
    if handed is not None:
        child = await session.get(CopilotRun, str(handed["child_run_id"]))
        if child is None or child.pending_approval_id != approval_id:
            raise ProblemError(409, "not_waiting", "this run is not waiting for that approval")
        await decide(
            session,
            rt,
            run=child,
            user=user,
            approval_id=approval_id,
            decision=decision,
            background=background,
        )
        await session.refresh(run)
        return run
    row = await session.get(Approval, approval_id, populate_existing=True, with_for_update=True)
    if row is None or row.org_id != run.org_id:
        raise not_found("approval")
    if not await agents.can_decide(session, row, user.id) and row.subject != user.id:
        raise forbidden("you cannot decide this approval")
    await agents.decide_approval(
        session,
        row,
        decision=decision,
        decided_by=user.id,
        payload=None,
        actor={"type": "user", "id": user.id},
    )
    steps = [dict(s) for s in run.steps]
    for step in steps:
        if step.get("approval_id") == approval_id and step.get("status") == "pending_approval":
            step["decision"] = row.status
            step["decided_at"] = _now().isoformat()
    run.steps = steps
    run.status = "running"
    run.pending_approval_id = None
    run.updated_at = _now()
    await session.commit()
    if background:
        driver.spawn(rt, run.id)
    else:
        await driver.drive(rt, run.id, inline=True)
        await session.refresh(run)
    return run
