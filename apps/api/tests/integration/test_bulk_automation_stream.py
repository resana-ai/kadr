import asyncio
import json
from typing import Any

import pytest
from api_harness import CRITERIA, DESCRIPTION, Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_bulk_actions_report_each_application(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Bulk Operations Role")
    sara = await stack.as_user("sara")
    ids = []
    for i, name in enumerate(["Bulk One", "Bulk Two", "Bulk Three"]):
        applied = await factory.apply(
            job["id"], name=name, phone=f"0912777990{i}", email=f"bulk{i}@example.com"
        )
        ids.append(applied["application_id"])
    await stack.settle()
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }

    res = await sara.post(
        "/v1/applications/bulk",
        json={
            "action": "move",
            "application_ids": ids,
            "params": {"to_stage_id": stages["screen"]},
        },
    )
    assert res.status_code == 200, res.text
    moved = res.json()
    assert moved["succeeded"] == 3
    res = await sara.post(
        "/v1/applications/bulk",
        json={"action": "tag", "application_ids": ids[:2], "params": {"add": ["shortlist"]}},
    )
    assert res.json()["succeeded"] == 2
    res = await sara.post(
        "/v1/applications/bulk",
        json={
            "action": "assign",
            "application_ids": ids,
            "params": {"owner_id": stack.uid("sara")},
        },
    )
    assert res.json()["succeeded"] == 3
    res = await sara.post(
        "/v1/applications/bulk",
        json={
            "action": "message",
            "application_ids": ids[:1],
            "params": {"kind": "reviewing", "channels": ["email"]},
        },
    )
    assert res.json()["succeeded"] == 1
    res = await sara.post(
        "/v1/applications/bulk", json={"action": "export", "application_ids": ids}
    )
    assert res.json()["succeeded"] == 3
    tagged = (await sara.get("/v1/applications", params={"tag": "shortlist"})).json()["items"]
    assert {a["id"] for a in tagged} == set(ids[:2])
    assert all(
        a["stage_id"] == stages["screen"]
        for a in (await sara.get(f"/v1/jobs/{job['id']}/applications")).json()["items"]
    )

    reject = {
        "action": "reject",
        "application_ids": ids[1:],
        "params": {"reason_code": "skills_mismatch"},
    }
    assert (await sara.post("/v1/applications/bulk", json=reject)).status_code == 422
    res = await sara.post("/v1/applications/bulk", json={**reject, "confirm_count": 5})
    assert res.status_code == 422
    res = await sara.post("/v1/applications/bulk", json={**reject, "confirm_count": 2})
    assert res.status_code == 200, res.text
    operation = res.json()
    assert operation["succeeded"] == 2
    again = (await sara.get(f"/v1/bulk-operations/{operation['id']}")).json()
    assert again["action"] == "reject"
    assert again["total"] == 2
    leila = await stack.as_user("leila")
    assert (await leila.get(f"/v1/bulk-operations/{operation['id']}")).status_code == 404
    res = await sara.post(
        "/v1/applications/bulk",
        json={
            "action": "move",
            "application_ids": [ids[0], "app_missing"],
            "params": {"to_stage_id": stages["interview"]},
        },
    )
    partial = res.json()
    assert partial["succeeded"] == 1
    assert partial["failed"] == 1
    assert (
        next(r for r in partial["results"] if r["application_id"] == "app_missing")["ok"] is False
    )


async def test_stage_rules_message_candidates_and_agents_get_drafts(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Automation Role")
    sara = await stack.as_user("sara")
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    rule = await sara.post(
        "/v1/automation-rules",
        json={
            "stage_id": stages["interview"],
            "actions": [
                {"type": "send_message", "template_kind": "invite", "channels": ["email"]},
                {"type": "notify_team"},
            ],
        },
    )
    assert rule.status_code == 201, rule.text
    human = await factory.apply(
        job["id"], name="Rule Human", phone="09127779910", email="rule.human@example.com"
    )
    robot = await factory.apply(
        job["id"], name="Rule Agent", phone="09127779911", email="rule.agent@example.com"
    )
    await stack.settle()
    res = await sara.post(
        f"/v1/applications/{human['application_id']}/move",
        json={"to_stage_id": stages["interview"]},
    )
    assert res.status_code == 200, res.text
    assert res.json()["held_actions"] == []
    items = (await sara.get(f"/v1/applications/{human['application_id']}/messages")).json()["items"]
    invite = next(m for m in items if m["kind"] == "invite")
    assert invite["status"] == "scheduled"
    assert invite["hold_reason"] == "undo_window"

    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(
        f"/v1/applications/{robot['application_id']}/move",
        json={"to_stage_id": stages["interview"]},
    )
    assert res.status_code == 200, res.text
    drafts = [h for h in res.json()["held_actions"] if h.get("draft_id")]
    assert drafts
    draft = (await sara.get(f"/v1/action-drafts/{drafts[0]['draft_id']}")).json()
    assert draft["kind"] == "automation_message"
    assert (await sara.post(f"/v1/action-drafts/{draft['id']}/discard")).json()[
        "status"
    ] == "discarded"
    await sara.delete(f"/v1/automation-rules/{rule.json()['id']}")


async def test_number_knockouts_and_a_second_application_with_a_known_phone(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = (
        await sara.post(
            "/v1/jobs",
            json={"title": "Knockout Role", "description_en": DESCRIPTION, "city": "Tehran"},
        )
    ).json()
    knockout = {
        "question": "How many years have you worked with Python?",
        "answer_type": "number",
        "expected": 3,
        "justification": "The role owns production Python services from day one.",
    }
    res = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"criteria": CRITERIA, "knockouts": [knockout]},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    await sara.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "careers"}]}
    )
    form = (await factory.visitor().get(f"/v1/public/jobs/{job['id']}")).json()["form"]
    question = next(q for q in form["questions"] if q["type"] == "number")

    async def apply(name: str, phone: str, years: str, **extra: Any) -> str:
        applied = await factory.apply(
            job["id"],
            name=name,
            phone=phone,
            email=f"{phone}@example.com",
            answers=[{"question_id": question["id"], "value": years}],
            **extra,
        )
        return str(applied["application_id"])

    junior = await apply("Junior Dev", "09127779920", "1")
    senior = await apply("Senior Dev", "09127779921", "6")
    vague = await apply("Vague Dev", "09127779922", "many")
    await stack.settle()
    flags = {
        app_id: (await sara.get(f"/v1/applications/{app_id}")).json()["knockout_flags"]
        for app_id in (junior, senior, vague)
    }
    assert flags[senior] == []
    assert flags[junior][0]["flag"] == "needs_review"
    assert flags[vague][0]["flag"] == "needs_review"

    again = await apply(
        "Senior Dev", "09127779921", "7", cover_letter="I have led two teams since."
    )
    assert again != senior
    await stack.settle()
    first = (await sara.get(f"/v1/applications/{senior}")).json()
    second = (await sara.get(f"/v1/applications/{again}")).json()
    assert not first["cover_letter"]
    assert second["cover_letter"] == "I have led two teams since."
    assert first["candidate"]["id"] != second["candidate"]["id"]


async def test_live_updates_stream_pipeline_events(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Live Board Role")
    token = await stack.token("sara")
    chunks: list[bytes] = []
    seen = asyncio.Event()
    opened = asyncio.Event()
    leave = asyncio.Event()
    started = False

    async def receive() -> dict[str, Any]:
        nonlocal started
        if not started:
            started = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await leave.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            chunks.append(str(message["status"]).encode())
        if message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))
            if b"retry: 3000" in message.get("body", b""):
                opened.set()
            if b"event: " in message.get("body", b""):
                seen.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/v1/stream",
        "raw_path": b"/v1/stream",
        "root_path": "",
        "query_string": f"job_id={job['id']}".encode(),
        "headers": [
            (b"authorization", f"Bearer {token}".encode()),
            (b"x-resana-org", stack.org.encode()),
            (b"host", b"kadr.test"),
        ],
        "client": ("10.9.9.9", 50000),
        "server": ("kadr.test", 80),
    }
    task = asyncio.create_task(stack.app(scope, receive, send))
    try:
        async with asyncio.timeout(30):
            await opened.wait()
        await factory.apply(
            job["id"], name="Live Person", phone="09127779930", email="live@example.com"
        )
        await stack.settle()
        async with asyncio.timeout(30):
            await seen.wait()
    finally:
        leave.set()
        async with asyncio.timeout(30):
            await task
    body = b"".join(chunks).decode()
    assert chunks[0] == b"200"
    event = next(part for part in body.split("\n\n") if part.startswith("event: "))
    payload = json.loads(event.split("data: ", 1)[1])
    assert payload["job_id"] == job["id"]
    outsider = await stack.as_user("parisa", org=stack.other_org)
    assert (await outsider.get("/v1/stream", params={"job_id": job["id"]})).status_code == 404
