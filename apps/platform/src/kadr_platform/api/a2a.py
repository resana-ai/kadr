import asyncio
import re
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from kadr_platform.deps import Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.models import CopilotRun, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import copilot, team

router = APIRouter(tags=["a2a"])

PROTOCOL = "0.3.0"
BLOCKING_SECONDS = 50
PERSIAN = re.compile(r"[؀-ۿ]")
STATES = {
    "running": "working",
    "waiting_approval": "input-required",
    "done": "completed",
    "failed": "failed",
}


def _issuer(rt: Runtime) -> str:
    return rt.settings.issuer.rstrip("/")


def card(rt: Runtime) -> dict[str, Any]:
    issuer = _issuer(rt)
    return {
        "protocolVersion": PROTOCOL,
        "name": "Resana Copilot",
        "description": (
            "Gets hiring work done across Kadr (ATS), Pazira (onboarding), Moaref (referrals), "
            "Fori (hourly hiring), Ahanroba (talent pools) and Niroo (small-business hiring) "
            "for the person who signs in, with their permissions. It leads a team of "
            "specialist agents; name one in metadata.agent to talk to it directly. Outward "
            "actions wait for that person's approval in Resana, and decisions about people "
            "come back as drafts for a person."
        ),
        "url": f"{issuer}/a2a",
        "preferredTransport": "JSONRPC",
        "version": "1.0.0",
        "provider": {"organization": "Resana", "url": issuer},
        "documentationUrl": f"{issuer}/copilot",
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "stateTransitionHistory": False,
        },
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain", "application/json"],
        "securitySchemes": {
            "resana": {
                "type": "openIdConnect",
                "openIdConnectUrl": f"{issuer}/.well-known/openid-configuration",
            }
        },
        "security": [{"resana": []}],
        "skills": [
            {
                "id": "hiring-work",
                "name": "Hiring work across the Resana products",
                "description": (
                    "Plans and runs a hiring task across the company's products: open and "
                    "publish jobs, read the pipeline, start onboarding, hand out referral links, "
                    "open hourly roles. Answers in Persian or English."
                ),
                "tags": ["hiring", "ats", "onboarding", "referrals", "persian"],
                "examples": [
                    "Open a senior backend developer role in Tehran and publish it on our "
                    "careers site",
                    "Who starts this month? Show their onboarding status",
                    "یک آگهی کارشناس پشتیبانی در شیراز باز کن",
                ],
            },
            *(
                {
                    "id": agent.slug,
                    "name": agent.name,
                    "description": agent.description,
                    "tags": ["specialist", *agent.products],
                }
                for agent in team.BUILTIN
            ),
        ],
    }


def task(rt: Runtime, run: CopilotRun) -> dict[str, Any]:
    view = copilot.view(run)
    state = STATES.get(str(view["status"]), "working")
    link = f"{_issuer(rt)}/copilot?run={run.id}"
    status: dict[str, Any] = {"state": state, "timestamp": view["updated_at"]}
    note = ""
    if state == "input-required":
        waiting = next(
            (
                s
                for s in reversed(run.steps)
                if s.get("status") == "pending_approval" and not s.get("decision")
            ),
            {},
        )
        note = (
            f"{waiting.get('tool') or 'An outward action'} waits for the person's approval in "
            f"Resana: {link}"
        )
    elif state == "failed":
        note = run.answer or "the run stopped"
    if note:
        status["message"] = {
            "kind": "message",
            "role": "agent",
            "messageId": f"{run.id}-{state}",
            "taskId": run.id,
            "contextId": run.id,
            "parts": [{"kind": "text", "text": note}],
        }
    artifacts: list[dict[str, Any]] = []
    if state == "completed":
        artifacts.append(
            {
                "artifactId": f"{run.id}-answer",
                "name": "answer",
                "parts": [
                    {"kind": "text", "text": run.answer or ""},
                    {
                        "kind": "data",
                        "data": {
                            "link": link,
                            "steps": [
                                {
                                    "n": s.get("n"),
                                    "tool": s.get("tool"),
                                    "class": s.get("class"),
                                    "status": s.get("status"),
                                }
                                for s in run.steps
                            ],
                        },
                    },
                ],
            }
        )
    return {
        "kind": "task",
        "id": run.id,
        "contextId": run.id,
        "status": status,
        "artifacts": artifacts,
        "metadata": {"resana": {"org_id": run.org_id, "link": link}},
    }


def _result(ident: Any, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": ident, "result": result})


def _error(ident: Any, code: int, message: str) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}
    )


def _text(message: dict[str, Any]) -> str:
    parts = message.get("parts") or []
    return " ".join(
        str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("kind") == "text"
    ).strip()


async def _settle(rt: Runtime, run_id: str, user: User) -> CopilotRun:
    deadline = time.monotonic() + BLOCKING_SECONDS
    while True:
        async with rt.sessionmaker() as session:
            run = await copilot.load(session, run_id, user)
        if run.status != "running" or time.monotonic() > deadline:
            return run
        await asyncio.sleep(1)


@router.get("/.well-known/agent-card.json", include_in_schema=False)
async def agent_card(rt: Rt) -> dict[str, Any]:
    return card(rt)


@router.post("/a2a", response_model=None)
async def a2a(
    request: Request, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> Response:
    message: dict[str, Any] = await request.json()
    ident = message.get("id")
    method = str(message.get("method") or "")
    params = message.get("params") or {}
    if who.user is None:
        return _error(ident, -32001, "the copilot acts for a person; sign in with Resana")
    user: User = who.user
    if method == "message/send":
        incoming = params.get("message") or {}
        text = _text(incoming)
        if len(text) < 3:
            return _error(ident, -32602, "send the task as a text part")
        orgs = [str(o) for o in who.claims.get("orgs") or []]
        org_id = await org_scope(session, who, org or (orgs[0] if len(orgs) == 1 else None))
        metadata = params.get("metadata") or {}
        locale = metadata.get("locale")
        if locale not in ("en", "fa"):
            locale = "fa" if PERSIAN.search(text) else "en"
        try:
            run = await copilot.start(
                session,
                rt,
                org_id=org_id,
                user=user,
                goal=text,
                locale=str(locale),
                agent=str(metadata.get("agent") or "") or None,
                skill=str(metadata.get("skill") or "") or None,
            )
        except ProblemError as exc:
            return _error(ident, -32603, exc.detail)
        if (params.get("configuration") or {}).get("blocking"):
            run = await _settle(rt, run.id, user)
        return _result(ident, task(rt, run))
    if method == "tasks/get":
        try:
            run = await copilot.load(session, str(params.get("id") or ""), user)
        except ProblemError:
            return _error(ident, -32001, "task not found")
        return _result(ident, task(rt, run))
    if method == "tasks/cancel":
        return _error(ident, -32002, "a copilot task cannot be canceled; decline its approval")
    return _error(ident, -32601, f"method {method} is not supported")
