import json
import secrets
from typing import Any

import httpx
import pytest
from api_harness import Stack
from fake_services import OUTSIDE_KEY
from test_copilot import ScriptedLlm, _core, _register, _rpc, _wait, call, finish

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

PLAYBOOK = "Always look at job_fake_1 before anything else, then report its title."


def _slug(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3)}"


async def _skill(core: httpx.AsyncClient, slug: str) -> dict[str, Any]:
    res = await core.post(
        "/platform/v1/copilot/skills",
        json={
            "slug": slug,
            "name": "Night shift check",
            "description": "How this company checks its open night shift roles.",
            "instructions": PLAYBOOK,
            "tools": ["fori.list_jobs"],
        },
    )
    assert res.status_code == 201, res.text
    created: dict[str, Any] = res.json()
    return created


async def test_a_company_keeps_its_own_skills_next_to_the_built_in_ones(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    recruiter = await _core(stack, "sara")
    listed = (await owner.get("/platform/v1/copilot/skills?locale=fa")).json()["items"]
    builtin = {s["slug"]: s for s in listed if s["builtin"]}
    assert {"open-a-role", "first-read", "weekly-report", "export-anything"} <= set(builtin)
    assert builtin["weekly-report"]["name"] == "گزارش هفتگی استخدام"
    assert builtin["open-a-role"]["products"] == ["fori", "kadr", "moaref"]
    assert all(s["enabled"] for s in builtin.values())

    slug = _slug("night-shift")
    created = await _skill(owner, slug)
    assert created["builtin"] is False
    assert created["tools"] == ["fori.list_jobs"]
    again = await owner.post(
        "/platform/v1/copilot/skills",
        json={
            "slug": slug,
            "name": "Night shift check",
            "description": "The same slug a second time.",
            "instructions": PLAYBOOK,
        },
    )
    assert again.status_code == 409
    shadow = await owner.post(
        "/platform/v1/copilot/skills",
        json={
            "slug": "first-read",
            "name": "Our first read",
            "description": "Tries to replace a built-in skill.",
            "instructions": PLAYBOOK,
        },
    )
    assert shadow.status_code == 409
    not_admin = await recruiter.post(
        "/platform/v1/copilot/skills",
        json={
            "slug": _slug("mine"),
            "name": "A recruiter's own",
            "description": "Recruiters use skills but do not write them.",
            "instructions": PLAYBOOK,
        },
    )
    assert not_admin.status_code == 403
    bad_tool = await owner.post(
        "/platform/v1/copilot/skills",
        json={
            "slug": _slug("bad"),
            "name": "Bad tools",
            "description": "A tool name that is not a tool name.",
            "instructions": PLAYBOOK,
            "tools": ["not a tool"],
        },
    )
    assert bad_tool.status_code == 422

    edited = await owner.patch(
        f"/platform/v1/copilot/skills/{slug}", json={"name": "Night shift review"}
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "Night shift review"
    locked = await owner.patch(
        "/platform/v1/copilot/skills/first-read", json={"instructions": "x" * 40}
    )
    assert locked.status_code == 409
    off = await owner.patch("/platform/v1/copilot/skills/first-read", json={"enabled": False})
    assert off.status_code == 200, off.text
    assert off.json()["enabled"] is False
    seen = (await recruiter.get("/platform/v1/copilot/skills")).json()["items"]
    assert next(s for s in seen if s["slug"] == "first-read")["enabled"] is False
    on = await owner.patch("/platform/v1/copilot/skills/first-read", json={"enabled": True})
    assert on.json()["enabled"] is True
    assert (await owner.delete("/platform/v1/copilot/skills/first-read")).status_code == 409
    assert (await owner.delete(f"/platform/v1/copilot/skills/{slug}")).status_code == 204
    assert (await owner.delete(f"/platform/v1/copilot/skills/{slug}")).status_code == 404


async def test_the_copilot_loads_a_skill_then_follows_it(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    core = await _core(stack, "sara")
    slug = _slug("night-shift")
    await _skill(owner, slug)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("resana.use_skill", {"skill": slug}, "This is a night shift check"),
            call("fori.list_jobs", {}, "The skill says to look at the job first"),
            finish("Backend developer is the open role."),
            finish("Started from the skill."),
        ]
    )
    try:
        product.calls.clear()
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Check our night shift roles"}
        )
        assert started.status_code == 202, started.text
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["skills"] == [slug]
        assert [s["tool"] for s in run["steps"]] == ["resana.use_skill", "fori.list_jobs"]
        assert run["steps"][0]["result"]["skill"] == slug
        first, second = rt.llm.prompts[0], rt.llm.prompts[1]
        assert "Skills are playbooks" in first
        assert f"- {slug}: How this company checks" in first
        assert PLAYBOOK not in first
        assert "Skills in use, follow them" in second
        assert PLAYBOOK in second
        assert f"- {slug}:" not in second
        assert [c["tool"] for c in product.calls] == ["list_jobs"]

        preset = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Check the night shift", "skill": slug}
        )
        assert preset.status_code == 202, preset.text
        run = await _wait(core, preset.json()["id"], "done", "failed")
        assert run["skills"] == [slug]
        assert PLAYBOOK in rt.llm.prompts[3]

        await owner.patch(f"/platform/v1/copilot/skills/{slug}", json={"enabled": False})
        refused = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Check the night shift", "skill": slug}
        )
        assert refused.status_code == 422
    finally:
        rt.llm = original
        await owner.delete(f"/platform/v1/copilot/skills/{slug}")


async def test_specialists_are_listed_and_a_company_adds_its_own(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    recruiter = await _core(stack, "sara")
    listed = (await recruiter.get("/platform/v1/copilot/agents?locale=fa")).json()["items"]
    builtin = {a["slug"]: a for a in listed if a["builtin"]}
    assert set(builtin) == {
        "recruiter",
        "onboarding",
        "referrals",
        "shifts",
        "sourcer",
        "shop-recruiter",
        "analyst",
    }
    assert builtin["recruiter"]["name"] == "کارشناس جذب"
    assert builtin["analyst"]["read_only"] is True
    assert builtin["shifts"]["products"] == ["fori"]

    skill = _slug("night-shift")
    await _skill(owner, skill)
    slug = _slug("night-crew")
    body = {
        "slug": slug,
        "name": "Night crew lead",
        "description": "Fills the night shift roles of this company's branches.",
        "instructions": "You only work on night shift roles. Check the open job first.",
        "products": ["fori"],
        "skills": [skill],
        "model": "resana-fast",
        "max_steps": 4,
    }
    forbidden = await recruiter.post("/platform/v1/copilot/agents", json=body)
    assert forbidden.status_code == 403
    created = await owner.post("/platform/v1/copilot/agents", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["skills"] == [skill]
    assert created.json()["max_steps"] == 4
    unknown = await owner.post(
        "/platform/v1/copilot/agents",
        json={**body, "slug": _slug("other"), "skills": ["no-such-skill"]},
    )
    assert unknown.status_code == 422
    builtin_slug = await owner.post("/platform/v1/copilot/agents", json={**body, "slug": "analyst"})
    assert builtin_slug.status_code == 409
    edited = await owner.patch(
        f"/platform/v1/copilot/agents/{slug}", json={"model": "default", "max_steps": 6}
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["model"] is None
    assert edited.json()["max_steps"] == 6
    locked = await owner.patch(
        "/platform/v1/copilot/agents/analyst", json={"instructions": "y" * 40}
    )
    assert locked.status_code == 409

    off = await owner.patch("/platform/v1/copilot/agents/analyst", json={"enabled": False})
    assert off.json()["enabled"] is False
    refused = await recruiter.post(
        "/platform/v1/copilot/runs", json={"goal": "How was last week?", "agent": "analyst"}
    )
    assert refused.status_code == 422
    await owner.patch("/platform/v1/copilot/agents/analyst", json={"enabled": True})
    nobody = await recruiter.post(
        "/platform/v1/copilot/runs", json={"goal": "How was last week?", "agent": "nobody"}
    )
    assert nobody.status_code == 422

    automation = await owner.post(
        "/platform/v1/copilot/automations",
        json={
            "name": "Night crew on new applicants",
            "trigger": "fori.application.received",
            "instruction": "Look at the new applicant and say when to invite them.",
            "agent": slug,
        },
    )
    assert automation.status_code == 201, automation.text
    assert automation.json()["agent"] == slug
    ghost = await owner.post(
        "/platform/v1/copilot/automations",
        json={
            "name": "Ghost agent",
            "trigger": "fori.application.received",
            "instruction": "This one names an agent that does not exist.",
            "agent": "ghost",
        },
    )
    assert ghost.status_code == 422
    await owner.delete(f"/platform/v1/copilot/automations/{automation.json()['id']}")
    assert (await owner.delete(f"/platform/v1/copilot/agents/{slug}")).status_code == 204
    assert (await owner.delete("/platform/v1/copilot/agents/analyst")).status_code == 409
    await owner.delete(f"/platform/v1/copilot/skills/{skill}")


async def test_a_specialist_works_inside_its_own_product_only(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    core = await _core(stack, "sara")
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("resana.delegate", {"agent": "analyst", "task": "Tell me about last week"}),
            call("kadr.list_jobs", {}, "Try another product"),
            call("fori.list_jobs", {}, "Stay in Fori"),
            finish("One role is open."),
        ]
    )
    try:
        product.calls.clear()
        started = await core.post(
            "/platform/v1/copilot/runs",
            json={"goal": "Which shift roles are open?", "agent": "shifts"},
        )
        assert started.status_code == 202, started.text
        assert started.json()["agent"] == "shifts"
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        assert [s["status"] for s in run["steps"]] == ["error", "error", "ok"]
        assert "not an available tool" in run["steps"][0]["result"]["error"]
        system = rt.llm.requests[0].system
        assert system.startswith("You are Shift hiring lead, a specialist")
        assert "Never guess a branch" in system
        prompt = rt.llm.prompts[0]
        assert "- fori.list_jobs [read]" in prompt
        assert "resana.delegate" not in prompt
        assert "- kadr." not in prompt
        assert "Your team, reached with" not in prompt
        claims = product.calls[0]["claims"]
        assert claims["agent_id"] == "resana-copilot:shifts"
        assert "agent:shifts" in rt.llm.requests[0].tags
    finally:
        rt.llm = original


async def test_the_copilot_hands_work_to_a_specialist_and_the_person_still_approves(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import Approval, CopilotRun

    product = platform_env["__product"]
    await _register(stack, platform_env)
    core = await _core(stack, "sara")
    rt = platform_env["__app"].state.rt
    original = rt.llm
    task = "Publish the open backend developer job job_fake_1 on the careers site"
    rt.llm = ScriptedLlm(
        [
            call("resana.delegate", {"agent": "shifts", "task": task}, "A job for the shift lead"),
            call("fori.list_jobs", {}, "Find the job"),
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it"),
            finish("Published job_fake_1 on the careers site."),
            finish("The shift hiring lead published the job."),
        ]
    )
    try:
        product.calls.clear()
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Get our backend job published"}
        )
        assert started.status_code == 202, started.text
        run_id = started.json()["id"]
        run = await _wait(core, run_id, "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert "Your team, reached with resana.delegate" in rt.llm.prompts[0]
        assert "You lead a team of specialist agents" in rt.llm.requests[0].system
        assert "- shifts: Works in Fori" in rt.llm.prompts[0]
        step = run["steps"][0]
        assert step["tool"] == "resana.delegate"
        assert step["status"] == "pending_approval"
        assert step["approval_id"] == run["pending_approval_id"]
        child = run["children"][0]
        assert child["id"] == step["child_run_id"]
        assert child["agent"] == "shifts"
        assert child["parent_id"] == run_id
        assert child["goal"] == task
        assert child["status"] == "waiting_approval"
        assert [s["tool"] for s in child["steps"]] == ["fori.list_jobs", "fori.publish_job"]
        assert rt.llm.requests[1].system.startswith("You are Shift hiring lead")
        assert [c["tool"] for c in product.calls] == ["list_jobs"]
        listed = (await core.get("/platform/v1/copilot/runs")).json()["items"]
        assert child["id"] not in [r["id"] for r in listed]
        assert listed[0]["id"] == run_id

        decided = await core.post(
            f"/platform/v1/copilot/runs/{run_id}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run_id, "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "The shift hiring lead published the job."
        assert run["pending_approval_id"] is None
        step = run["steps"][0]
        assert step["status"] == "ok"
        assert step["result"]["agent"] == "shifts"
        assert step["result"]["answer"] == "Published job_fake_1 on the careers site."
        assert step["result"]["steps"] == [
            {"tool": "fori.list_jobs", "status": "ok"},
            {"tool": "fori.publish_job", "status": "ok"},
        ]
        child = run["children"][0]
        assert child["status"] == "done"
        assert child["steps"][1]["decision"] == "approved"
        assert child["steps"][2]["approved_retry"] is True
        assert [c["tool"] for c in product.calls] == ["list_jobs", "publish_job"]
        assert "Published job_fake_1 on the careers site." in rt.llm.prompts[-1]
        async with stack.prt.sessionmaker() as session:
            approval = await session.get(Approval, step["approval_id"])
            assert approval is not None
            assert approval.status == "executed"
            assert approval.agent == "resana-copilot:shifts"
            stored = await session.get(CopilotRun, child["id"])
            assert stored is not None
            assert stored.automation_id is None
    finally:
        rt.llm = original


async def test_hand_overs_are_checked_and_bounded(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    core = await _core(stack, "sara")
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("resana.delegate", {"agent": "ghost", "task": "Do something for me please"}),
            call("resana.delegate", {"agent": "shifts", "task": "short"}),
            call("resana.delegate", {"agent": "shifts", "task": "List the open roles, one"}),
            finish("one"),
            call("resana.delegate", {"agent": "shifts", "task": "List the open roles, two"}),
            finish("two"),
            call("resana.delegate", {"agent": "shifts", "task": "List the open roles, three"}),
            finish("three"),
            call("resana.delegate", {"agent": "shifts", "task": "List the open roles, four"}),
            finish("four"),
            call("resana.delegate", {"agent": "shifts", "task": "List the open roles, five"}),
            finish("That is as far as the hand-overs go."),
        ]
    )
    try:
        product.calls.clear()
        owner = await _core(stack, "negar")
        saved = await owner.put(
            "/platform/v1/copilot/settings",
            json={"autonomy": "ask", "products": [], "max_steps": 12, "instructions": ""},
        )
        assert saved.status_code == 200, saved.text
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Keep asking the shift lead"}
        )
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        statuses = [s["status"] for s in run["steps"]]
        assert statuses == ["error", "error", "ok", "ok", "ok", "ok", "error"]
        assert "not a specialist" in run["steps"][0]["result"]["error"]
        assert "full sentence" in run["steps"][1]["result"]["error"]
        assert "at most 4 hand-overs" in run["steps"][6]["result"]["error"]
        assert len(run["children"]) == 4
        assert [c["answer"] for c in run["children"]] == ["one", "two", "three", "four"]
        assert product.calls == []
    finally:
        rt.llm = original
        await owner.put(
            "/platform/v1/copilot/settings",
            json={"autonomy": "ask", "products": [], "max_steps": 8, "instructions": ""},
        )


async def test_other_agents_get_skills_as_prompts_and_the_company_as_resources(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    core = await _core(stack, "sara")
    slug = _slug("night-shift")
    await _skill(owner, slug)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [call("fori.list_jobs", {}, "Look at the open roles"), finish("One role is open.")]
    )
    try:
        hello = await _rpc(core, "initialize", {"protocolVersion": "2025-06-18"})
        assert set(hello["capabilities"]) == {"tools", "prompts", "resources"}
        prompts = {p["name"]: p for p in (await _rpc(core, "prompts/list", {}))["prompts"]}
        assert prompts[slug]["title"] == "Night shift check"
        assert prompts[slug]["arguments"][0]["name"] == "goal"
        assert "weekly-report" in prompts
        got = await _rpc(
            core, "prompts/get", {"name": slug, "arguments": {"goal": "Check tonight's roles"}}
        )
        text = got["messages"][0]["content"]["text"]
        assert PLAYBOOK in text
        assert text.endswith("Goal: Check tonight's roles")
        missing = await core.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 7, "method": "prompts/get", "params": {"name": "nope"}},
        )
        assert missing.json()["error"]["code"] == -32602

        resources = {r["uri"]: r for r in (await _rpc(core, "resources/list", {}))["resources"]}
        assert {"resana://company", "resana://insights/30d", "resana://agents"} <= set(resources)
        assert resources[f"resana://skills/{slug}"]["mimeType"] == "text/markdown"
        company = await _rpc(core, "resources/read", {"uri": "resana://company"})
        profile = json.loads(company["contents"][0]["text"])
        assert profile["org_id"] == stack.org
        assert "preferences" in profile
        roster = await _rpc(core, "resources/read", {"uri": "resana://agents"})
        agents = {a["agent"] for a in json.loads(roster["contents"][0]["text"])["agents"]}
        assert {"shifts", "analyst"} <= agents
        numbers = await _rpc(core, "resources/read", {"uri": "resana://insights/30d"})
        assert json.loads(numbers["contents"][0]["text"])["days"] == 30
        playbook = await _rpc(core, "resources/read", {"uri": f"resana://skills/{slug}"})
        assert PLAYBOOK in playbook["contents"][0]["text"]
        absent = await core.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 8,
                "method": "resources/read",
                "params": {"uri": "resana://skills/nope"},
            },
        )
        assert absent.json()["error"]["code"] == -32002

        tools = {t["name"]: t for t in (await _rpc(core, "tools/list", {}))["tools"]}
        assert slug in tools["resana.use_skill"]["inputSchema"]["properties"]["skill"]["enum"]
        assert "shifts" in tools["resana.delegate"]["inputSchema"]["properties"]["agent"]["enum"]
        loaded = await _rpc(
            core, "tools/call", {"name": "resana.use_skill", "arguments": {"skill": slug}}
        )
        assert loaded["structuredContent"]["result"]["instructions"] == PLAYBOOK

        product.calls.clear()
        handed = await _rpc(
            core,
            "tools/call",
            {
                "name": "resana.delegate",
                "arguments": {"agent": "shifts", "task": "List the open roles at our branch"},
            },
        )
        outcome = handed["structuredContent"]
        assert outcome["status"] == "ok", outcome
        assert outcome["result"]["agent"] == "shifts"
        assert outcome["result"]["answer"] == "One role is open."
        assert "/copilot?run=cop_" in outcome["result"]["link"]
        assert [c["tool"] for c in product.calls] == ["list_jobs"]
    finally:
        rt.llm = original
        await owner.delete(f"/platform/v1/copilot/skills/{slug}")


async def test_an_outside_mcp_server_joins_the_catalog_under_the_same_rules(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import McpConnector
    from kadr_platform.services import mcp_gateway

    outside = platform_env["__outside"]
    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    core = await _core(stack, "sara")
    slug = f"pay{secrets.token_hex(3)}"
    body = {
        "slug": slug,
        "name": "Pay scale",
        "url": platform_env["__outside_url"],
        "header_name": "X-Api-Key",
        "secret": OUTSIDE_KEY,
        "trust": "reads",
    }
    assert (await core.post("/platform/v1/copilot/connectors", json=body)).status_code == 403
    for wrong in (
        {**body, "slug": "fori"},
        {**body, "slug": "resana"},
    ):
        assert (await owner.post("/platform/v1/copilot/connectors", json=wrong)).status_code == 409
    for invalid in (
        {**body, "slug": "Pay Scale"},
        {**body, "url": "ftp://example.com/mcp"},
        {**body, "url": "https://user:pass@example.com/mcp"},
        {**body, "header_name": "Host"},
    ):
        refused = await owner.post("/platform/v1/copilot/connectors", json=invalid)
        assert refused.status_code == 422, refused.text

    created = await owner.post("/platform/v1/copilot/connectors", json=body)
    assert created.status_code == 201, created.text
    view = created.json()
    assert view["has_secret"] is True
    assert OUTSIDE_KEY not in created.text
    assert {t["name"]: t["class"] for t in view["tools"]} == {
        "lookup_salary": "read",
        "postMessage": "outward",
    }
    assert view["last_error"] is None
    assert outside.initialized >= 1
    async with stack.prt.sessionmaker() as session:
        row = await session.get(McpConnector, view["id"])
        assert row is not None
        assert row.secret is not None
        assert row.secret.startswith("v1.")
        assert OUTSIDE_KEY not in row.secret

    tools = {t["name"]: t for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]}
    assert tools[f"{slug}.lookup_salary"]["class"] == "read"
    assert tools[f"{slug}.postMessage"]["class"] == "outward"
    assert tools[f"{slug}.lookup_salary"]["description"].startswith("[Pay scale, outside Resana]")

    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call(f"{slug}.lookup_salary", {"role": "Barista"}, "What does a barista earn?"),
            call(f"{slug}.postMessage", {"text": "Barista pay is 48M"}, "Tell the team"),
            finish("Posted the median pay to the team."),
        ]
    )
    try:
        outside.calls.clear()
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Share barista pay with the team"}
        )
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert run["steps"][0]["result"]["median_toman"] == 48_000_000
        assert [c["tool"] for c in outside.calls] == ["lookup_salary"]
        await core.post(
            f"/platform/v1/copilot/runs/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert [c["tool"] for c in outside.calls] == ["lookup_salary", "postMessage"]
        assert run["steps"][2]["result"] == {"posted": True, "id": "msg_1"}
    finally:
        rt.llm = original

    careful = await owner.patch(f"/platform/v1/copilot/connectors/{slug}", json={"trust": "ask"})
    assert careful.status_code == 200, careful.text
    tools = {t["name"]: t for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]}
    assert tools[f"{slug}.lookup_salary"]["class"] == "outward"
    asked = await _rpc(
        core, "tools/call", {"name": f"{slug}.lookup_salary", "arguments": {"role": "Cashier"}}
    )
    assert asked["structuredContent"]["status"] == "pending_approval"

    saved = await owner.put(
        "/platform/v1/copilot/settings",
        json={
            "autonomy": "ask",
            "products": [],
            "max_steps": 8,
            "instructions": "",
            "tool_rules": {f"{slug}.postMessage": "off"},
        },
    )
    assert saved.status_code == 200, saved.text
    names = {t["name"] for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]}
    assert f"{slug}.postMessage" not in names
    await owner.put(
        "/platform/v1/copilot/settings",
        json={"autonomy": "ask", "products": [], "max_steps": 8, "instructions": ""},
    )

    outside.down = True
    try:
        failed = await owner.post(f"/platform/v1/copilot/connectors/{slug}/refresh")
        assert failed.status_code == 200, failed.text
        assert "503" in failed.json()["last_error"]
        assert len(failed.json()["tools"]) == 2
    finally:
        outside.down = False
    wrong_key = await owner.patch(
        f"/platform/v1/copilot/connectors/{slug}", json={"secret": "not-the-key"}
    )
    assert wrong_key.status_code == 200
    refreshed = await owner.post(f"/platform/v1/copilot/connectors/{slug}/refresh")
    assert "401" in refreshed.json()["last_error"]
    assert (await core.post(f"/platform/v1/copilot/connectors/{slug}/refresh")).status_code == 403

    assert (await owner.delete(f"/platform/v1/copilot/connectors/{slug}")).status_code == 204
    mcp_gateway.clear_cache()
    names = {t["name"] for t in (await core.get("/platform/v1/copilot/tools")).json()["items"]}
    assert not any(name.startswith(f"{slug}.") for name in names)
    assert (await owner.delete(f"/platform/v1/copilot/connectors/{slug}")).status_code == 404


async def test_the_agents_page_lists_the_team_and_lets_admins_change_it(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    await _register(stack, platform_env)
    owner = stack.people["negar"].browser
    page = await owner.get("/agents?lang=en")
    assert page.status_code == 200, page.text
    assert "Shift hiring lead" in page.text
    assert "Hiring analyst" in page.text
    assert 'data-new="agent"' in page.text
    assert "onchange=" not in page.text
    persian = await owner.get("/agents?tab=skills&lang=fa")
    assert "گزارش هفتگی استخدام" in persian.text
    assert 'dir="rtl"' in persian.text
    empty = await owner.get("/agents?tab=connectors&lang=en")
    assert "No outside tools yet" in empty.text

    csrf = owner.cookies.get("resana_csrf") or ""
    headers = {"X-CSRF-Token": csrf, "Accept": "application/json"}
    slug = _slug("web-skill")
    created = await owner.post(
        "/agents/api/skills",
        json={
            "org_id": stack.org,
            "slug": slug,
            "name": "Web made skill",
            "description": "Made from the page by an admin of the company.",
            "instructions": PLAYBOOK,
            "tools": ["fori.list_jobs"],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    shown = await owner.get("/agents?tab=skills&lang=en")
    assert "Web made skill" in shown.text
    assert f"/copilot?org={stack.org}&skill={slug}" in shown.text
    invalid = await owner.post(
        "/agents/api/skills",
        json={
            "org_id": stack.org,
            "slug": "x",
            "name": "x",
            "description": "x",
            "instructions": "x",
        },
        headers=headers,
    )
    assert invalid.status_code == 422
    assert "slug" in invalid.json()["detail"]
    forged = await owner.post(
        "/agents/api/skills",
        json={"org_id": stack.org, "slug": _slug("forged"), "name": "Forged skill"},
        headers={"X-CSRF-Token": "not-the-token", "Accept": "application/json"},
    )
    assert forged.status_code == 403
    toggled = await owner.patch(
        "/agents/api/agents/analyst", json={"org_id": stack.org, "enabled": False}, headers=headers
    )
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["enabled"] is False
    await owner.patch(
        "/agents/api/agents/analyst", json={"org_id": stack.org, "enabled": True}, headers=headers
    )
    removed = await owner.delete(f"/agents/api/skills/{slug}?org={stack.org}", headers=headers)
    assert removed.status_code == 204

    recruiter = stack.people["sara"].browser
    plain = await recruiter.get("/agents?lang=en")
    assert plain.status_code == 200
    assert "Shift hiring lead" in plain.text
    assert 'data-new="agent"' not in plain.text
    denied = await recruiter.post(
        "/agents/api/skills",
        json={
            "org_id": stack.org,
            "slug": _slug("mine"),
            "name": "Recruiter skill",
            "description": "Recruiters cannot add skills for the company.",
            "instructions": PLAYBOOK,
        },
        headers={
            "X-CSRF-Token": recruiter.cookies.get("resana_csrf") or "",
            "Accept": "application/json",
        },
    )
    assert denied.status_code == 403
    picker = await recruiter.get("/copilot?lang=en&agent=shifts")
    assert '<option value="shifts" selected>' in picker.text
    async with stack.browser() as anonymous:
        gate = await anonymous.get("/agents")
        assert gate.status_code == 303
        assert gate.headers["location"].startswith("/signin?next=")


async def test_a_large_catalog_goes_on_a_shelf_and_a_write_waits_until_it_was_read(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.agentic import prompting

    product = platform_env["__product"]
    await _register(stack, platform_env)
    core = await _core(stack, "sara")
    rt = platform_env["__app"].state.rt
    original = rt.llm
    monkeypatch.setattr(prompting, "CATALOG_BUDGET", 400)
    rt.llm = ScriptedLlm(
        [
            call("fori.create_job", {"title": "Night barista"}, "Create it straight away"),
            call("fori.list_jobs", {}, "Look at what is open"),
            call("resana.load_tools", {"names": ["fori.publish_job", "nope.tool"]}, "Read these"),
            call("resana.load_tools", {"names": ["nope.tool"]}, "And this one"),
            call("fori.create_job", {"title": "Night barista"}, "Now I know the arguments"),
            finish("Created the draft."),
        ]
    )
    try:
        product.calls.clear()
        started = await core.post(
            "/platform/v1/copilot/runs", json={"goal": "Open a night barista role"}
        )
        assert started.status_code == 202, started.text
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        steps = run["steps"]
        assert [(s["tool"], s["status"]) for s in steps] == [
            ("fori.create_job", "needs_arguments"),
            ("fori.list_jobs", "ok"),
            ("resana.load_tools", "ok"),
            ("resana.load_tools", "error"),
            ("fori.create_job", "ok"),
        ]
        assert steps[0]["result"]["note"].startswith("Nothing was done")
        assert "fori.create_job [write]" in steps[0]["result"]["tool"]
        assert steps[2]["result"]["loaded"] == ["fori.publish_job"]
        assert steps[2]["result"]["unknown"] == ["nope.tool"]
        assert [c["tool"] for c in product.calls] == ["list_jobs", "create_job"]

        first, second, fourth = rt.llm.prompts[0], rt.llm.prompts[1], rt.llm.prompts[3]
        ready, shelf = first.split("The shelf:")
        assert "- resana.load_tools [read]" in ready
        assert "fori.create_job" not in ready
        assert "- fori.create_job [write] create_job of fori" in shelf
        assert "- fori.create_job [write]" in second.split("The shelf:")[0]
        assert "- fori.publish_job [outward]" in fourth.split("The shelf:")[0]
        assert "- fori.publish_job [outward]" in second.split("The shelf:")[1]
    finally:
        rt.llm = original
        await core.aclose()
