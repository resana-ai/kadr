from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from kadr_platform.deps import Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.models import Org, User
from kadr_platform.services import (
    automations,
    copilot,
    insights,
    mcp_gateway,
    skills,
    team,
    workspace,
)

router = APIRouter(prefix="/platform/v1/copilot", tags=["copilot"])
mcp_router = APIRouter(tags=["mcp"])

PROTOCOL = "2025-06-18"


class RunIn(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)
    locale: Literal["fa", "en"] = "en"
    agent: str | None = Field(default=None, max_length=60)
    skill: str | None = Field(default=None, max_length=60)
    mode: Literal["steps", "deep"] | None = None


class DecisionIn(BaseModel):
    approval_id: str = Field(max_length=40)
    decision: Literal["approve", "reject"]


class SettingsIn(BaseModel):
    autonomy: Literal["ask", "trusted"] = "ask"
    products: list[str] = Field(default_factory=list, max_length=10)
    max_steps: int = Field(default=8, ge=1, le=copilot.MAX_STEPS)
    instructions: str = Field(default="", max_length=2000)
    model: Literal["resana-chat", "resana-reasoning", "resana-fast"] = "resana-chat"
    tool_rules: dict[str, Literal["ask", "off", "default"]] = Field(default_factory=dict)


class AutomationIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    trigger: str = Field(min_length=5, max_length=120)
    instruction: str = Field(min_length=10, max_length=2000)
    agent: str | None = Field(default=None, max_length=60)
    locale: Literal["en", "fa"] = "en"
    enabled: bool = True


class AutomationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    trigger: str | None = Field(default=None, min_length=5, max_length=120)
    instruction: str | None = Field(default=None, min_length=10, max_length=2000)
    agent: str | None = Field(default=None, max_length=60)
    locale: Literal["en", "fa"] | None = None
    enabled: bool | None = None


def _user(who: Any) -> User:
    if who.user is None:
        raise ProblemError(403, "forbidden", "the copilot acts for a person")
    user: User = who.user
    return user


@router.get("/tools")
async def tools(who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    found = await mcp_gateway.catalog(session, rt, user=_user(who), org_id=org_id)
    return {"items": [t.view() for t in found]}


@router.post("/runs", status_code=202)
async def start_run(
    body: RunIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    run = await copilot.start(
        session,
        rt,
        org_id=org_id,
        user=_user(who),
        goal=body.goal,
        locale=body.locale,
        agent=body.agent,
        skill=body.skill,
        mode=body.mode,
    )
    return copilot.view(run)


@router.get("/runs")
async def list_runs(who: UserCaller, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    rows = await copilot.recent(session, org_id=org_id, user=_user(who))
    return {"items": [copilot.view(r) for r in rows]}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, who: UserCaller, session: Db) -> dict[str, Any]:
    return await copilot.detail(session, await copilot.load(session, run_id, _user(who)))


@router.post("/runs/{run_id}/decisions", status_code=202)
async def decide(
    run_id: str, body: DecisionIn, who: UserCaller, session: Db, rt: Rt
) -> dict[str, Any]:
    run = await copilot.load(session, run_id, _user(who))
    run = await copilot.decide(
        session, rt, run=run, user=_user(who), approval_id=body.approval_id, decision=body.decision
    )
    return copilot.view(run)


@router.get("/briefing")
async def get_briefing(
    who: UserCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    locale: Literal["en", "fa"] = "en",
    refresh: bool = False,
    product: str | None = None,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await copilot.briefing(
        session,
        rt,
        user=_user(who),
        org_id=org_id,
        locale=locale,
        refresh=refresh,
        product=product,
    )


@router.get("/settings")
async def get_settings(who: UserCaller, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return copilot.settings_view(await copilot.settings_for(session, org_id))


@router.put("/settings")
async def put_settings(
    body: SettingsIn, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await copilot.save_settings(
        session, org_id=org_id, user=_user(who), values=body.model_dump(exclude_unset=True)
    )
    return copilot.settings_view(row)


@router.get("/automations")
async def list_automations(
    who: UserCaller, session: Db, org: OrgHeader = None, locale: Literal["en", "fa"] = "en"
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    rows = await automations.listing(session, org_id)
    return {"items": [automations.view(r, locale) for r in rows], **automations.catalog(locale)}


@router.post("/automations", status_code=201)
async def create_automation(
    body: AutomationIn, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await automations.create(
        session, org_id=org_id, user=_user(who), values=body.model_dump()
    )
    return automations.view(row)


@router.patch("/automations/{automation_id}")
async def update_automation(
    automation_id: str, body: AutomationPatch, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await automations.update(
        session,
        org_id=org_id,
        user=_user(who),
        automation_id=automation_id,
        values=body.model_dump(exclude_unset=True),
    )
    return automations.view(row)


@router.delete("/automations/{automation_id}", status_code=204)
async def delete_automation(
    automation_id: str, who: UserCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, org)
    await automations.delete(session, org_id=org_id, user=_user(who), automation_id=automation_id)
    return Response(status_code=204)


def _rpc_result(ident: Any, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": ident, "result": result})


def _rpc_error(ident: Any, code: int, message: str) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}
    )


HINTS = {
    "read": {"readOnlyHint": True, "destructiveHint": False},
    "write": {"readOnlyHint": False, "destructiveHint": False},
    "outward": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
    "critical": {"readOnlyHint": False, "destructiveHint": True},
}


@mcp_router.post("/mcp", response_model=None)
async def mcp_endpoint(
    request: Request,
    who: UserCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
) -> Response:
    message: Annotated[dict[str, Any], "json-rpc"] = await request.json()
    ident = message.get("id")
    method = str(message.get("method") or "")
    params = message.get("params") or {}
    if ident is None:
        return Response(status_code=202)
    orgs = [str(o) for o in who.claims.get("orgs") or []]
    org_id = await org_scope(
        session,
        who,
        org or request.query_params.get("org") or (orgs[0] if len(orgs) == 1 else None),
    )
    user = _user(who)
    agent = f"mcp:{who.client_id}"[:80]
    if method == "initialize":
        return _rpc_result(
            ident,
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "prompts": {"listChanged": False},
                    "resources": {"listChanged": False, "subscribe": False},
                },
                "serverInfo": {"name": "resana", "title": "Resana Hire Stack", "version": "1.1"},
                "instructions": (
                    "Every Resana product's tools, named <product>.<tool>. Outward actions wait "
                    "for the person's approval in Resana; critical decisions return a draft for "
                    "a person. The company's skills are offered as prompts, its specialist "
                    "agents through resana.delegate, and its profile and hiring numbers as "
                    "resources."
                ),
            },
        )
    if method == "ping":
        return _rpc_result(ident, {})
    if method == "tools/list":
        found = await mcp_gateway.catalog(session, rt, user=user, org_id=org_id, agent=agent)
        return _rpc_result(
            ident,
            {
                "tools": [
                    {
                        "name": t.name,
                        "description": f"[{t.cls}] {t.description}",
                        "inputSchema": t.input_schema,
                        "annotations": {"title": t.name, **HINTS.get(t.cls, {})},
                    }
                    for t in found
                ]
            },
        )
    if method == "tools/call":
        name = str(params.get("name") or "")
        try:
            outcome = await mcp_gateway.call(
                session,
                rt,
                user=user,
                org_id=org_id,
                name=name,
                arguments=dict(params.get("arguments") or {}),
                summary=None,
                agent=agent,
            )
        except ProblemError as exc:
            return _rpc_result(
                ident,
                {"content": [{"type": "text", "text": exc.detail}], "isError": True},
            )
        payload = {
            "status": outcome["status"],
            "class": outcome["class"],
            **({"approval_id": outcome["approval_id"]} if outcome.get("approval_id") else {}),
            "result": outcome.get("data"),
        }
        return _rpc_result(
            ident,
            {
                "content": [{"type": "text", "text": json_text(payload)}],
                "structuredContent": payload,
                "isError": outcome["status"] == "error",
            },
        )
    if method == "prompts/list":
        return _rpc_result(
            ident,
            {
                "prompts": [
                    {
                        "name": skill.slug,
                        "title": skill.name,
                        "description": skill.description,
                        "arguments": [
                            {"name": "goal", "description": "What you want done", "required": False}
                        ],
                    }
                    for skill in await skills.enabled(session, org_id)
                ]
            },
        )
    if method == "prompts/get":
        skill = await skills.get(session, org_id, str(params.get("name") or ""))
        if skill is None or not skill.enabled:
            return _rpc_error(ident, -32602, "unknown prompt")
        goal = str((params.get("arguments") or {}).get("goal") or "").strip()[:2000]
        text = (
            f"Follow this playbook with the Resana tools.\n\n# {skill.name}\n{skill.instructions}"
        )
        if goal:
            text += f"\n\nGoal: {goal}"
        return _rpc_result(
            ident,
            {
                "description": skill.description,
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            },
        )
    if method == "resources/list":
        return _rpc_result(ident, {"resources": await _resources(session, org_id)})
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        content = await _resource(session, rt, org_id, uri, user.locale)
        if content is None:
            return _rpc_error(ident, -32002, "resource not found")
        return _rpc_result(
            ident, {"contents": [{"uri": uri, "mimeType": content[0], "text": content[1]}]}
        )
    return _rpc_error(ident, -32601, f"method not found: {method}")


RESOURCES = (
    ("resana://company", "Company profile", "The company's name, brand color and formats"),
    ("resana://insights/30d", "Hiring in the last 30 days", "Totals, the funnel and by product"),
    ("resana://agents", "Specialist agents", "The company's agents and what each one does"),
)


async def _resources(session: Any, org_id: str) -> list[dict[str, Any]]:
    fixed = [
        {"uri": uri, "name": name, "description": about, "mimeType": "application/json"}
        for uri, name, about in RESOURCES
    ]
    playbooks = [
        {
            "uri": f"resana://skills/{skill.slug}",
            "name": skill.name,
            "description": skill.description,
            "mimeType": "text/markdown",
        }
        for skill in await skills.enabled(session, org_id)
    ]
    return [*fixed, *playbooks]


async def _resource(
    session: Any, rt: Any, org_id: str, uri: str, locale: str
) -> tuple[str, str] | None:
    if uri == "resana://company":
        org = await session.get(Org, org_id)
        if org is None:
            return None
        return "application/json", json_text(workspace.appearance(rt, org))
    if uri == "resana://insights/30d":
        report = await insights.summary(session, org_id=org_id, days=30, locale=locale)
        return "application/json", json_text(insights.brief(report))
    if uri == "resana://agents":
        roster = [
            {"agent": a.slug, "name": a.name, "does": a.description, "products": list(a.products)}
            for a in await team.enabled(session, org_id)
        ]
        return "application/json", json_text({"agents": roster})
    if uri.startswith("resana://skills/"):
        skill = await skills.get(session, org_id, uri.removeprefix("resana://skills/"))
        if skill is None or not skill.enabled:
            return None
        return "text/markdown", f"# {skill.name}\n\n{skill.description}\n\n{skill.instructions}"
    return None


def json_text(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False, default=str)
