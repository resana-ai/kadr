import json
from typing import Any

import httpx
import pytest
from hub_harness import API, BOT, GITHUB, GOOGLE, Desk
from test_copilot import ScriptedLlm, _rpc, _wait, call, finish

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

SEND = "/telegram/bot123:GOOD/sendMessage"
SETTINGS = "/platform/v1/copilot/settings"
PLAIN = {
    "autonomy": "ask",
    "products": [],
    "max_steps": 8,
    "instructions": "",
    "tool_rules": {},
}
SIGNALS = "integrations.github_signals"
MESSAGE = "integrations.telegram_send_message"
ALERT = "integrations.slack_alert"


def _mine(tools: list[dict[str, Any]]) -> list[str]:
    return sorted(t["name"] for t in tools if t["name"].startswith("integrations."))


async def _tool(core: httpx.AsyncClient, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return await _rpc(core, "tools/call", {"name": name, "arguments": arguments})


async def test_connected_services_are_tools_on_the_gateway(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    sara = await desk.person("sara")
    owner = await desk.person("negar")
    assert _mine((await _rpc(sara, "tools/list", {}))["tools"]) == []
    not_yet = await _tool(sara, MESSAGE, {"text": "hi"})
    assert not_yet["isError"] is True

    monkeypatch.setattr(desk.rt.settings, "integration_apps", {"github": GITHUB})
    bot = await desk.connect("telegram", credentials=BOT, config={"chat_id": "@diginow_jobs"})
    github = await desk.authorize("github")
    hook = "/slack/services/T1/B1/good"
    slack = await desk.connect("slack", credentials={"url": f"{desk.origin}{hook}"})
    await desk.connect("google", credentials=GOOGLE)
    found = (await _rpc(sara, "tools/list", {}))["tools"]
    listed = {t["name"]: t for t in found}
    assert _mine(found) == [
        "integrations.github_profile",
        "integrations.github_signals",
        "integrations.slack_alert",
        "integrations.telegram_answer_callback",
        "integrations.telegram_deep_link",
        "integrations.telegram_disable_updates",
        "integrations.telegram_enable_updates",
        "integrations.telegram_send_message",
    ]
    send = listed[MESSAGE]
    assert send["annotations"] == {
        "title": MESSAGE,
        "readOnlyHint": False,
        "destructiveHint": False,
        "openWorldHint": True,
    }
    assert send["description"].startswith("[outward] [Telegram, connected service] Send a message")
    assert send["inputSchema"]["required"] == ["text"]
    assert set(send["inputSchema"]["properties"]) == {"chat_id", "text", "buttons", "reply_to"}
    assert listed[SIGNALS]["annotations"]["readOnlyHint"] is True
    shown = {t["name"]: t for t in (await sara.get("/platform/v1/copilot/tools")).json()["items"]}
    assert shown[ALERT]["class"] == "write"
    assert shown[ALERT]["product"] == "integrations"
    assert shown[MESSAGE]["class"] == "outward"

    read = await _tool(sara, SIGNALS, {"username": "sara-dev"})
    assert read["isError"] is False
    assert read["structuredContent"]["status"] == "ok"
    assert read["structuredContent"]["class"] == "read"
    assert read["structuredContent"]["result"]["languages"][0] == {"name": "Go", "repositories": 2}
    missing = await _tool(sara, SIGNALS, {"username": "ghost"})
    assert missing["isError"] is True
    assert "Not Found" in missing["content"][0]["text"]

    alert = await _tool(sara, ALERT, {"text": "Three new applicants today"})
    assert alert["structuredContent"] == {
        "status": "ok",
        "class": "write",
        "result": {"delivered": True},
    }
    assert desk.fake.last(hook).json["text"] == "Three new applicants today"

    message = {"chat_id": "4411", "text": "Your interview is on Saturday at 10:30"}
    held = await _tool(sara, MESSAGE, message)
    assert held["structuredContent"]["status"] == "pending_approval"
    assert held["structuredContent"]["class"] == "outward"
    approval_id = held["structuredContent"]["approval_id"]
    assert approval_id.startswith("apv_")
    same = await _tool(sara, MESSAGE, message)
    assert same["structuredContent"]["approval_id"] == approval_id
    assert desk.fake.calls(SEND) == []
    waiting = (await sara.get(f"/platform/v1/approvals/{approval_id}")).json()
    assert waiting["product"] == "integrations"
    assert waiting["action"] == "telegram_send_message"
    assert waiting["status"] == "pending"
    assert waiting["payload"]["arguments"] == message
    assert waiting["payload"]["connection"] == "Telegram: resana_telegram_bot"
    stranger = await desk.person("parisa", desk.stack.other_org)
    assert (await stranger.get(f"/platform/v1/approvals/{approval_id}")).status_code == 404
    decided = await sara.post(
        f"/platform/v1/approvals/{approval_id}/decision", json={"decision": "approve"}
    )
    assert decided.status_code == 200, decided.text
    other = await _tool(sara, MESSAGE, {**message, "text": "Something else entirely"})
    assert other["structuredContent"]["status"] == "pending_approval"
    assert other["structuredContent"]["approval_id"] != approval_id
    assert desk.fake.calls(SEND) == []
    done = await _tool(sara, MESSAGE, message)
    assert done["structuredContent"]["status"] == "ok"
    assert done["structuredContent"]["approval_id"] == approval_id
    assert done["structuredContent"]["result"] == {"message_id": "77", "chat_id": "4411"}
    assert desk.fake.last(SEND).json == message
    assert len(desk.fake.calls(SEND)) == 1
    spent = (await sara.get(f"/platform/v1/approvals/{approval_id}")).json()
    assert spent["status"] == "executed"
    anew = await _tool(sara, MESSAGE, message)
    assert anew["structuredContent"]["status"] == "pending_approval"
    assert anew["structuredContent"]["approval_id"] != approval_id
    assert len(desk.fake.calls(SEND)) == 1

    rules = {MESSAGE: "off", SIGNALS: "ask"}
    saved = await owner.put(SETTINGS, json={"tool_rules": rules})
    assert saved.status_code == 200, saved.text
    try:
        found = (await _rpc(sara, "tools/list", {}))["tools"]
        listed = {t["name"]: t for t in found}
        assert MESSAGE not in listed
        assert listed[SIGNALS]["annotations"].get("openWorldHint") is True
        assert (await _tool(sara, MESSAGE, message))["isError"] is True
        asked = await _tool(sara, SIGNALS, {"username": "sara-dev"})
        assert asked["structuredContent"]["status"] == "pending_approval"
    finally:
        cleared = await owner.put(SETTINGS, json=PLAIN)
        assert cleared.json()["tool_rules"] == {}
    trusted = await owner.put(SETTINGS, json={"autonomy": "trusted"})
    assert trusted.status_code == 200, trusted.text
    try:
        direct = await _tool(sara, MESSAGE, {"chat_id": "4411", "text": "Welcome aboard"})
        assert direct["structuredContent"]["status"] == "ok"
        assert direct["structuredContent"].get("approval_id") is None
        assert len(desk.fake.calls(SEND)) == 2
    finally:
        await owner.put(SETTINGS, json=PLAIN)

    amir = await desk.person("amir")
    assert _mine((await _rpc(amir, "tools/list", {}))["tools"]) == [
        "integrations.github_profile",
        "integrations.github_signals",
        "integrations.telegram_deep_link",
    ]
    alerts = len(desk.fake.calls(hook))
    assert (await _tool(amir, ALERT, {"text": "hi"}))["isError"] is True
    assert (await _tool(amir, MESSAGE, message))["isError"] is True
    assert len(desk.fake.calls(hook)) == alerts
    linked = await _tool(amir, "integrations.telegram_deep_link", {"payload": "ref_1"})
    assert linked["structuredContent"]["result"] == {
        "url": "https://t.me/resana_telegram_bot?start=ref_1"
    }
    assert _mine((await _rpc(stranger, "tools/list", {}))["tools"]) == []
    assert (await _tool(stranger, MESSAGE, message))["isError"] is True
    assert (await _tool(sara, "integrations.telegram_fly", {}))["isError"] is True
    assert (await _tool(sara, "integrations.linkedin_share", {"text": "x"}))["isError"] is True
    assert len(desk.fake.calls(SEND)) == 2

    calls = [r for r in await desk.trail(bot["id"]) if r["action"] == "integration.call"]
    assert [(r["meta"]["action"], r["meta"]["status"]) for r in calls] == [
        ("send_message", "ok"),
        ("send_message", "ok"),
        ("deep_link", "ok"),
    ]
    assert calls[0]["actor"] == {
        "type": "agent",
        "id": "mcp:kadr-web",
        "on_behalf_of": desk.stack.uid("sara"),
    }
    assert calls[0]["meta"]["product"] == "copilot"
    assert message["text"] not in json.dumps(calls)
    read_trail = [r for r in await desk.trail(github["id"]) if r["action"] == "integration.call"]
    assert [r["meta"]["status"] for r in read_trail] == ["ok", "not_found"]
    assert len([r for r in await desk.trail(slack["id"]) if r["action"] == "integration.call"]) == 1

    gone = await owner.delete(f"{API}/connections/{bot['id']}")
    assert gone.status_code == 204
    assert _mine((await _rpc(sara, "tools/list", {}))["tools"]) == [
        "integrations.github_profile",
        "integrations.github_signals",
        "integrations.slack_alert",
    ]


async def test_every_family_of_service_answers_through_the_gateway(desk: Desk) -> None:
    sara = await desk.person("sara")
    owner = await desk.person("negar")
    await desk.authorize(
        "linkedin",
        credentials={"client_id": "li-client", "client_secret": "li-secret-value"},
        config={"organization_id": "5515715"},
    )
    await desk.authorize("google", credentials=GOOGLE)
    await desk.connect(
        "instagram", credentials={"access_token": "ig-token"}, config={"ig_user_id": "17890"}
    )
    await desk.connect(
        "whatsapp", credentials={"access_token": "wa-token"}, config={"phone_number_id": "10600"}
    )
    await desk.connect(
        "zoom",
        credentials={"client_secret": "zoom-secret"},
        config={"account_id": "acc_1", "client_id": "zoom-client"},
    )
    await desk.connect("skyroom", credentials={"api_key": "sky-key"})
    await desk.connect("bale", credentials=BOT)
    await desk.connect("rubika", credentials={"bot_token": "RUBIKA-GOOD"})
    await desk.connect(
        "eitaa", credentials={"bot_token": "EITAA-GOOD"}, config={"chat_id": "diginow_jobs"}
    )
    await desk.connect("teams", credentials={"url": f"{desk.origin}/teams/workflows/abc"})
    names = _mine((await _rpc(sara, "tools/list", {}))["tools"])
    prefixes = {name.removeprefix("integrations.").split("_")[0] for name in names}
    assert prefixes == {
        "linkedin",
        "google",
        "instagram",
        "whatsapp",
        "zoom",
        "skyroom",
        "bale",
        "rubika",
        "eitaa",
        "teams",
    }
    assert len(names) == 3 + 5 + 4 + 2 + 2 + 2 + 5 + 2 + 1 + 1

    busy = await _tool(
        sara,
        "integrations.google_free_busy",
        {"start": "2026-11-20T08:00:00Z", "end": "2026-11-20T18:00:00Z"},
    )
    assert busy["structuredContent"]["status"] == "ok"
    assert "primary" in busy["structuredContent"]["result"]["calendars"]
    caption = await _tool(sara, "integrations.instagram_caption", {"title": "Backend engineer"})
    assert caption["structuredContent"]["result"]["caption"].startswith("We are hiring")
    entry = await _tool(
        sara,
        "integrations.skyroom_login_url",
        {"room_id": "4310", "user_id": "cand_1", "nickname": "Sara"},
    )
    assert entry["structuredContent"]["class"] == "write"
    assert entry["structuredContent"]["result"] == {"url": "https://www.skyroom.online/ch/x/t/abc"}
    card = await _tool(sara, "integrations.teams_alert", {"text": "Offer accepted"})
    assert card["structuredContent"]["result"] == {"delivered": True}

    outward = {
        "integrations.linkedin_share": {"text": "We are hiring"},
        "integrations.google_create_event": {
            "summary": "Interview",
            "start": "2026-11-20T10:30:00Z",
            "end": "2026-11-20T11:30:00Z",
            "request_id": "int_77",
        },
        "integrations.google_send_mail": {
            "to": "sara@example.com",
            "subject": "Interview",
            "text": "See you on Saturday.",
        },
        "integrations.instagram_publish": {"image_url": "https://cdn.diginow.example/a.jpg"},
        "integrations.whatsapp_send_template": {"to": "989121234567", "template": "invite"},
        "integrations.zoom_create_meeting": {"topic": "Interview", "start": "2026-11-20T07:00:00Z"},
        "integrations.skyroom_create_room": {"name": "interview-77"},
        "integrations.bale_send_message": {"chat_id": "77", "text": "سلام"},
        "integrations.rubika_send_message": {"chat_id": "b0Abc", "text": "سلام"},
        "integrations.eitaa_send_message": {"text": "فرصت شغلی تازه"},
    }
    before = len(desk.fake.seen)
    approvals = {}
    for name, arguments in outward.items():
        held = await _tool(sara, name, arguments)
        assert held["structuredContent"]["status"] == "pending_approval", (name, held)
        approvals[name] = held["structuredContent"]["approval_id"]
    assert len(desk.fake.seen) == before
    assert len(set(approvals.values())) == len(outward)
    for approval_id in approvals.values():
        decided = await owner.post(
            f"/platform/v1/approvals/{approval_id}/decision", json={"decision": "approve"}
        )
        assert decided.status_code == 200, decided.text
    results = {}
    for name, arguments in outward.items():
        done = await _tool(sara, name, arguments)
        assert done["structuredContent"]["status"] == "ok", (name, done)
        results[name] = done["structuredContent"]["result"]
    assert results["integrations.linkedin_share"]["author"] == "urn:li:organization:5515715"
    assert results["integrations.google_create_event"]["meet_link"].startswith(
        "https://meet.google.com/"
    )
    assert results["integrations.google_send_mail"] == {
        "message_id": "msg_18c",
        "thread_id": "thr_18c",
    }
    assert results["integrations.instagram_publish"]["permalink"].startswith(
        "https://www.instagram.com/p/"
    )
    assert results["integrations.whatsapp_send_template"]["to"] == "989121234567"
    assert results["integrations.zoom_create_meeting"]["join_url"].startswith("https://zoom.us/j/")
    assert results["integrations.skyroom_create_room"] == {"room_id": "4310"}
    assert results["integrations.bale_send_message"] == {"message_id": "77", "chat_id": "77"}
    assert results["integrations.rubika_send_message"]["message_id"] == "rb_31"
    assert results["integrations.eitaa_send_message"]["chat_id"] == "diginow_jobs"
    assert len(desk.fake.calls("/linkedin/rest/posts")) == 1
    assert len(desk.fake.calls("/bale/bot123:GOOD/sendMessage")) == 1
    rejected = await _tool(sara, "integrations.bale_send_message", {"chat_id": "77", "text": "دوم"})
    no = await owner.post(
        f"/platform/v1/approvals/{rejected['structuredContent']['approval_id']}/decision",
        json={"decision": "reject"},
    )
    assert no.status_code == 200, no.text
    still = await _tool(sara, "integrations.bale_send_message", {"chat_id": "77", "text": "دوم"})
    assert still["structuredContent"]["status"] == "pending_approval"
    assert len(desk.fake.calls("/bale/bot123:GOOD/sendMessage")) == 1


async def test_the_copilot_uses_a_connection_and_waits_for_a_person(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    sara = await desk.person("sara")
    monkeypatch.setattr(desk.rt.settings, "integration_apps", {"github": GITHUB})
    await desk.connect("telegram", credentials=BOT)
    await desk.authorize("github")
    note = {"chat_id": "4411", "text": "We liked your Go projects and would like to talk."}
    original = desk.rt.llm
    desk.rt.llm = ScriptedLlm(
        [
            call(SIGNALS, {"username": "sara-dev"}, "Look at her public work"),
            call(MESSAGE, note, "Tell the candidate"),
            finish("Sent the candidate a note about her Go work."),
        ]
    )
    try:
        started = await sara.post(
            "/platform/v1/copilot/runs", json={"goal": "Check Sara's GitHub and write to her"}
        )
        assert started.status_code == 202, started.text
        run = await _wait(sara, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert [s["status"] for s in run["steps"]] == ["ok", "pending_approval"]
        assert run["steps"][0]["result"]["stars"] == 165
        assert desk.fake.calls(SEND) == []
        decided = await sara.post(
            f"/platform/v1/copilot/runs/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code in (200, 202), decided.text
        run = await _wait(sara, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert desk.fake.last(SEND).json == note
        assert len(desk.fake.calls(SEND)) == 1
        assert "165" in desk.rt.llm.prompts[1]
    finally:
        desk.rt.llm = original


async def test_the_catalogue_shows_the_sites_the_overlay_drives(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.companion import service

    monkeypatch.setattr(service, "PAIR_TRIES_PER_MINUTE", 10_000)
    monkeypatch.setattr(service, "PAIRS_PER_HOUR", 10_000)
    sara = await desk.person("sara")
    stranger = await desk.person("parisa", desk.stack.other_org)
    paired_already = (await sara.get("/platform/v1/companion/status")).json()["devices"] > 0
    body = (await sara.get(f"{API}/providers")).json()
    sites = {s["id"]: s for s in body["sites"]}
    assert {
        "jobinja",
        "jobvision",
        "quera",
        "irantalent",
        "e-estekhdam",
        "karboom",
        "divar",
    } <= set(sites)
    assert {s["auth"] for s in sites.values()} == {"companion"}
    assert {s["category"] for s in sites.values()} == {"job_board", "network", "messenger"}
    assert sites["jobinja"]["name_fa"] == "جابینجا"
    assert sites["jobinja"]["api"] is False
    assert sites["linkedin"]["api"] is True
    assert all(s["summary"] and s["hosts"] for s in sites.values())
    assert all("actions" not in s and "fields" not in s for s in sites.values())
    assert all(s["connected"] is paired_already for s in sites.values())
    assert len({p["id"] for p in body["items"]}) == len(body["items"])
    assert all(p["auth"] != "companion" for p in body["items"])

    started = await sara.post("/platform/v1/companion/pairings")
    assert started.status_code == 201, started.text
    paired = await desk.visitor().post(
        "/platform/v1/companion/pair",
        json={
            "code": started.json()["code"],
            "name": "Chrome on a laptop",
            "browser": "Chrome",
            "version": "1.2.0",
        },
    )
    assert paired.status_code == 201, paired.text
    try:
        after = {s["id"]: s for s in (await sara.get(f"{API}/providers")).json()["sites"]}
        assert all(s["connected"] and s["healthy"] for s in after.values())
        theirs = (await stranger.get(f"{API}/providers")).json()["sites"]
        assert not any(s["connected"] or s["healthy"] for s in theirs)
        plain = await desk.visitor().get(
            f"{API}/providers",
            headers={"Authorization": sara.headers["Authorization"]},
        )
        assert not any(s["connected"] for s in plain.json()["sites"])
        foreign = await sara.get(f"{API}/providers", headers={"X-Resana-Org": desk.stack.other_org})
        assert foreign.status_code == 404
    finally:
        device = paired.json()["device"]["id"]
        unpaired = await sara.delete(f"/platform/v1/companion/devices/{device}")
        assert unpaired.status_code == 204, unpaired.text
