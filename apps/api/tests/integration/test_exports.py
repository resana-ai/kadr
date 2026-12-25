import csv
import io
import json
import time
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
import httpx
import pytest
from api_harness import Stack
from sqlalchemy import select, update
from test_copilot import MANIFEST, _core, _rpc

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

EXPORT_MANIFEST: dict[str, Any] = {
    **MANIFEST,
    "actions": {**MANIFEST["actions"], "list_applicants": "read"},
}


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
        res = await http.put(
            "/platform/v1/products/fori",
            json={**EXPORT_MANIFEST, "gateway": {"base_url": platform_env["__product_url"]}},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200, res.text
    mcp_gateway.clear_cache()


async def _finished(core: httpx.AsyncClient, export_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    job: dict[str, Any] = {}
    while time.monotonic() < deadline:
        job = (await core.get(f"/platform/v1/exports/{export_id}")).json()
        if job["status"] in ("done", "failed"):
            return job
        await anyio.sleep(0.2)
    raise AssertionError(f"export {export_id} never finished: {job}")


async def _export(core: httpx.AsyncClient, **body: Any) -> dict[str, Any]:
    started = await core.post("/platform/v1/exports", json=body)
    assert started.status_code == 202, started.text
    assert started.json()["status"] == "queued"
    return await _finished(core, started.json()["id"])


async def _content(job: dict[str, Any]) -> httpx.Response:
    async with httpx.AsyncClient() as http:
        response = await http.get(job["download_url"])
    assert response.status_code == 200, response.text
    return response


async def test_people_export_product_lists_and_core_records_in_every_format(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    product.calls.clear()
    recruiter = await _core(stack, "sara")
    owner = await _core(stack, "negar")

    listed = (await recruiter.get("/platform/v1/exports/datasets")).json()["items"]
    ids = {item["id"] for item in listed}
    assert {"fori.list_jobs", "fori.list_applicants", "resana.members"} <= ids
    assert "resana.copilot_runs" in ids
    assert not ids & {"fori.create_job", "fori.publish_job", "fori.reject_candidate"}
    assert not ids & {"resana.audit", "resana.approvals", "resana.list_export_datasets"}
    applicants = next(i for i in listed if i["id"] == "fori.list_applicants")
    assert set(applicants["fields"]) == {"stage"}
    assert applicants["fields"]["stage"]["enum"] == ["new", "screen"]
    owned = {i["id"] for i in (await owner.get("/platform/v1/exports/datasets")).json()["items"]}
    assert {"resana.audit", "resana.approvals"} <= owned

    excel = await _export(
        recruiter,
        dataset="fori.list_applicants",
        format="xlsx",
        locale="fa",
        calendar="jalali",
    )
    assert excel["status"] == "done", excel
    assert excel["rows"] == 230
    calls = [c for c in product.calls if c["tool"] == "list_applicants"]
    assert [c["arguments"].get("cursor") for c in calls] == [None, "100", "200"]
    assert all(c["arguments"]["limit"] == 100 for c in calls)
    assert all(c["claims"]["agent_id"] == "resana-exports" for c in calls)
    assert all(c["claims"]["sub"] == stack.uid("sara") for c in calls)
    response = await _content(excel)
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as book:
        sheet = book.read("xl/worksheets/sheet1.xml").decode()
        workbook = book.read("xl/workbook.xml").decode()
    assert 'rightToLeft="1"' in sheet
    assert "Applicant 229" in sheet
    assert "1405/08/" in sheet
    assert "شناسه" in sheet
    assert "داده" in workbook

    filtered = await _export(
        recruiter, dataset="fori.list_applicants", format="csv", arguments={"stage": "new"}
    )
    assert filtered["rows"] == 115
    text = (await _content(filtered)).content.decode("utf-8")
    assert text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    assert rows[0][:3] == ["ID", "Name", "Stage"]
    assert {r[2] for r in rows[1:]} == {"new"}
    assert rows[0][-2:] == ["Job · ID", "Job · Title"]

    pdf = await _export(recruiter, dataset="resana.members", format="pdf")
    assert pdf["status"] == "done", pdf
    assert (await _content(pdf)).content.startswith(b"%PDF-")

    runs = await _export(recruiter, dataset="resana.copilot_runs", format="json")
    payload = json.loads((await _content(runs)).content)
    assert payload["source"] == "Resana Core"
    assert isinstance(payload["rows"], list)

    trail = await _export(owner, dataset="resana.audit", format="json", arguments={"days": 1})
    actions = {row["action"] for row in json.loads((await _content(trail)).content)["rows"]}
    assert {"export.requested", "export.completed"} <= actions

    hidden = await recruiter.post(
        "/platform/v1/exports", json={"dataset": "resana.audit", "format": "csv"}
    )
    assert hidden.status_code == 404
    writes = await recruiter.post(
        "/platform/v1/exports", json={"dataset": "fori.create_job", "format": "csv"}
    )
    assert writes.status_code == 404
    odd = await recruiter.post(
        "/platform/v1/exports",
        json={"dataset": "fori.list_applicants", "arguments": {"salary": 1}},
    )
    assert odd.status_code == 422
    docx = await recruiter.post(
        "/platform/v1/exports", json={"dataset": "fori.list_jobs", "format": "docx"}
    )
    assert docx.status_code == 422

    assert (await owner.get(f"/platform/v1/exports/{excel['id']}")).status_code == 200
    mine = (await recruiter.get("/platform/v1/exports")).json()["items"]
    assert excel["id"] in {j["id"] for j in mine}
    assert all(j["download_url"] is None for j in mine)
    others = (await owner.get("/platform/v1/exports")).json()["items"]
    assert excel["id"] not in {j["id"] for j in others}
    everyone = (await owner.get("/platform/v1/exports", params={"everyone": "true"})).json()
    assert excel["id"] in {j["id"] for j in everyone["items"]}
    owner_job = await _export(owner, dataset="resana.members", format="csv")
    assert (await recruiter.get(f"/platform/v1/exports/{owner_job['id']}")).status_code == 404

    try:
        saved = await owner.put(
            "/platform/v1/copilot/settings", json={"tool_rules": {"fori.list_applicants": "off"}}
        )
        assert saved.status_code == 200
        ruled = {
            i["id"] for i in (await recruiter.get("/platform/v1/exports/datasets")).json()["items"]
        }
        assert "fori.list_applicants" not in ruled
        blocked = await recruiter.post(
            "/platform/v1/exports", json={"dataset": "fori.list_applicants"}
        )
        assert blocked.status_code == 404
    finally:
        await owner.put("/platform/v1/copilot/settings", json={"tool_rules": {}})

    gone = await recruiter.delete(f"/platform/v1/exports/{excel['id']}")
    assert gone.status_code == 204
    assert (await recruiter.get(f"/platform/v1/exports/{excel['id']}")).status_code == 404


async def test_scheduled_exports_are_emailed_to_people_in_the_company(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import ExportJob, ExportSchedule
    from kadr_platform.services import exports

    await _register(stack, platform_env)
    owner = await _core(stack, "negar")
    negar, sara = stack.uid("negar"), stack.uid("sara")
    stranger = await owner.post(
        "/platform/v1/export-schedules",
        json={"dataset": "fori.list_jobs", "recipients": [negar, "usr_nobody"]},
    )
    assert stranger.status_code == 422
    created = await owner.post(
        "/platform/v1/export-schedules",
        json={
            "name": "Weekly openings",
            "dataset": "fori.list_jobs",
            "format": "xlsx",
            "cadence": "weekly",
            "weekday": 5,
            "hour": 8,
            "recipients": [negar, sara],
            "locale": "fa",
        },
    )
    assert created.status_code == 201, created.text
    plan = created.json()
    upcoming = datetime.fromisoformat(plan["next_run_at"])
    assert upcoming > datetime.now(UTC)
    tehran = upcoming.astimezone(exports.TEHRAN)
    assert (tehran.weekday(), tehran.hour, tehran.minute) == (5, 8, 0)
    assert plan["recipients"] == [negar, sara]
    listed = (await owner.get("/platform/v1/export-schedules")).json()["items"]
    assert plan["id"] in {s["id"] for s in listed}

    before = {who: len(stack.sink.to(stack.email_of(who))) for who in ("negar", "sara")}
    ran = await owner.post(f"/platform/v1/export-schedules/{plan['id']}/run")
    assert ran.status_code == 202, ran.text
    job = await _finished(owner, ran.json()["id"])
    assert job["status"] == "done", job
    assert job["schedule_id"] == plan["id"]
    assert job["via"] == "schedule"
    for _ in range(20):
        await stack.pump()
        if all(len(stack.sink.to(stack.email_of(w))) > before[w] for w in before):
            break
        await anyio.sleep(0.2)
    for who in ("negar", "sara"):
        mail = stack.sink.to(stack.email_of(who))[-1]
        assert "Weekly openings" in mail.subject
        attached = [part.get_filename() for part in mail.message.iter_attachments()]
        assert any(name and name.endswith(".xlsx") for name in attached)

    async with stack.prt.sessionmaker() as session:
        await session.execute(
            update(ExportSchedule)
            .where(ExportSchedule.id == plan["id"])
            .values(next_run_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()
    assert await exports.fire_due(stack.prt) == 1
    async with stack.prt.sessionmaker() as session:
        row = await session.get(ExportSchedule, plan["id"])
        assert row is not None
        assert row.next_run_at > datetime.now(UTC)
        assert row.runs == 2
        fired = (
            await session.scalars(select(ExportJob).where(ExportJob.schedule_id == plan["id"]))
        ).all()
        assert len(fired) == 2

    paused = await owner.patch(
        f"/platform/v1/export-schedules/{plan['id']}", json={"enabled": False}
    )
    assert paused.status_code == 200
    assert paused.json()["enabled"] is False
    async with stack.prt.sessionmaker() as session:
        await session.execute(
            update(ExportSchedule)
            .where(ExportSchedule.id == plan["id"])
            .values(next_run_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()
    assert await exports.fire_due(stack.prt) == 0
    removed = await owner.delete(f"/platform/v1/export-schedules/{plan['id']}")
    assert removed.status_code == 204
    assert all(
        s["id"] != plan["id"]
        for s in (await owner.get("/platform/v1/export-schedules")).json()["items"]
    )


async def test_the_copilot_and_mcp_clients_can_export_files(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    await _register(stack, platform_env)
    core = await _core(stack, "sara")
    owner = await _core(stack, "negar")
    tools = {t["name"]: t for t in (await _rpc(core, "tools/list", {}))["tools"]}
    assert tools["resana.list_export_datasets"]["annotations"]["readOnlyHint"] is True
    assert tools["resana.export_data"]["inputSchema"]["required"] == ["dataset"]

    catalog = await _rpc(
        core, "tools/call", {"name": "resana.list_export_datasets", "arguments": {}}
    )
    assert "fori.list_jobs" in {i["id"] for i in catalog["structuredContent"]["result"]["items"]}

    made = await _rpc(
        core,
        "tools/call",
        {
            "name": "resana.export_data",
            "arguments": {"dataset": "fori.list_jobs", "format": "csv", "language": "en"},
        },
    )
    assert made["isError"] is False, made
    result = made["structuredContent"]["result"]
    assert result["status"] == "done"
    assert result["rows"] == 1
    assert result["exports_page"].endswith(f"/exports?job={result['export_id']}")
    async with httpx.AsyncClient() as http:
        body = (await http.get(result["download_url"])).content.decode("utf-8")
    assert "job_fake_1" in body
    job = (await core.get(f"/platform/v1/exports/{result['export_id']}")).json()
    assert job["via"].startswith("mcp:")

    wrong = await _rpc(
        core, "tools/call", {"name": "resana.export_data", "arguments": {"dataset": "x.y"}}
    )
    assert wrong["isError"] is True

    try:
        await owner.put(
            "/platform/v1/copilot/settings", json={"tool_rules": {"resana.export_data": "off"}}
        )
        names = {t["name"] for t in (await _rpc(core, "tools/list", {}))["tools"]}
        assert "resana.export_data" not in names
        refused = await _rpc(
            core,
            "tools/call",
            {"name": "resana.export_data", "arguments": {"dataset": "fori.list_jobs"}},
        )
        assert refused["isError"] is True
    finally:
        await owner.put("/platform/v1/copilot/settings", json={"tool_rules": {}})


async def test_the_exports_page_lists_datasets_and_runs_exports(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    await _register(stack, platform_env)
    browser = stack.people["sara"].browser
    page = await browser.get("/exports?lang=en")
    assert page.status_code == 200, page.text[:300]
    assert "fori.list_applicants" in page.text
    assert "Exports" in page.text
    embedded = page.text.split('id="ex-data" type="application/json">')[1].split("</script>")[0]
    assert json.loads(embedded)["org"] == stack.org
    csrf = browser.cookies.get("resana_csrf") or ""
    started = await browser.post(
        "/exports/api/jobs",
        json={"dataset": "fori.list_jobs", "format": "xlsx"},
        headers={"X-CSRF-Token": csrf},
    )
    assert started.status_code == 202, started.text
    job_id = started.json()["id"]
    deadline = time.monotonic() + 20
    status = started.json()
    while status["status"] not in ("done", "failed") and time.monotonic() < deadline:
        await anyio.sleep(0.2)
        status = (await browser.get(f"/exports/api/jobs/{job_id}")).json()
    assert status["status"] == "done", status
    download = await browser.get(f"/exports/{job_id}/download")
    assert download.status_code == 303
    assert "/platform/v1/files/" in download.headers["location"]
    forged = await browser.post(
        "/exports/api/jobs", json={"dataset": "fori.list_jobs"}, headers={"X-CSRF-Token": "x"}
    )
    assert forged.status_code == 403
    async with stack.browser() as anonymous:
        signin = await anonymous.get("/exports?dataset=fori.list_jobs")
    assert signin.status_code in (302, 303)
