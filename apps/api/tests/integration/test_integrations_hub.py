import json
import re

import pytest
from fake_providers import TOKENS
from hub_harness import API, BOT, GITHUB, GOOGLE, LINKEDIN, RETURN, Desk, query_of, s256

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

EVERY = {
    "linkedin",
    "github",
    "google",
    "telegram",
    "bale",
    "rubika",
    "eitaa",
    "instagram",
    "whatsapp",
    "slack",
    "teams",
    "zoom",
    "skyroom",
}
SARA = {"id": "li_782bbtaQ", "name": "Sara Rezaei", "email": "sara@diginow.example"}
GUARD = "X-Telegram-Bot-Api-Secret-Token"
SEND = "/telegram/bot123:GOOD/sendMessage"


async def test_the_catalogue_says_what_each_service_needs(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    sara = await desk.person("sara")
    listed = await sara.get(f"{API}/providers")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    items = {p["id"]: p for p in body["items"]}
    assert set(items) == EVERY
    assert body["redirect_uri"] == f"{desk.stack.platform_url}{API}/oauth/callback"
    assert {p["auth"] for p in items.values()} == {
        "oauth2",
        "bot_token",
        "api_key",
        "webhook_url",
    }
    linkedin = items["linkedin"]
    assert linkedin["pkce"] is False
    assert items["github"]["pkce"] is True
    assert items["google"]["pkce"] is True
    assert linkedin["scopes"] == ["openid", "profile", "email", "w_member_social"]
    assert linkedin["scopes_for"] == {
        "organization_id": ["w_organization_social", "r_organization_social"]
    }
    assert linkedin["redirect_uri"] == body["redirect_uri"]
    assert items["telegram"]["redirect_uri"] is None
    assert {f["name"]: (f["secret"], f["required"]) for f in linkedin["fields"]} == {
        "client_id": (False, True),
        "client_secret": (True, True),
        "organization_id": (False, False),
    }
    assert [a["tool"] for a in items["telegram"]["actions"]] == [
        "integrations.telegram_send_message",
        "integrations.telegram_deep_link",
        "integrations.telegram_enable_updates",
        "integrations.telegram_disable_updates",
        "integrations.telegram_answer_callback",
    ]
    assert {a["name"]: a["class"] for a in items["google"]["actions"]} == {
        "profile": "read",
        "free_busy": "read",
        "create_event": "outward",
        "cancel_event": "outward",
        "send_mail": "outward",
    }
    for action in (a for p in items.values() for a in p["actions"]):
        assert action["input_schema"]["type"] == "object"
        assert action["class"] in ("read", "write", "outward")
        assert action["description"]
    assert {p["id"] for p in items.values() if p["webhooks"]} == {
        "telegram",
        "bale",
        "rubika",
        "whatsapp",
    }
    assert {p["id"] for p in items.values() if p["profile_import"]} == {
        "linkedin",
        "github",
        "google",
    }
    for name in ("linkedin", "google", "instagram", "whatsapp", "zoom", "skyroom"):
        assert items[name]["needs_partner"]
    assert items["google"]["app_configured"] is False

    monkeypatch.setattr(
        desk.rt.settings,
        "integration_apps",
        {"google": {"client_id": "dep-client", "client_secret": "dep-secret-value"}},
    )
    again = await sara.get(f"{API}/providers")
    google = {p["id"]: p for p in again.json()["items"]}["google"]
    assert google["app_configured"] is True
    assert all(f["required"] is False for f in google["fields"])
    assert "dep-secret-value" not in again.text
    assert (await desk.visitor().get(f"{API}/providers")).status_code == 401


async def test_a_bot_is_connected_checked_and_used(desk: Desk) -> None:
    sara = await desk.person("sara")
    owner = await desk.person("negar")
    body = {"provider": "telegram", "credentials": BOT, "config": {"chat_id": "@diginow_jobs"}}
    assert (await sara.post(f"{API}/connections", json=body)).status_code == 403
    wrong = await owner.post(
        f"{API}/connections", json={**body, "credentials": {"bot_token": "999:BAD"}}
    )
    assert wrong.status_code == 422, wrong.text
    assert wrong.json()["code"] == "CORE_CONNECTION_UNAUTHORIZED"
    assert (
        await owner.post(f"{API}/connections", json={"provider": "telegram"})
    ).status_code == 422
    assert (await owner.post(f"{API}/connections", json={"provider": "myspace"})).status_code == 422

    made = await owner.post(f"{API}/connections", json=body)
    assert made.status_code == 201, made.text
    bot = made.json()
    assert bot["status"] == "active"
    assert bot["authorize_url"] is None
    assert bot["display_name"] == "Telegram: resana_telegram_bot"
    assert bot["config"] == {"chat_id": "@diginow_jobs", "bot_username": "resana_telegram_bot"}
    assert bot["webhook_url"].startswith(f"{desk.stack.platform_url}{API}/webhooks/{bot['id']}/")
    assert "123:GOOD" not in made.text
    assert desk.fake.last("/telegram/bot123:GOOD/getMe").method == "POST"
    stored = await desk.stack.platform_rows(
        "select config, secret_sealed, kind from platform.connections where id = :id", id=bot["id"]
    )
    assert stored[0]["kind"] == "hub"
    assert "123:GOOD" not in json.dumps(stored[0]["config"])
    assert "123:GOOD" not in stored[0]["secret_sealed"]
    assert await desk.sealed(bot["id"]) == {"bot_token": "123:GOOD"}
    listed = (await sara.get(f"{API}/connections")).json()["items"]
    assert [c["id"] for c in listed if not c["legacy"]] == [bot["id"]]

    text = "A new job is open"
    sent = await desk.act(
        bot["id"],
        "send_message",
        {
            "text": text,
            "buttons": [
                {"text": "Apply", "url": "https://jobs.diginow.example/j/1"},
                {"text": "Refer a friend", "data": "refer:job_1"},
            ],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json() == {
        "connection_id": bot["id"],
        "provider": "telegram",
        "result": {"message_id": "77", "chat_id": "@diginow_jobs"},
    }
    assert desk.fake.last(SEND).json == {
        "chat_id": "@diginow_jobs",
        "text": text,
        "reply_markup": {
            "inline_keyboard": [
                [{"text": "Apply", "url": "https://jobs.diginow.example/j/1"}],
                [{"text": "Refer a friend", "callback_data": "refer:job_1"}],
            ]
        },
    }
    heavy = await desk.act(
        bot["id"], "send_message", {"text": "x", "buttons": [{"text": "Long", "data": "d" * 65}]}
    )
    assert heavy.status_code == 422
    assert heavy.json()["code"] == "CORE_PROVIDER_BAD_REQUEST"
    assert (
        await desk.act(bot["id"], "send_message", {"text": "hi"}, who="amir")
    ).status_code == 403
    link = await desk.act(bot["id"], "deep_link", {"payload": "ref-abc_1"}, who="amir")
    assert link.json()["result"] == {"url": "https://t.me/resana_telegram_bot?start=ref-abc_1"}
    assert (await desk.act(bot["id"], "deep_link", {"payload": "has spaces"})).status_code == 422
    assert (await desk.act(bot["id"], "sing", {})).status_code == 404
    by_name = await sara.post(
        f"{API}/providers/telegram/actions/send_message",
        json={"arguments": {"chat_id": "4411", "text": "Hello Sara"}},
    )
    assert by_name.status_code == 200, by_name.text
    assert by_name.json()["connection_id"] == bot["id"]
    assert desk.fake.last(SEND).json == {"chat_id": "4411", "text": "Hello Sara"}
    under = await desk.act(bot["id"], "send_message", {"text": "Filled", "reply_to": "77"})
    assert under.status_code == 200, under.text
    assert desk.fake.last(SEND).json == {
        "chat_id": "@diginow_jobs",
        "text": "Filled",
        "reply_parameters": {"message_id": 77, "allow_sending_without_reply": True},
    }

    on = await desk.act(bot["id"], "enable_updates", {})
    assert on.json()["result"] == {"enabled": True, "url": bot["webhook_url"]}
    hook = desk.fake.last("/telegram/bot123:GOOD/setWebhook").json
    assert hook["url"] == bot["webhook_url"]
    assert hook["allowed_updates"] == ["message", "callback_query"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,256}", hook["secret_token"])
    path = bot["webhook_url"].removeprefix(desk.stack.platform_url)
    visitor = desk.visitor()
    update = {
        "update_id": 1,
        "message": {
            "message_id": 5,
            "chat": {"id": 4411},
            "from": {"id": 4411, "first_name": "Sara", "last_name": "Rezaei"},
            "text": "/start ref-abc_1",
        },
    }
    guard = {GUARD: hook["secret_token"]}
    assert (await visitor.post(path, json=update)).status_code == 401
    assert (await visitor.post(path, json=update, headers={GUARD: "guess"})).status_code == 401
    elsewhere = f"{path.rsplit('/', 1)[0]}/{'x' * 32}"
    assert (await visitor.post(elsewhere, json=update, headers=guard)).status_code == 404
    heard = await visitor.post(path, json=update, headers=guard)
    assert heard.status_code == 200, heard.text
    assert heard.json() == {"ok": True, "events": 1}
    tap = {
        "update_id": 2,
        "callback_query": {
            "id": "cbq_9",
            "from": {"id": 4411, "first_name": "Sara"},
            "message": {"message_id": 77, "chat": {"id": 4411}},
            "data": "refer:job_1",
        },
    }
    assert (await visitor.post(path, json=tap, headers=guard)).json()["events"] == 1
    assert (await visitor.post(path, content=b"not json", headers=guard)).status_code == 400
    await desk.stack.pump()
    events = [
        e
        for e in desk.stack.core_events("core.integration")
        if e.data.get("connection_id") == bot["id"]
    ]
    assert [(e.type, e.data["kind"], e.data["payload"]) for e in events] == [
        ("core.integration.message", "start", "ref-abc_1"),
        ("core.integration.message", "tap", "refer:job_1"),
    ]
    assert events[0].tenantid == desk.stack.org
    assert events[0].data["chat_id"] == "4411"
    assert set(events[0].data) == {
        "event_id",
        "connection_id",
        "provider",
        "kind",
        "chat_id",
        "payload",
    }
    told = await sara.get(f"{API}/events/{events[0].data['event_id']}")
    assert told.json() == {
        "provider": "telegram",
        "connection_id": bot["id"],
        "kind": "start",
        "payload": "ref-abc_1",
        "chat_id": "4411",
        "message_id": "5",
        "from_id": "4411",
        "from_name": "Sara Rezaei",
    }
    stranger = await desk.person("parisa", desk.stack.other_org)
    assert (await stranger.get(f"{API}/events/{events[0].data['event_id']}")).status_code == 404
    answered = await desk.act(
        bot["id"], "answer_callback", {"callback_query_id": "cbq_9", "text": "Thank you"}
    )
    assert answered.json()["result"] == {"answered": True}
    assert desk.fake.last("/telegram/bot123:GOOD/answerCallbackQuery").json == {
        "callback_query_id": "cbq_9",
        "text": "Thank you",
    }

    bale = await desk.connect("bale", credentials=BOT)
    assert bale["display_name"] == "Bale: resana_bale_bot"
    await desk.act(bale["id"], "enable_updates", {})
    assert "secret_token" not in desk.fake.last("/bale/bot123:GOOD/setWebhook").json
    said = {
        "update_id": 3,
        "message": {
            "message_id": 9,
            "chat": {"id": 77},
            "from": {"id": 77, "first_name": "Ali"},
            "text": "سلام",
        },
    }
    bale_path = bale["webhook_url"].removeprefix(desk.stack.platform_url)
    assert (await visitor.post(bale_path, json=said)).json() == {"ok": True, "events": 1}
    linked = await desk.act(bale["id"], "deep_link", {"payload": "c_42"})
    assert linked.json()["result"] == {"url": "https://ble.ir/resana_bale_bot?start=c_42"}
    assert (await desk.act(bale["id"], "send_message", {"text": "hi"})).status_code == 422
    answered_under = await desk.act(
        bale["id"], "send_message", {"chat_id": "77", "text": "تکمیل شد", "reply_to": "9"}
    )
    assert answered_under.status_code == 200, answered_under.text
    assert desk.fake.last("/bale/bot123:GOOD/sendMessage").json == {
        "chat_id": "77",
        "text": "تکمیل شد",
        "reply_to_message_id": 9,
    }
    off = await desk.act(bale["id"], "disable_updates", {})
    assert off.json()["result"] == {"enabled": False}
    assert desk.fake.last("/bale/bot123:GOOD/deleteWebhook").json == {}

    checked = await owner.post(f"{API}/connections/{bot['id']}/check")
    assert checked.json()["status"] == "active"
    assert checked.json()["detail"] == "resana_telegram_bot"
    trail = await desk.trail(bot["id"])
    assert trail[0]["action"] == "connection.created"
    calls = [
        (row["meta"]["action"], row["meta"]["class"], row["meta"]["status"], row["actor"]["type"])
        for row in trail
        if row["action"] == "integration.call"
    ]
    assert ("send_message", "outward", "ok", "user") in calls
    assert ("send_message", "outward", "bad_request", "user") in calls
    assert ("deep_link", "read", "ok", "user") in calls
    assert [r["meta"]["events"] for r in trail if r["action"] == "integration.webhook"] == [1, 1]
    assert "123:GOOD" not in json.dumps(trail)
    assert hook["secret_token"] not in json.dumps(trail)
    assert text not in json.dumps(trail)


async def test_oauth_follows_each_providers_rules(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.api import v1_hub
    from kadr_platform.integrations import hub

    owner = await desk.person("negar")
    sara = await desk.person("sara")
    body = {
        "provider": "linkedin",
        "credentials": LINKEDIN,
        "config": {"organization_id": "5515715"},
        "return_to": RETURN,
    }
    away = await owner.post(
        f"{API}/connections", json={**body, "return_to": "https://evil.example/x"}
    )
    assert away.status_code == 422, away.text
    assert (
        await owner.post(f"{API}/connections", json={"provider": "linkedin"})
    ).status_code == 422
    made = await owner.post(f"{API}/connections", json=body)
    assert made.status_code == 201, made.text
    pending = made.json()
    assert pending["status"] == "pending"
    assert "li-secret-value" not in made.text
    asked = query_of(pending["authorize_url"])
    assert pending["authorize_url"].startswith(f"{desk.origin}/linkedin/oauth/authorize?")
    assert asked["response_type"] == "code"
    assert asked["client_id"] == "li-client"
    assert asked["redirect_uri"] == f"{desk.stack.platform_url}{API}/oauth/callback"
    assert asked["scope"].split() == [
        "openid",
        "profile",
        "email",
        "w_member_social",
        "w_organization_social",
        "r_organization_social",
    ]
    assert asked["state"].startswith("linkedin.")
    assert "code_challenge" not in asked
    waiting = await owner.post(f"{API}/connections/{pending['id']}/check")
    assert waiting.json()["status"] == "pending"
    assert (await desk.act(pending["id"], "share", {"text": "x"})).status_code == 409

    visitor = desk.visitor()
    callback = f"{API}/oauth/callback"
    forged = await visitor.get(
        callback, params={"code": "good-code", "state": f"{asked['state'][:-6]}AAAAAA"}
    )
    assert forged.status_code == 400
    swapped = await visitor.get(
        callback,
        params={"code": "good-code", "state": asked["state"].replace("linkedin.", "github.", 1)},
    )
    assert swapped.status_code == 400
    assert (await visitor.get(callback, params={"code": "good-code"})).status_code == 400
    denied = await desk.land(pending["authorize_url"], error="access_denied")
    assert denied == {
        "status": "error",
        "provider": "linkedin",
        "reason": "access_denied",
        "to": RETURN,
    }
    stolen = await desk.land(pending["authorize_url"], code="stolen-code")
    assert stolen["status"] == "error"
    assert stolen["connection"] == pending["id"]
    assert desk.fake.calls("/linkedin/v2/userinfo") == []
    assert await desk.status(pending["id"]) == "error"

    landed = await desk.land(pending["authorize_url"], code="good-code")
    assert landed == {
        "status": "connected",
        "provider": "linkedin",
        "connection": pending["id"],
        "to": RETURN,
    }
    exchange = desk.fake.last("/linkedin/oauth/token")
    assert exchange.form == {
        "grant_type": "authorization_code",
        "code": "good-code",
        "redirect_uri": asked["redirect_uri"],
        "client_id": "li-client",
        "client_secret": "li-secret-value",
    }
    seen = desk.fake.last("/linkedin/v2/userinfo")
    assert seen.headers["authorization"] == f"Bearer {TOKENS['linkedin']}"
    page = (await owner.get(f"{API}/connections/{pending['id']}")).json()
    assert page["status"] == "active"
    assert page["display_name"] == "LinkedIn: Sara Rezaei"
    assert page["config"] == {
        "client_id": "li-client",
        "organization_id": "5515715",
        "account": SARA,
        "scopes": ["openid", "profile", "email"],
    }
    stored = await desk.stack.platform_rows(
        "select config, secret_sealed from platform.connections where id = :id", id=pending["id"]
    )
    for secret in ("li-secret-value", TOKENS["linkedin"], "linkedin-refresh-1"):
        assert secret not in stored[0]["secret_sealed"]
        assert secret not in json.dumps(stored[0]["config"])
    sealed = await desk.sealed(pending["id"])
    assert sealed["access_token"] == TOKENS["linkedin"]
    assert sealed["refresh_token"] == "linkedin-refresh-1"
    trail = await desk.trail(pending["id"])
    assert [row["action"] for row in trail] == ["connection.created", "connection.authorized"]
    assert TOKENS["linkedin"] not in json.dumps(trail)

    monkeypatch.setattr(desk.rt.settings, "integration_apps", {"github": GITHUB})
    github = await desk.connect("github")
    asked = query_of(github["authorize_url"])
    assert github["authorize_url"].startswith(f"{desk.origin}/github/login/oauth/authorize?")
    assert asked["client_id"] == "gh-app"
    assert asked["scope"] == "read:user user:email"
    assert asked["code_challenge_method"] == "S256"
    assert (await desk.land(github["authorize_url"], code="good-code"))["status"] == "connected"
    exchange = desk.fake.last("/github/login/oauth/access_token")
    assert exchange.headers["accept"] == "application/json"
    assert exchange.form["client_id"] == "gh-app"
    assert exchange.form["client_secret"] == "gh-app-secret"
    assert s256(exchange.form["code_verifier"]) == asked["code_challenge"]
    assert "client_secret" not in await desk.sealed(github["id"])

    google = await desk.connect("google", credentials=GOOGLE)
    asked = query_of(google["authorize_url"])
    assert google["authorize_url"].startswith(f"{desk.origin}/google/o/oauth2/v2/auth?")
    assert asked["access_type"] == "offline"
    assert asked["prompt"] == "consent"
    assert asked["include_granted_scopes"] == "true"
    assert asked["scope"].split() == [
        "openid",
        "email",
        "profile",
        "https://www.googleapis.com/auth/calendar.events",
        "https://www.googleapis.com/auth/calendar.freebusy",
        "https://www.googleapis.com/auth/gmail.send",
    ]
    assert (await desk.land(google["authorize_url"], code="good-code"))["status"] == "connected"
    exchange = desk.fake.last("/google/token")
    assert s256(exchange.form["code_verifier"]) == asked["code_challenge"]
    assert exchange.form["client_secret"] == "g-secret-value"

    monkeypatch.setattr(hub, "STATE_SECONDS", -5)
    late = await desk.connect("google", credentials=GOOGLE)
    expired = await visitor.get(
        callback,
        params={"code": "good-code", "state": query_of(late["authorize_url"])["state"]},
    )
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"]
    monkeypatch.setattr(hub, "STATE_SECONDS", 600)

    mine = await desk.authorize("linkedin", credentials=LINKEDIN, who="sara", personal=True)
    assert mine["personal"] is True
    assert mine["user_id"] == desk.stack.uid("sara")
    assert query_of((await desk.connect("linkedin", credentials=LINKEDIN))["authorize_url"])[
        "scope"
    ].split() == ["openid", "profile", "email", "w_member_social"]
    leila = await desk.person("leila")
    seen_by_leila = [c["id"] for c in (await leila.get(f"{API}/connections")).json()["items"]]
    assert mine["id"] not in seen_by_leila
    assert pending["id"] in seen_by_leila
    assert (await leila.get(f"{API}/connections/{mine['id']}")).status_code == 404
    assert (await leila.delete(f"{API}/connections/{mine['id']}")).status_code == 404
    assert (await sara.delete(f"{API}/connections/{pending['id']}")).status_code == 403
    assert (await sara.delete(f"{API}/connections/{mine['id']}")).status_code == 204

    monkeypatch.setattr(v1_hub, "PUBLIC_PER_MINUTE", 1)
    throttled = await visitor.get(callback, params={"code": "good-code", "state": "x.y"})
    assert throttled.status_code == 429
    assert int(throttled.headers["retry-after"]) >= 1


async def test_a_connection_belongs_to_one_company(desk: Desk) -> None:
    owner = await desk.person("negar")
    stranger = await desk.person("parisa", desk.stack.other_org)
    bot = await desk.connect("telegram", credentials=BOT, config={"chat_id": "@diginow_jobs"})
    theirs = (await stranger.get(f"{API}/connections")).json()["items"]
    assert [c for c in theirs if not c["legacy"]] == []
    one = f"{API}/connections/{bot['id']}"
    send = {"arguments": {"text": "hi"}}
    for refused in (
        await stranger.get(one),
        await stranger.post(f"{one}/check"),
        await stranger.post(f"{one}/actions/send_message", json=send),
        await stranger.post(f"{one}/authorize", json={}),
        await stranger.delete(one),
        await stranger.post(f"{API}/providers/telegram/actions/send_message", json=send),
    ):
        assert refused.status_code == 404, refused.text
    assert desk.fake.calls(SEND) == []
    outsider = await desk.person("parisa")
    assert (await outsider.get(f"{API}/connections")).status_code == 404
    assert (await outsider.post(f"{one}/actions/send_message", json=send)).status_code == 404

    pazira = await desk.service("pazira")
    first_day = {"arguments": {"text": "Your first day is on Saturday"}}
    by_provider = f"{API}/providers/telegram/actions/send_message"
    done = await pazira.post(by_provider, json=first_day, headers={"Idempotency-Key": "day-42"})
    assert done.status_code == 200, done.text
    again = await pazira.post(by_provider, json=first_day, headers={"Idempotency-Key": "day-42"})
    assert again.json() == done.json()
    assert again.headers["idempotent-replayed"] == "true"
    assert len(desk.fake.calls(SEND)) == 1
    calls = [r for r in await desk.trail(bot["id"]) if r["action"] == "integration.call"]
    assert len(calls) == 1
    assert calls[0]["actor"]["type"] == "service"
    assert calls[0]["meta"]["product"] == "pazira"
    by_service = await pazira.post(
        f"{API}/connections", json={"provider": "telegram", "credentials": BOT}
    )
    assert by_service.status_code == 403

    other = await desk.connect("bale", credentials=BOT, who="parisa", org=desk.stack.other_org)
    assert (await owner.get(f"{API}/connections/{other['id']}")).status_code == 404
    assert (await desk.act(other["id"], "deep_link", {"payload": "x"})).status_code == 404
    assert other["webhook_url"] != bot["webhook_url"]
    key = bot["webhook_url"].rsplit("/", 1)[-1]
    crossed = await desk.visitor().post(f"{API}/webhooks/{other['id']}/{key}", json={})
    assert crossed.status_code == 404

    assert (await owner.delete(one)).status_code == 204
    assert (await owner.get(one)).status_code == 404
    assert (await pazira.post(by_provider, json=first_day)).status_code == 404
    row = (
        await desk.stack.platform_rows(
            "select status, secret_sealed, revoked_at from platform.connections where id = :id",
            id=bot["id"],
        )
    )[0]
    assert row["status"] == "revoked"
    assert row["secret_sealed"] is None
    assert row["revoked_at"] is not None
    path = bot["webhook_url"].removeprefix(desk.stack.platform_url)
    assert (await desk.visitor().post(path, json={})).status_code == 404
    await desk.stack.pump()
    revoked = [
        e
        for e in desk.stack.core_events("core.connection")
        if e.data.get("connection_id") == bot["id"]
    ]
    assert [e.type for e in revoked] == ["core.connection.created", "core.connection.revoked"]


async def test_a_candidate_brings_a_profile_from_another_account(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor = desk.visitor()
    apply_page = "http://localhost:3000/jobs/backend/apply"
    start = {"provider": "linkedin", "org_id": desk.stack.org, "return_to": apply_page}
    unset = await visitor.post(f"{API}/profile-import/start", json=start)
    assert unset.status_code == 409, unset.text
    assert unset.json()["code"] == "CORE_PROVIDER_NOT_SET_UP"
    no_profile = await visitor.post(
        f"{API}/profile-import/start", json={**start, "provider": "telegram"}
    )
    assert no_profile.status_code == 422

    await desk.authorize("linkedin", credentials=LINKEDIN)
    before = await desk.stack.platform_rows(
        "select count(*) as n from platform.connections where org_id = :o", o=desk.stack.org
    )
    away = await visitor.post(
        f"{API}/profile-import/start", json={**start, "return_to": "https://evil.example/apply"}
    )
    assert away.status_code == 422
    begun = await visitor.post(f"{API}/profile-import/start", json=start)
    assert begun.status_code == 200, begun.text
    assert begun.json()["provider"] == "linkedin"
    asked = query_of(begun.json()["authorize_url"])
    assert asked["scope"] == "openid profile email"
    assert asked["client_id"] == "li-client"
    denied = await desk.land(begun.json()["authorize_url"], error="user_cancelled_login")
    assert denied == {
        "status": "error",
        "provider": "linkedin",
        "reason": "user_cancelled_login",
        "to": apply_page,
    }
    landed = await desk.land(begun.json()["authorize_url"], code="good-code")
    assert landed["status"] == "imported"
    assert landed["provider"] == "linkedin"
    assert landed["to"] == apply_page
    taken = await visitor.get(f"{API}/profile-import/{landed['import']}")
    assert taken.status_code == 200, taken.text
    assert taken.json() == {
        "provider": "linkedin",
        "org_id": desk.stack.org,
        "profile": {
            "id": "li_782bbtaQ",
            "name": "Sara Rezaei",
            "given_name": "Sara",
            "family_name": "Rezaei",
            "email": "sara@diginow.example",
            "email_verified": True,
            "picture": "https://media.example/sara.jpg",
            "locale": {"country": "IR", "language": "fa"},
            "profile_url": "",
        },
    }
    assert (await visitor.get(f"{API}/profile-import/{landed['import']}")).status_code == 404
    assert (await visitor.get(f"{API}/profile-import/guess")).status_code == 404

    monkeypatch.setattr(desk.rt.settings, "integration_apps", {"github": GITHUB, "google": GOOGLE})
    begun = await visitor.post(f"{API}/profile-import/start", json={**start, "provider": "github"})
    asked = query_of(begun.json()["authorize_url"])
    landed = await desk.land(begun.json()["authorize_url"], code="good-code")
    exchange = desk.fake.last("/github/login/oauth/access_token")
    assert s256(exchange.form["code_verifier"]) == asked["code_challenge"]
    profile = (await visitor.get(f"{API}/profile-import/{landed['import']}")).json()["profile"]
    assert profile["login"] == "sara-dev"
    assert profile["profile_url"] == "https://github.com/sara-dev"
    assert profile["languages"][0] == {"name": "Go", "repositories": 2}
    assert profile["stars"] == 165

    begun = await visitor.post(f"{API}/profile-import/start", json={**start, "provider": "google"})
    assert query_of(begun.json()["authorize_url"])["scope"] == "openid email profile"
    landed = await desk.land(begun.json()["authorize_url"], code="good-code")
    profile = (await visitor.get(f"{API}/profile-import/{landed['import']}")).json()["profile"]
    assert profile["email"] == "sara@diginow.example"
    assert profile["email_verified"] is True

    after = await desk.stack.platform_rows(
        "select count(*) as n from platform.connections where org_id = :o", o=desk.stack.org
    )
    assert after == before
    imported = await desk.stack.platform_rows(
        "select actor, meta from platform.audit_events where org_id = :o and action = :a order by id desc "
        "limit 3",
        o=desk.stack.org,
        a="integration.profile_imported",
    )
    assert sorted(row["meta"]["provider"] for row in imported) == ["github", "google", "linkedin"]
    assert "sara@diginow.example" not in json.dumps(imported)
