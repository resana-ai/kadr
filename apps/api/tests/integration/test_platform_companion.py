from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from api_harness import Stack
from sqlalchemy import update
from test_copilot import _core
from test_exports import _register

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

BASE = "/platform/v1/companion"
JOB = {
    "title": "Backend Developer",
    "description": "We are hiring a backend developer for the payments team.",
    "city": "Tehran",
    "employment_type": "full_time",
    "apply_url": "https://careers.example/a/Ab3xK9",
}


@pytest.fixture(autouse=True)
def roomy_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    from kadr_platform.companion import service

    monkeypatch.setattr(service, "PAIR_TRIES_PER_MINUTE", 10_000)
    monkeypatch.setattr(service, "PAIRS_PER_HOUR", 10_000)


async def _service(stack: Stack, client_id: str = "kadr-intake") -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=stack.platform_url,
        headers={
            "Authorization": f"Bearer {await stack.service_token(client_id)}",
            "X-Resana-Org": stack.org,
        },
        timeout=30,
    )


def _anyone(stack: Stack) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=stack.platform_url, timeout=30)


async def _pair(stack: Stack, person: str, name: str = "Chrome on a laptop") -> Any:
    core = await _core(stack, person)
    started = await core.post(f"{BASE}/pairings")
    assert started.status_code == 201, started.text
    res = await _anyone(stack).post(
        f"{BASE}/pair",
        json={
            "code": started.json()["code"],
            "name": name,
            "browser": "Chrome",
            "version": "1.2.0",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    device = httpx.AsyncClient(
        base_url=stack.platform_url,
        headers={"Authorization": f"Bearer {body['token']}"},
        timeout=30,
    )
    return device, body


async def _queue(service: httpx.AsyncClient, **changes: Any) -> dict[str, Any]:
    res = await service.post(
        f"{BASE}/tasks",
        json={
            "provider": "jobinja",
            "kind": "publish_job",
            "title": "Post “Backend Developer” on Jobinja",
            "payload": {"job": JOB},
            "ref": "pub_1",
            **changes,
        },
    )
    assert res.status_code == 201, res.text
    task: dict[str, Any] = res.json()
    return task


async def test_a_browser_is_paired_with_a_one_time_code_and_can_be_unpaired(stack: Stack) -> None:
    sara = await _core(stack, "sara")
    started = (await sara.post(f"{BASE}/pairings")).json()
    assert len(started["code"]) == 11
    assert started["code"].replace("-", "").isdigit()
    public = _anyone(stack)
    wrong = await public.post(f"{BASE}/pair", json={"code": "000-000-000", "name": "x"})
    assert wrong.status_code == 400
    assert wrong.json()["code"] == "CORE_PAIRING_CODE"
    paired = await public.post(
        f"{BASE}/pair",
        json={
            "code": started["code"],
            "name": "Work laptop",
            "browser": "Chrome",
            "version": "1.2.0",
        },
    )
    assert paired.status_code == 201, paired.text
    body = paired.json()
    assert body["token"].startswith("rcd_")
    assert body["user"]["id"] == stack.uid("sara")
    assert body["org"]["id"] == stack.org
    assert body["device"]["name"] == "Work laptop"
    assert body["device"]["online"] is True
    again = await public.post(f"{BASE}/pair", json={"code": started["code"], "name": "Thief"})
    assert again.status_code == 400

    device = httpx.AsyncClient(
        base_url=stack.platform_url, headers={"Authorization": f"Bearer {body['token']}"}
    )
    me = await device.get(f"{BASE}/me")
    assert me.status_code == 200, me.text
    assert me.json()["user"]["name"] == "Sara Rezaei"
    assert me.json()["adapters_version"] >= 1
    assert "token" not in me.json()

    assert (await public.get(f"{BASE}/me")).status_code == 401
    forged = await public.get(f"{BASE}/me", headers={"Authorization": "Bearer rcd_not-a-token"})
    assert forged.status_code == 401
    as_person = await public.get(
        f"{BASE}/me", headers={"Authorization": f"Bearer {await stack.token('sara')}"}
    )
    assert as_person.status_code == 401

    mine = (await sara.get(f"{BASE}/devices")).json()
    assert [d["id"] for d in mine["items"]] == [body["device"]["id"]]
    assert mine["status"]["online"] >= 1
    ali = await _core(stack, "ali")
    assert (await ali.get(f"{BASE}/devices")).json()["items"] == []
    owner = await _core(stack, "negar")
    assert body["device"]["id"] in [
        d["id"] for d in (await owner.get(f"{BASE}/devices")).json()["items"]
    ]
    refused = await ali.delete(f"{BASE}/devices/{body['device']['id']}")
    assert refused.status_code == 403
    gone = await sara.delete(f"{BASE}/devices/{body['device']['id']}")
    assert gone.status_code == 204
    assert (await device.get(f"{BASE}/me")).status_code == 401
    assert (await sara.get(f"{BASE}/devices")).json()["items"] == []


async def test_pairing_attempts_are_limited(stack: Stack, monkeypatch: pytest.MonkeyPatch) -> None:
    from kadr_platform.companion import service

    monkeypatch.setattr(service, "PAIR_TRIES_PER_MINUTE", 3)
    public = _anyone(stack)
    codes = [
        (
            await public.post(
                f"{BASE}/pair",
                json={"code": f"111-222-33{n}"},
                headers={"X-Forwarded-For": "203.0.113.77"},
            )
        ).status_code
        for n in range(5)
    ]
    assert codes == [400, 400, 400, 429, 429]
    elsewhere = await public.post(
        f"{BASE}/pair", json={"code": "111-222-339"}, headers={"X-Forwarded-For": "203.0.113.78"}
    )
    assert elsewhere.status_code == 400


async def test_a_product_queues_work_and_a_paired_browser_does_it(stack: Stack) -> None:
    service = await _service(stack)
    device, paired = await _pair(stack, "sara")
    other, _ = await _pair(stack, "ali", "Second browser")
    try:
        task = await _queue(service, idempotency_key="pub_1:publish")
        assert task["status"] == "queued"
        assert task["companion"]["online"] >= 2
        assert "payload" not in task
        same = await _queue(service, idempotency_key="pub_1:publish")
        assert same["id"] == task["id"]

        waiting = (await device.get(f"{BASE}/work")).json()
        assert task["id"] in [t["id"] for t in waiting["items"]]
        assert waiting["poll_seconds"] > 0
        assert all("payload" not in t for t in waiting["items"])

        claimed = await device.post(f"{BASE}/work/{task['id']}/claim")
        assert claimed.status_code == 200, claimed.text
        assert claimed.json()["payload"] == {"job": JOB}
        assert claimed.json()["status"] == "claimed"
        assert claimed.json()["attempts"] == 1
        assert (await device.post(f"{BASE}/work/{task['id']}/claim")).status_code == 200
        beaten = await other.post(f"{BASE}/work/{task['id']}/claim")
        assert beaten.status_code == 409
        assert task["id"] not in [
            t["id"] for t in (await other.get(f"{BASE}/work")).json()["items"]
        ]
        stolen = await other.post(
            f"{BASE}/work/{task['id']}/result", json={"outcome": "done", "result": {}}
        )
        assert stolen.status_code == 409

        noted = await device.post(
            f"{BASE}/work/{task['id']}/progress", json={"note": "Filling the form"}
        )
        assert noted.json()["progress"] == "Filling the form"
        done = await device.post(
            f"{BASE}/work/{task['id']}/result",
            json={
                "outcome": "done",
                "result": {"url": "https://jobinja.ir/companies/diginow/jobs/Ab12", "fields": 7},
            },
        )
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "done"

        await stack.pump()
        events = [e for e in stack.core_events("core.companion") if e.data["task_id"] == task["id"]]
        assert [e.type for e in events] == ["core.companion.task_done"]
        assert events[0].data == {
            "task_id": task["id"],
            "product": "kadr",
            "provider": "jobinja",
            "kind": "publish_job",
            "ref": "pub_1",
            "status": "done",
            "error_code": None,
        }
        full = (await service.get(f"{BASE}/tasks/{task['id']}")).json()
        assert full["result"]["url"].endswith("/jobs/Ab12")
        assert full["device_id"] == paired["device"]["id"]

        sara = await _core(stack, "sara")
        seen = (await sara.get(f"{BASE}/tasks", params={"product": "kadr", "ref": "pub_1"})).json()
        assert seen["items"][0]["status"] == "done"
        assert "result" not in (await sara.get(f"{BASE}/tasks/{task['id']}")).json()
        outsider = await _service(stack, "fori")
        assert (await outsider.get(f"{BASE}/tasks/{task['id']}")).status_code == 404
        assert task["id"] not in [
            t["id"] for t in (await outsider.get(f"{BASE}/tasks")).json()["items"]
        ]
    finally:
        sara = await _core(stack, "sara")
        ali = await _core(stack, "ali")
        for person in (sara, ali):
            for row in (await person.get(f"{BASE}/devices")).json()["items"]:
                await person.delete(f"{BASE}/devices/{row['id']}")


async def test_work_is_validated_scoped_and_only_products_queue_it(stack: Stack) -> None:
    service = await _service(stack)
    sara = await _core(stack, "sara")
    refused = await sara.post(
        f"{BASE}/tasks", json={"provider": "jobinja", "kind": "publish_job", "title": "x"}
    )
    assert refused.status_code == 403
    for body in (
        {"provider": "nowhere", "kind": "publish_job", "title": "x"},
        {"provider": "jobinja", "kind": "format_disk", "title": "x"},
        {"provider": "jobinja", "kind": "publish_job", "title": ""},
        {"provider": "jobinja", "kind": "publish_job", "title": "x", "user_id": "usr_nobody"},
    ):
        assert (await service.post(f"{BASE}/tasks", json=body)).status_code == 422, body
    heavy = await service.post(
        f"{BASE}/tasks",
        json={
            "provider": "jobinja",
            "kind": "publish_job",
            "title": "x",
            "payload": {"text": "x" * 70_000},
        },
    )
    assert heavy.status_code == 413

    device, _ = await _pair(stack, "sara")
    other, _ = await _pair(stack, "ali", "Second browser")
    try:
        personal = await _queue(service, ref="pub_personal", user_id=stack.uid("sara"))
        assert personal["id"] in [
            t["id"] for t in (await device.get(f"{BASE}/work")).json()["items"]
        ]
        assert personal["id"] not in [
            t["id"] for t in (await other.get(f"{BASE}/work")).json()["items"]
        ]
        assert (await other.post(f"{BASE}/work/{personal['id']}/claim")).status_code == 409
        cancelled = await service.post(f"{BASE}/tasks/{personal['id']}/cancel")
        assert cancelled.json()["status"] == "cancelled"
        assert (await device.post(f"{BASE}/work/{personal['id']}/claim")).status_code == 409
        back = await sara.post(f"{BASE}/tasks/{personal['id']}/retry")
        assert back.json()["status"] == "queued"
        await service.post(f"{BASE}/tasks/{personal['id']}/cancel")
    finally:
        ali = await _core(stack, "ali")
        for person in (sara, ali):
            for row in (await person.get(f"{BASE}/devices")).json()["items"]:
                await person.delete(f"{BASE}/devices/{row['id']}")


async def test_a_task_waits_for_the_person_retries_and_gives_up(stack: Stack) -> None:
    from kadr_platform.models import CompanionTask

    service = await _service(stack)
    device, _ = await _pair(stack, "sara")
    sara = await _core(stack, "sara")

    async def rewind(task_id: str, **values: Any) -> None:
        async with stack.prt.sessionmaker() as session, session.begin():
            await session.execute(
                update(CompanionTask).where(CompanionTask.id == task_id).values(**values)
            )

    try:
        task = await _queue(service, ref="pub_wait")
        await device.post(f"{BASE}/work/{task['id']}/claim")
        bad = await device.post(
            f"{BASE}/work/{task['id']}/result",
            json={"outcome": "attention", "error_code": "made_up"},
        )
        assert bad.status_code == 422
        asked = await device.post(
            f"{BASE}/work/{task['id']}/result",
            json={
                "outcome": "attention",
                "error_code": "sign_in_required",
                "error": "Sign in to Jobinja in this browser",
            },
        )
        assert asked.status_code == 200, asked.text
        assert asked.json()["status"] == "queued"
        assert asked.json()["attention"]["code"] == "sign_in_required"
        assert asked.json()["attempts"] == 0
        assert task["id"] not in [
            t["id"] for t in (await device.get(f"{BASE}/work")).json()["items"]
        ]
        shown = (await sara.get(f"{BASE}/tasks/{task['id']}")).json()
        assert shown["attention"]["message"] == "Sign in to Jobinja in this browser"

        for attempt in (1, 2, 3):
            await rewind(task["id"], not_before=None)
            claimed = await device.post(f"{BASE}/work/{task['id']}/claim")
            assert claimed.json()["attempts"] == attempt
            assert claimed.json()["attention"] is None
            failed = await device.post(
                f"{BASE}/work/{task['id']}/result",
                json={
                    "outcome": "failed",
                    "error": "The publish button was not found",
                    "error_code": "submit_not_found",
                    "retryable": True,
                },
            )
            assert failed.json()["status"] == ("queued" if attempt < 3 else "failed")
        await stack.pump()
        events = [e for e in stack.core_events("core.companion") if e.data["task_id"] == task["id"]]
        assert [e.type for e in events] == ["core.companion.task_failed"]
        assert events[0].data["error_code"] == "submit_not_found"

        abandoned = await _queue(service, ref="pub_abandoned")
        await device.post(f"{BASE}/work/{abandoned['id']}/claim")
        await rewind(abandoned["id"], claimed_at=datetime.now(UTC) - timedelta(minutes=30))
        assert abandoned["id"] in [
            t["id"] for t in (await device.get(f"{BASE}/work")).json()["items"]
        ]

        late = await _queue(service, ref="pub_late")
        await rewind(late["id"], expires_at=datetime.now(UTC) - timedelta(minutes=1))
        assert late["id"] not in [
            t["id"] for t in (await device.get(f"{BASE}/work")).json()["items"]
        ]
        expired = (await service.get(f"{BASE}/tasks/{late['id']}")).json()
        assert expired["status"] == "expired"
        assert expired["error_code"] == "expired"
        await service.post(f"{BASE}/tasks/{abandoned['id']}/cancel")
    finally:
        for row in (await sara.get(f"{BASE}/devices")).json()["items"]:
            await sara.delete(f"{BASE}/devices/{row['id']}")


async def test_the_browser_learns_a_site_and_reads_its_adapters(stack: Stack) -> None:
    device, _ = await _pair(stack, "sara")
    sara = await _core(stack, "sara")
    try:
        first = await device.get(f"{BASE}/adapters")
        assert first.status_code == 200
        config = first.json()
        assert config["providers"]["jobinja"]["hosts"] == ["jobinja.ir"]
        assert "عنوان شغلی" in config["fields"]["title"]
        assert config["choices"]["employment_type"]["full_time"]
        unchanged = await device.get(
            f"{BASE}/adapters", headers={"If-None-Match": first.headers["etag"]}
        )
        assert unchanged.status_code == 304

        for body in (
            {"provider": "jobinja", "page": "post_job", "url": "https://evil.example/jobs/new"},
            {"provider": "jobinja", "page": "post_job", "url": "http://jobinja.ir/manage/new"},
            {"provider": "jobinja", "page": "wallet", "url": "https://jobinja.ir/manage/new"},
            {"provider": "nowhere", "page": "post_job", "url": "https://jobinja.ir/manage/new"},
        ):
            assert (await device.post(f"{BASE}/sites", json=body)).status_code == 422, body
        learned = await device.post(
            f"{BASE}/sites",
            json={
                "provider": "jobinja",
                "page": "post_job",
                "url": "https://panel.jobinja.ir/manage/jobs/create",
            },
        )
        assert learned.status_code == 204
        after = await device.get(f"{BASE}/adapters")
        assert after.headers["etag"] != first.headers["etag"]
        assert after.json()["sites"]["jobinja"]["post_job"].endswith("/manage/jobs/create")
        assert (await device.get(f"{BASE}/me")).json()["sites"]["jobinja"]["post_job"]
    finally:
        for row in (await sara.get(f"{BASE}/devices")).json()["items"]:
            await sara.delete(f"{BASE}/devices/{row['id']}")


async def test_the_browser_uses_product_tools_as_the_person(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.companion import service as companion

    product = platform_env["__product"]
    await _register(stack, platform_env)
    monkeypatch.setitem(
        companion.TOOLS, "fori", frozenset({"list_jobs", "create_job", "publish_job"})
    )
    device, paired = await _pair(stack, "sara")
    sara = await _core(stack, "sara")
    try:
        products = {p["id"]: p for p in (await device.get(f"{BASE}/me")).json()["products"]}
        assert products["fori"]["tools"] == ["create_job", "list_jobs", "publish_job"]

        product.calls.clear()
        read = await device.post(f"{BASE}/call", json={"tool": "fori.list_jobs", "arguments": {}})
        assert read.status_code == 200, read.text
        assert read.json()["status"] == "ok"
        assert read.json()["data"]["items"][0]["id"] == "job_fake_1"
        call = product.calls[-1]
        assert call["org"] == stack.org
        assert call["claims"]["sub"] == stack.uid("sara")
        assert call["claims"]["agent_id"] == "companion"

        outward = await device.post(
            f"{BASE}/call", json={"tool": "fori.publish_job", "arguments": {"job_id": "job_fake_1"}}
        )
        assert outward.status_code == 200, outward.text
        assert outward.json()["status"] == "ok"
        assert outward.json()["approval_id"]
        assert [c["tool"] for c in product.calls].count("publish_job") == 1

        for tool in (
            "fori.reject_candidate",
            "fori.list_slots",
            "kadr.send_offer",
            "resana.export_data",
        ):
            denied = await device.post(f"{BASE}/call", json={"tool": tool, "arguments": {}})
            assert denied.status_code == 403, tool
            assert denied.json()["code"] == "CORE_TOOL_NOT_ALLOWED"
        assert (
            await device.post(f"{BASE}/call", json={"tool": "no dots", "arguments": {}})
        ).status_code == 422
    finally:
        for row in (await sara.get(f"{BASE}/devices")).json()["items"]:
            await sara.delete(f"{BASE}/devices/{row['id']}")
        assert paired["device"]["id"]


async def test_the_overlay_asks_the_assistant_as_the_person(stack: Stack) -> None:
    device, _ = await _pair(stack, "sara")
    sara = await _core(stack, "sara")
    try:
        res = await device.post(
            f"{BASE}/assist",
            json={
                "product": "kadr",
                "surface": "overlay.profile",
                "task": "summarize",
                "title": "Profile on LinkedIn",
                "context": {"headline": "Backend engineer", "skills": ["Python", "FastAPI"]},
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["task"] == "summarize"
        assert body["source"] in ("model", "rules")
        assert body["headline"]
    finally:
        for row in (await sara.get(f"{BASE}/devices")).json()["items"]:
            await sara.delete(f"{BASE}/devices/{row['id']}")
