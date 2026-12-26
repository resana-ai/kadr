import json
from typing import Any

import httpx
import pytest
import yaml
from api_harness import AI, Factory, Stack

from kadr_api.mcp import TOOL_CLASSES, TOOL_SCOPES
from kadr_api.registration import MANIFEST

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


class Mcp:
    def __init__(self, stack: Stack, token: str, org: str | None = None) -> None:
        self.stack = stack
        self.headers = {
            "Authorization": f"Bearer {token}",
            "X-Resana-Org": org or stack.org,
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": "2025-11-25",
        }
        self.seq = 0

    async def rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.seq += 1
        res = await self.stack.client.post(
            "/mcp/",
            headers=self.headers,
            content=json.dumps(
                {"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params or {}}
            ),
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert "error" not in body, body
        return dict(body["result"])

    async def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        result = await self.rpc("tools/call", {"name": tool, "arguments": arguments})
        if result.get("structuredContent") is not None:
            data = result["structuredContent"]
            return dict(data["result"] if set(data) == {"result"} else data)
        return dict(json.loads(result["content"][0]["text"]))


async def _agent(stack: Stack, user: str = "sara") -> Mcp:
    client = Mcp(stack, await stack.token(user, actor="agent"))
    info = await client.rpc(
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "resana-assistant", "version": "1"},
        },
    )
    assert info["serverInfo"]["name"] == "kadr"
    return client


async def test_mcp_lists_every_tool_the_manifest_declares(stack: Stack) -> None:
    client = await _agent(stack)
    tools = {t["name"]: t for t in (await client.rpc("tools/list"))["tools"]}
    declared = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["actions"]
    assert set(tools) == set(TOOL_CLASSES) == set(TOOL_SCOPES)
    assert declared == TOOL_CLASSES
    assert set(TOOL_CLASSES.values()) == {"read", "write", "outward", "critical"}
    assert "search_records" in tools
    status = tools["list_jobs"]["inputSchema"]["properties"]["status"]
    assert status["default"] == "open"
    assert set(status["enum"]) == {
        "open",
        "draft",
        "pending_approval",
        "paused",
        "closed",
        "filled",
        "all",
    }
    assert "status='draft'" in tools["list_jobs"]["description"]
    for name, tool in tools.items():
        seen = tool["annotations"]
        assert seen["readOnlyHint"] == (TOOL_CLASSES[name] == "read"), name
        assert seen["openWorldHint"] == (TOOL_CLASSES[name] == "outward"), name
        assert seen["destructiveHint"] == (TOOL_CLASSES[name] == "critical"), name
    for name, tool in tools.items():
        assert len(tool["description"]) > 40, name
    granted = set(yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["agent_scopes"])
    assert set(TOOL_SCOPES.values()) <= granted


async def test_agent_reads_moves_notes_but_never_rejects(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Technical Support Specialist")
    applied = await factory.apply(
        job["id"], name="Ladan Ghasemi", phone="09123334455", email="ladan@example.com"
    )
    await stack.settle()
    client = await _agent(stack)

    jobs = await client.call("list_jobs", status="open")
    assert any(j["job_id"] == job["id"] for j in jobs["items"])
    candidates = await client.call("list_candidates", job_id=job["id"])
    item = next(c for c in candidates["items"] if c["application_id"] == applied["application_id"])
    serialized = json.dumps(candidates, ensure_ascii=False)
    assert "ladan@example.com" not in serialized
    assert "09123334455" not in serialized
    assert "+989123334455" not in serialized

    application = await client.call("get_application", application_id=item["application_id"])
    assert "ladan@example.com" not in json.dumps(application, ensure_ascii=False)
    if AI:
        assert application["screening"]["band"] in ("A", "B", "C", "insufficient")
    else:
        assert application["screening"]["status"] == "pending_ai"

    report = await client.call("get_pipeline_report", job_id=job["id"])
    assert report["funnel"]

    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    stage = next(s for s in stages if s["category"] == "screen")
    moved = await client.call(
        "move_candidate", application_id=item["application_id"], to_stage_id=stage["id"]
    )
    assert moved["application_id"] == item["application_id"]
    assert moved["undo_until"]

    note = await client.call(
        "add_note", application_id=item["application_id"], body="The résumé matches the criteria."
    )
    assert note["author"]["type"] == "agent"
    assert note["author"]["id"] == f"agt_{stack.agent_client}"

    rejected = await client.call(
        "reject_candidate", application_id=item["application_id"], reason_code="skills_mismatch"
    )
    assert rejected["status"] == "requires_human"
    assert rejected["draft_id"].startswith("drf_")
    assert rejected["confirm_url"].endswith(rejected["draft_id"])

    detail = (await sara.get(f"/v1/applications/{item['application_id']}")).json()
    assert detail["status"] == "active"


async def test_mcp_advertises_oauth_protected_resource(stack: Stack) -> None:
    res = await stack.client.post(
        "/mcp/", content="{}", headers={"Content-Type": "application/json"}
    )
    assert res.status_code == 401
    challenge = res.headers["www-authenticate"]
    assert "resource_metadata=" in challenge
    meta = (await stack.client.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert stack.platform_url in meta["authorization_servers"]
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        discovery = (await http.get("/.well-known/openid-configuration")).json()
    assert discovery["registration_endpoint"].startswith(stack.platform_url)
    assert "S256" in discovery["code_challenge_methods_supported"]


async def test_viewer_agent_cannot_write(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Finance Specialist")
    client = await _agent(stack, user="amir")
    result = await client.call("create_job", title="Trial role")
    assert "error" in result
    jobs = await client.call("list_jobs", status="all")
    assert all(j["job_id"] != job["id"] for j in jobs["items"])


async def test_agents_create_and_fix_jobs_with_readable_errors(stack: Stack) -> None:
    client = await _agent(stack)
    created = await client.call(
        "create_job", title="Data platform engineer", city="Isfahan", remote_type="hybrid"
    )
    assert created["status"] == "draft"
    wrong = await client.call("create_job", title="Data platform engineer", remote_type="on_site")
    assert wrong["error"]["type"].endswith("validation-error")
    assert wrong["error"]["errors"][0]["field"] == "remote_type"
    fixed = await client.call(
        "update_job", job_id=created["job_id"], city="Tabriz", description_en="Build pipelines."
    )
    assert fixed["status"] == "draft"
    assert fixed["version"] > 1


async def test_workspace_job_search(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Technical Support Specialist")
    client = await _agent(stack)
    found = await client.call("search_records", q="technical support", limit=1)
    assert found["total"] >= 1
    (row,) = found["items"]
    assert row["id"] == job["id"]
    assert row["url"].endswith(f"/jobs/{job['id']}")
    assert set(row) == {"id", "title", "kind", "note", "url"}


async def test_failed_tool_keeps_structured_problem_and_reports_failure(stack: Stack) -> None:
    client = await _agent(stack)
    for args, code in (
        (
            {"name": "get_job", "arguments": {"job_id": "job_00000000000000000000000000"}},
            "not-found",
        ),
        ({"name": "list_jobs", "arguments": {"status": "not_a_status"}}, "validation-error"),
    ):
        response = await client.rpc("tools/call", args)
        assert response["structuredContent"]["error"]["type"].endswith("/" + code)
        assert response["isError"] is True
    success = await client.rpc("tools/call", {"name": "list_jobs", "arguments": {}})
    assert not success.get("isError")
    assert "error" not in success["structuredContent"]
