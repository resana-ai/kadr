import json
import time
from types import SimpleNamespace
from typing import Any

import anyio
import httpx
import pytest
from api_harness import Stack
from sqlalchemy import select

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

MANIFEST: dict[str, Any] = {
    "name_en": "Fori",
    "name_fa": "فوری",
    "dsr": False,
    "scopes": ["fori.jobs:read", "fori.jobs:write", "fori.handoffs:read", "fori.handoffs:write"],
    "agent_scopes": ["fori.jobs:read", "fori.jobs:write"],
    "actions": {
        "list_jobs": "read",
        "create_job": "write",
        "publish_job": "outward",
        "reject_candidate": "critical",
        "send_offer": "critical",
        "list_slots": "read",
    },
}


class ScriptedLlm:
    configured = True

    def __init__(self, steps: list[dict[str, Any]]) -> None:
        self.steps = steps
        self.prompts: list[str] = []
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> Any:
        self.prompts.append(request.user)
        self.requests.append(request)
        return SimpleNamespace(
            output=self.steps.pop(0),
            model="scripted",
            provider="test",
            input_tokens=1,
            output_tokens=1,
        )


def call(tool: str, arguments: dict[str, Any], thought: str = "") -> dict[str, Any]:
    return {
        "thought": thought or f"use {tool}",
        "action": "call_tool",
        "tool": tool,
        "arguments_json": json.dumps(arguments),
        "message": "",
    }


def finish(message: str) -> dict[str, Any]:
    return {"thought": "", "action": "finish", "tool": "", "arguments_json": "", "message": message}


async def _register(stack: Stack, platform_env: dict[str, Any]) -> None:
    from kadr_platform.services import mcp_gateway

    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        token = (
            await http.post(
                "/oauth/token",
                data={"grant_type": "client_credentials", "scope": "platform"},
                auth=("fori", "fori-dev-secret"),
            )
        ).json()["access_token"]
        manifest = {
            **MANIFEST,
            "gateway": {
                "base_url": platform_env["__product_url"],
                "hires": "/internal/v1/hires/{ref}",
                "handoffs": "/internal/v1/handoffs",
            },
        }
        res = await http.put(
            "/platform/v1/products/fori",
            json=manifest,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200, res.text
    mcp_gateway.clear_cache()


async def _core(stack: Stack, person: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=stack.platform_url,
        headers={"Authorization": f"Bearer {await stack.token(person)}", "X-Resana-Org": stack.org},
        timeout=30,
    )


async def _wait(core: httpx.AsyncClient, run_id: str, *statuses: str) -> dict[str, Any]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run: dict[str, Any] = (await core.get(f"/platform/v1/copilot/runs/{run_id}")).json()
        if run["status"] in statuses:
            return run
        await anyio.sleep(0.2)
    raise AssertionError(f"run {run_id} never reached {statuses}: {run}")


async def test_copilot_works_across_products_and_waits_for_a_person(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import Approval

    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("fori.list_jobs", {"status": "open"}, "Find the open job first"),
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it on the careers site"),
            call("fori.reject_candidate", {"application_id": "app_1"}, "Prepare the rejection"),
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish again"),
            finish("Published the job and prepared a rejection draft for you."),
        ]
    )
    try:
        core = await _core(stack, "sara")
        tools = {
            t["name"]: t for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]
        }
        assert tools["fori.publish_job"]["class"] == "outward"
        assert tools["fori.reject_candidate"]["class"] == "critical"
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Publish our backend job", "locale": "en"}
        )
        assert started.status_code == 202, started.text
        run_id = started.json()["id"]
        run = await _wait(core, run_id, "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert [s["status"] for s in run["steps"]] == ["ok", "pending_approval"]
        assert [c["tool"] for c in product.calls] == ["list_jobs"]
        claims = product.calls[0]["claims"]
        assert claims["sub"] == stack.uid("sara")
        assert claims["resana_actor"] == "agent"
        assert claims["act"] == {"sub": "resana-copilot"}
        assert "fori" in claims["aud"]
        assert product.calls[0]["org"] == stack.org

        other = await _core(stack, "leila")
        foreign = await other.post(
            f"/platform/v1/copilot/runs/{run_id}/decisions",
            json={"approval_id": "apv_unknown", "decision": "approve"},
        )
        assert foreign.status_code == 409
        decided = await core.post(
            f"/platform/v1/copilot/runs/{run_id}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run_id, "done", "failed")
        assert run["status"] == "done", run
        assert [c["tool"] for c in product.calls] == [
            "list_jobs",
            "publish_job",
            "reject_candidate",
        ]
        assert [s["status"] for s in run["steps"]] == [
            "ok",
            "pending_approval",
            "ok",
            "requires_human",
            "skipped",
        ]
        assert run["steps"][4]["result"] == {"note": "already done in step 3"}
        assert run["steps"][1]["decision"] == "approved"
        assert run["steps"][2]["approved_retry"] is True
        assert run["steps"][3]["result"]["confirm_url"].endswith("drf_1")
        assert run["answer"].startswith("Published the job")
        async with stack.prt.sessionmaker() as session:
            approval = await session.get(Approval, run["steps"][1]["approval_id"])
            assert approval is not None
            assert approval.status == "executed"
            assert approval.subject == stack.uid("sara")
        listed = (await core.get("/platform/v1/copilot/runs")).json()["items"]
        assert listed[0]["id"] == run_id
    finally:
        rt.llm = original


async def _rpc(core: httpx.AsyncClient, method: str, params: dict[str, Any]) -> dict[str, Any]:
    res = await core.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    )
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    result = body["result"]
    assert isinstance(result, dict)
    return result


async def test_one_mcp_url_serves_every_product_and_keeps_people_in_charge(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    core = await _core(stack, "sara")
    hello = await _rpc(core, "initialize", {"protocolVersion": "2025-06-18"})
    assert hello["serverInfo"]["name"] == "resana"
    listed = {t["name"]: t for t in (await _rpc(core, "tools/list", {}))["tools"]}
    assert listed["fori.reject_candidate"]["annotations"]["destructiveHint"] is True
    assert listed["fori.list_jobs"]["annotations"]["readOnlyHint"] is True

    created = await _rpc(
        core, "tools/call", {"name": "fori.create_job", "arguments": {"title": "QA"}}
    )
    assert created["structuredContent"]["status"] == "ok"
    waiting = await _rpc(
        core, "tools/call", {"name": "fori.publish_job", "arguments": {"job_id": "job_fake_2"}}
    )
    assert waiting["structuredContent"]["status"] == "pending_approval"
    assert waiting["structuredContent"]["approval_id"].startswith("apv_")
    assert [c["tool"] for c in product.calls] == ["create_job"]
    assert product.calls[0]["claims"]["act"]["sub"].startswith("mcp:")
    unknown = await _rpc(core, "tools/call", {"name": "fori.drop_tables", "arguments": {}})
    assert unknown["isError"] is True

    recruiter = await core.put("/platform/v1/copilot/settings", json={"autonomy": "trusted"})
    assert recruiter.status_code == 403
    owner = await _core(stack, "negar")
    trusted = await owner.put(
        "/platform/v1/copilot/settings",
        json={"autonomy": "trusted", "max_steps": 6, "instructions": "Careers site only."},
    )
    assert trusted.status_code == 200, trusted.text
    assert trusted.json()["autonomy"] == "trusted"
    try:
        direct = await _rpc(
            core, "tools/call", {"name": "fori.publish_job", "arguments": {"job_id": "job_fake_3"}}
        )
        assert direct["structuredContent"]["status"] == "ok"
        assert product.calls[-1]["arguments"] == {"job_id": "job_fake_3"}
        async with httpx.AsyncClient(base_url=stack.platform_url) as http:
            service = (
                await http.post(
                    "/oauth/token",
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=("fori", "fori-dev-secret"),
                )
            ).json()["access_token"]
            policy = await http.post(
                "/platform/v1/policies/check",
                json={"agent": "resana-copilot", "action": "publish_job", "org_id": stack.org},
                headers={"Authorization": f"Bearer {service}"},
            )
        assert policy.json()["decision"] == "allow"
    finally:
        reset = await owner.put("/platform/v1/copilot/settings", json={"autonomy": "ask"})
        assert reset.status_code == 200


async def test_company_rules_model_choice_and_a_grounded_briefing(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    rt = platform_env["__app"].state.rt
    original = rt.llm
    owner = await _core(stack, "negar")
    core = await _core(stack, "sara")
    try:
        saved = await owner.put(
            "/platform/v1/copilot/settings",
            json={
                "model": "resana-reasoning",
                "tool_rules": {
                    "fori.create_job": "ask",
                    "fori.reject_candidate": "off",
                    "fori.list_jobs": "default",
                },
            },
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["model"] == "resana-reasoning"
        assert saved.json()["tool_rules"] == {
            "fori.create_job": "ask",
            "fori.reject_candidate": "off",
        }
        assert saved.json()["autonomy"] == "ask"
        bad = await owner.put(
            "/platform/v1/copilot/settings", json={"tool_rules": {"fori.create_job": "always"}}
        )
        assert bad.status_code == 422

        tools = {
            t["name"]: t for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]
        }
        assert tools["fori.create_job"]["class"] == "outward"
        assert "fori.reject_candidate" not in tools
        listed = {t["name"] for t in (await _rpc(core, "tools/list", {}))["tools"]}
        assert "fori.reject_candidate" not in listed
        off = await _rpc(
            core,
            "tools/call",
            {"name": "fori.reject_candidate", "arguments": {"application_id": "app_1"}},
        )
        assert off["isError"] is True
        held = await _rpc(
            core, "tools/call", {"name": "fori.create_job", "arguments": {"title": "Barista"}}
        )
        assert held["structuredContent"]["status"] == "pending_approval"
        assert product.calls == []
        async with httpx.AsyncClient(base_url=stack.platform_url) as http:
            service = (
                await http.post(
                    "/oauth/token",
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=("fori", "fori-dev-secret"),
                )
            ).json()["access_token"]
            decisions = {
                action: (
                    await http.post(
                        "/platform/v1/policies/check",
                        json={"agent": "resana-copilot", "action": action, "org_id": stack.org},
                        headers={"Authorization": f"Bearer {service}"},
                    )
                ).json()["decision"]
                for action in ("create_job", "reject_candidate", "list_jobs")
            }
        assert decisions == {
            "create_job": "approval",
            "reject_candidate": "deny",
            "list_jobs": "allow",
        }

        llm = ScriptedLlm(
            [
                {
                    "headline": "One open job is waiting for its first candidates.",
                    "items": [
                        {
                            "product": "Fori",
                            "title": "Backend developer",
                            "detail": "The only open job has no candidates yet.",
                            "goal": "Share the backend developer job with our referral program",
                        },
                        {"product": "nowhere", "title": "Odd", "detail": "x", "goal": "Look"},
                        {"product": "fori", "title": "No goal", "detail": "x", "goal": ""},
                    ],
                },
                {
                    "headline": "Fori has one open job.",
                    "items": [
                        {
                            "product": "fori",
                            "title": "Backend developer",
                            "detail": "Still waiting for candidates.",
                            "goal": "Find candidates for the backend developer job",
                        }
                    ],
                },
            ]
        )
        rt.llm = llm
        first = await core.get("/platform/v1/copilot/briefing", params={"refresh": "true"})
        assert first.status_code == 200, first.text
        brief = first.json()
        assert brief["cached"] is False
        assert brief["sources"] == ["fori.list_jobs"]
        assert [i["product"] for i in brief["items"]] == ["fori", ""]
        assert brief["headline"].startswith("One open job")
        assert "job_fake_1" in llm.prompts[0]
        assert llm.requests[0].prefer == "resana-reasoning"
        assert f"org:{stack.org}" in llm.requests[0].tags
        assert llm.requests[0].end_user == stack.org
        assert [c["tool"] for c in product.calls] == ["list_jobs"]
        again = (await core.get("/platform/v1/copilot/briefing")).json()
        assert again["cached"] is True
        assert again["items"] == brief["items"]
        assert len(llm.requests) == 1
        scoped = await core.get("/platform/v1/copilot/briefing", params={"product": "fori"})
        assert scoped.status_code == 200, scoped.text
        assert scoped.json()["cached"] is False
        assert scoped.json()["sources"] == ["fori.list_jobs"]
        assert scoped.json()["headline"] == "Fori has one open job."
        assert "fori" in llm.requests[1].system.lower()
        elsewhere = await core.get("/platform/v1/copilot/briefing", params={"product": "kadr"})
        assert elsewhere.status_code == 200, elsewhere.text
        assert elsewhere.json()["sources"] == []
        assert elsewhere.json()["items"] == []
        assert len(llm.requests) == 2
        odd = await core.get("/platform/v1/copilot/briefing", params={"product": "Not a product"})
        assert odd.status_code == 422
    finally:
        rt.llm = original
        reset = await owner.put(
            "/platform/v1/copilot/settings", json={"model": "resana-chat", "tool_rules": {}}
        )
        assert reset.status_code == 200


async def test_automations_turn_product_events_into_agent_runs(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_common.events import CloudEvent
    from kadr_platform.models import CopilotRun, Notification
    from kadr_platform.workers import events

    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    rt = stack.prt
    original = rt.llm
    owner = await _core(stack, "negar")
    recruiter = await _core(stack, "sara")
    body = {
        "name": "First look at applicants",
        "trigger": "fori.application.received",
        "instruction": "Read the new application and tell me which job it is for.",
        "locale": "en",
    }
    denied = await recruiter.post("/platform/v1/copilot/automations", json=body)
    assert denied.status_code == 403
    bad = await owner.post("/platform/v1/copilot/automations", json={**body, "trigger": "nope"})
    assert bad.status_code == 422
    created = await owner.post("/platform/v1/copilot/automations", json=body)
    assert created.status_code == 201, created.text
    automation = created.json()
    listed = (await owner.get("/platform/v1/copilot/automations")).json()
    assert [a["id"] for a in listed["items"]] == [automation["id"]]
    assert any(t["type"] == "kadr.candidate.hired" for t in listed["triggers"])
    assert {r["trigger"] for r in listed["recipes"]} >= {"kadr.application.received"}
    rt.llm = ScriptedLlm(
        [call("fori.list_jobs", {"status": "open"}), finish("It is for the backend developer job.")]
    )
    try:
        event = CloudEvent(
            source="fori",
            type="fori.application.received",
            tenantid=stack.org,
            subject="app_77",
            data={"application_id": "app_77", "job_id": "job_fake_1"},
        )
        await events.handle(rt, "fori.application", event)
        await events.handle(rt, "fori.application", event)
        await events.handle(
            rt,
            "fori.application",
            CloudEvent(source="fori", type="fori.application.received", tenantid="org_other"),
        )
        async with rt.sessionmaker() as session:
            runs = (
                await session.scalars(
                    select(CopilotRun).where(CopilotRun.automation_id == automation["id"])
                )
            ).all()
        assert len(runs) == 1
        run = await _wait(owner, runs[0].id, "done", "failed")
        assert run["status"] == "done", run
        assert run["automation_id"] == automation["id"]
        assert "Read the new application" in run["goal"]
        assert "app_77" in run["goal"]
        assert [s["tool"] for s in run["steps"]] == ["fori.list_jobs"]
        assert product.calls[0]["claims"]["sub"] == stack.uid("negar")
        async with rt.sessionmaker() as session:
            notes = (
                await session.scalars(
                    select(Notification).where(
                        Notification.user_id == stack.uid("negar"),
                        Notification.kind == "copilot_done",
                    )
                )
            ).all()
        assert notes
        assert "First look at applicants" in (notes[-1].body or "")
        paused = await owner.patch(
            f"/platform/v1/copilot/automations/{automation['id']}", json={"enabled": False}
        )
        assert paused.json()["enabled"] is False
        assert paused.json()["runs"] == 1
        await events.handle(
            rt,
            "fori.application",
            CloudEvent(
                source="fori",
                type="fori.application.received",
                tenantid=stack.org,
                data={"application_id": "app_78"},
            ),
        )
        async with rt.sessionmaker() as session:
            total = (
                await session.scalars(
                    select(CopilotRun.id).where(CopilotRun.automation_id == automation["id"])
                )
            ).all()
        assert len(total) == 1
    finally:
        rt.llm = original
        gone = await owner.delete(f"/platform/v1/copilot/automations/{automation['id']}")
        assert gone.status_code == 204


async def test_other_agents_hand_tasks_to_the_copilot_over_a2a(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [call("fori.list_jobs", {"status": "open"}), finish("One open job: Backend developer.")]
    )
    try:
        async with httpx.AsyncClient(base_url=stack.platform_url) as anonymous:
            card = (await anonymous.get("/.well-known/agent-card.json")).json()
            assert card["name"] == "Resana Copilot"
            assert card["url"].endswith("/a2a")
            assert card["skills"][0]["id"] == "hiring-work"
            assert "resana" in card["securitySchemes"]
            refused = await anonymous.post(
                "/a2a", json={"jsonrpc": "2.0", "id": 1, "method": "tasks/get", "params": {}}
            )
            assert refused.status_code == 401
        core = await _core(stack, "sara")
        sent = await core.post(
            "/a2a",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "message/send",
                "params": {
                    "message": {
                        "role": "user",
                        "messageId": "m1",
                        "parts": [{"kind": "text", "text": "Which jobs are open?"}],
                    },
                    "configuration": {"blocking": True},
                },
            },
        )
        assert sent.status_code == 200, sent.text
        done = sent.json()["result"]
        assert done["kind"] == "task"
        assert done["status"]["state"] == "completed", done
        assert done["artifacts"][0]["parts"][0]["text"].startswith("One open job")
        assert done["artifacts"][0]["parts"][1]["data"]["steps"][0]["tool"] == "fori.list_jobs"
        again = (
            await core.post(
                "/a2a",
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tasks/get",
                    "params": {"id": done["id"]},
                },
            )
        ).json()["result"]
        assert again["id"] == done["id"]
        other = await _core(stack, "ali")
        hidden = (
            await other.post(
                "/a2a",
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tasks/get",
                    "params": {"id": done["id"]},
                },
            )
        ).json()
        assert hidden["error"]["code"] == -32001
        unknown = (
            await core.post(
                "/a2a",
                json={"jsonrpc": "2.0", "id": 4, "method": "tasks/resubscribe", "params": {}},
            )
        ).json()
        assert unknown["error"]["code"] == -32601
    finally:
        rt.llm = original


async def test_the_copilot_page_opens_from_every_product(stack: Stack) -> None:
    browser = stack.people["negar"].browser
    page = await browser.get("/copilot?from=pazira&lang=en&goal=Who%20starts%20this%20month%3F")
    assert page.status_code == 200, page.text[:300]
    assert "Opened from Pazira" in page.text
    assert "Who starts this month?</textarea>" in page.text
    assert page.text.index(
        "Who starts this month, and what is still missing for them?"
    ) < page.text.index("Create a senior backend developer job in Tehran")
    plain = await browser.get("/copilot?lang=fa")
    assert plain.status_code == 200
    assert "باز شده از" not in plain.text
    async with stack.browser() as anonymous:
        signin = await anonymous.get("/copilot?from=fori&lang=en")
    assert signin.status_code in (302, 303)
    assert "from%3Dfori" in signin.headers["location"]
