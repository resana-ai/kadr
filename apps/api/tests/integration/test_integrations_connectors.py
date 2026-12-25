import base64
import email
import email.policy
import hashlib
import hmac
import json
import time

import pytest
from fake_providers import TOKENS
from fastapi.responses import JSONResponse
from hub_harness import API, GITHUB, GOOGLE, LINKEDIN, RETURN, Desk, Recorder

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

POSTS = "/linkedin/rest/posts"
FREE_BUSY = "/google/calendar/v3/freeBusy"
EVENTS = "/google/calendar/v3/calendars/primary/events"
WINDOW = {"start": "2026-11-20T08:00:00Z", "end": "2026-11-20T18:00:00Z"}


async def test_linkedin_publishes_as_the_company_page(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.integrations import base

    owner = await desk.person("negar")
    page = await desk.authorize(
        "linkedin", credentials=LINKEDIN, config={"organization_id": "5515715"}
    )
    job = {
        "text": "We are hiring a backend engineer in Tehran.",
        "url": "https://jobs.diginow.example/j/backend",
        "title": "Backend engineer",
        "description": "Go, PostgreSQL, hybrid.",
    }
    shared = await desk.act(page["id"], "share", job, key="job-1-linkedin")
    assert shared.status_code == 200, shared.text
    assert shared.json()["result"] == {
        "post_id": "urn:li:share:7001",
        "url": "https://www.linkedin.com/feed/update/urn:li:share:7001/",
        "author": "urn:li:organization:5515715",
    }
    post = desk.fake.last(POSTS)
    assert post.method == "POST"
    assert post.headers["authorization"] == f"Bearer {TOKENS['linkedin']}"
    assert post.headers["x-restli-protocol-version"] == "2.0.0"
    assert post.headers["linkedin-version"] == "202610"
    assert post.json == {
        "author": "urn:li:organization:5515715",
        "commentary": job["text"],
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
        "content": {
            "article": {
                "source": job["url"],
                "title": "Backend engineer",
                "description": "Go, PostgreSQL, hybrid.",
            }
        },
    }
    replay = await desk.act(page["id"], "share", job, key="job-1-linkedin")
    assert replay.json() == shared.json()
    assert replay.headers["idempotent-replayed"] == "true"
    assert len(desk.fake.calls(POSTS)) == 1

    log = Recorder()
    monkeypatch.setattr(base, "log", log)
    desk.fake.failures[POSTS] = [503, 429]
    patient = await desk.act(page["id"], "share", {"text": "Second post"})
    assert patient.status_code == 200, patient.text
    assert len(desk.fake.calls(POSTS)) == 4
    assert log.lines == [
        ("integration.retry", {"provider": "linkedin", "attempt": 1, "code": "unavailable"}),
        ("integration.retry", {"provider": "linkedin", "attempt": 2, "code": "rate_limited"}),
    ]
    desk.fake.failures[POSTS] = [500, 502, 504]
    down = await desk.act(page["id"], "share", {"text": "Third post"})
    assert down.status_code == 503
    assert down.json()["code"] == "CORE_PROVIDER_UNAVAILABLE"
    assert len(desk.fake.calls(POSTS)) == 7
    assert TOKENS["linkedin"] not in json.dumps(log.lines)
    desk.fake.replies[POSTS] = JSONResponse(
        {"message": "Too many requests"}, 429, headers={"Retry-After": "120"}
    )
    limited = await desk.act(page["id"], "share", {"text": "Fourth post"})
    assert limited.status_code == 429
    assert limited.json()["code"] == "CORE_PROVIDER_RATE_LIMITED"
    assert limited.headers["retry-after"] == "120"
    assert len(desk.fake.calls(POSTS)) == 8
    assert await desk.status(page["id"]) == "active"

    desk.fake.replies[POSTS] = JSONResponse(
        {"message": "The token used in the request has been revoked by the user"}, 401
    )
    refused = await desk.act(page["id"], "share", {"text": "Fifth post"})
    assert refused.status_code == 422
    assert refused.json()["code"] == "CORE_PROVIDER_UNAUTHORIZED"
    assert await desk.status(page["id"]) == "error"
    assert (await desk.act(page["id"], "share", {"text": "Sixth post"})).status_code == 409
    del desk.fake.replies[POSTS]
    checked = await owner.post(f"{API}/connections/{page['id']}/check")
    assert checked.json()["status"] == "active"

    removed = await desk.act(page["id"], "remove_post", {"post_id": "urn:li:share:7001"})
    assert removed.json()["result"] == {"removed": True, "post_id": "urn:li:share:7001"}
    gone = desk.fake.last(f"{POSTS}/urn:li:share:7001")
    assert gone.method == "DELETE"
    assert gone.raw.endswith("/rest/posts/urn%3Ali%3Ashare%3A7001")
    assert gone.headers["x-restli-method"] == "DELETE"
    assert gone.headers["linkedin-version"] == "202610"

    mine = await desk.authorize("linkedin", credentials=LINKEDIN, who="sara", personal=True)
    own = await desk.act(mine["id"], "share", {"text": "My team is hiring"})
    assert own.json()["result"]["author"] == "urn:li:person:li_782bbtaQ"
    assert "content" not in desk.fake.last(POSTS).json
    sara = await desk.person("sara")
    leila = await desk.person("leila")
    by_provider = f"{API}/providers/linkedin/actions/share"
    as_sara = await sara.post(by_provider, json={"arguments": {"text": "From me"}})
    assert as_sara.json()["connection_id"] == mine["id"]
    as_leila = await leila.post(by_provider, json={"arguments": {"text": "From the page"}})
    assert as_leila.json()["connection_id"] == page["id"]
    pinned = await sara.post(
        by_provider, json={"arguments": {"text": "From the page"}, "connection_id": page["id"]}
    )
    assert pinned.json()["result"]["author"] == "urn:li:organization:5515715"
    product = await desk.service("pazira")
    for_sara = await product.post(
        by_provider,
        json={"arguments": {"text": "Shared for Sara"}, "user_id": desk.stack.uid("sara")},
    )
    assert for_sara.status_code == 200, for_sara.text
    assert for_sara.json()["connection_id"] == mine["id"]
    assert for_sara.json()["result"]["author"] == "urn:li:person:li_782bbtaQ"
    shared_for = [r for r in await desk.trail(mine["id"]) if r["action"] == "integration.call"]
    assert shared_for[-1]["actor"]["type"] == "service"
    assert shared_for[-1]["actor"]["on_behalf_of"] == desk.stack.uid("sara")
    for_the_company = await product.post(by_provider, json={"arguments": {"text": "As a page"}})
    assert for_the_company.json()["connection_id"] == page["id"]
    posts = len(desk.fake.calls(POSTS))
    only_her_own = await product.post(
        by_provider,
        json={
            "arguments": {"text": "Leila has no LinkedIn of her own"},
            "user_id": desk.stack.uid("leila"),
            "personal": True,
        },
    )
    assert only_her_own.status_code == 404
    assert only_her_own.json()["code"] == "CORE_NO_CONNECTION"
    assert len(desk.fake.calls(POSTS)) == posts
    hers = await product.post(
        by_provider,
        json={
            "arguments": {"text": "Sara's own"},
            "user_id": desk.stack.uid("sara"),
            "personal": True,
        },
    )
    assert hers.json()["connection_id"] == mine["id"]
    outsider = await product.post(
        by_provider,
        json={"arguments": {"text": "x"}, "user_id": desk.stack.uid("parisa")},
    )
    assert outsider.status_code == 404
    borrowed = await leila.post(
        by_provider,
        json={"arguments": {"text": "Not mine"}, "user_id": desk.stack.uid("sara")},
    )
    assert borrowed.json()["connection_id"] == page["id"]
    trail = [r for r in await desk.trail(page["id"]) if r["action"] == "integration.call"]
    assert [r["meta"]["status"] for r in trail] == [
        "ok",
        "ok",
        "unavailable",
        "rate_limited",
        "unauthorized",
        "ok",
        "ok",
        "ok",
        "ok",
        "ok",
    ]
    assert job["text"] not in json.dumps(trail)


async def test_google_calendar_meet_and_mail(desk: Desk) -> None:
    owner = await desk.person("negar")
    google = await desk.authorize("google", credentials=GOOGLE)
    assert google["display_name"] == "Google: sara@diginow.example"
    people = ["ali@diginow.example", "maryam@diginow.example"]
    busy = await desk.act(google["id"], "free_busy", {**WINDOW, "calendars": people}, who="amir")
    assert busy.status_code == 200, busy.text
    assert desk.fake.last(FREE_BUSY).json == {
        "timeMin": WINDOW["start"],
        "timeMax": WINDOW["end"],
        "timeZone": "UTC",
        "items": [{"id": "ali@diginow.example"}, {"id": "maryam@diginow.example"}],
    }
    assert busy.json()["result"]["calendars"]["ali@diginow.example"] == {
        "busy": [{"start": "2026-11-20T09:00:00Z", "end": "2026-11-20T10:00:00Z"}],
        "errors": [],
    }

    event = {
        "summary": "Interview: Sara Rezaei, Backend engineer",
        "description": "First technical round.",
        "start": "2026-11-20T10:30:00+03:30",
        "end": "2026-11-20T11:30:00+03:30",
        "time_zone": "Asia/Tehran",
        "attendees": ["sara@example.com", "ali@diginow.example"],
        "request_id": "int_42",
    }
    event_id = hashlib.sha256(b"int_42").hexdigest()[:40]
    made = await desk.act(google["id"], "create_event", event)
    assert made.status_code == 200, made.text
    assert made.json()["result"] == {
        "event_id": event_id,
        "html_link": f"https://calendar.google.com/event?eid={event_id}",
        "meet_link": "https://meet.google.com/abc-defg-hij",
        "status": "confirmed",
    }
    sent = desk.fake.last(EVENTS)
    assert sent.headers["authorization"] == f"Bearer {TOKENS['google']}"
    assert sent.query == {"sendUpdates": "all", "conferenceDataVersion": "1"}
    assert sent.json == {
        "id": event_id,
        "summary": event["summary"],
        "description": "First technical round.",
        "start": {"dateTime": event["start"], "timeZone": "Asia/Tehran"},
        "end": {"dateTime": event["end"], "timeZone": "Asia/Tehran"},
        "attendees": [{"email": "sara@example.com"}, {"email": "ali@diginow.example"}],
        "conferenceData": {
            "createRequest": {
                "requestId": "int_42",
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
    }
    twice = await desk.act(google["id"], "create_event", event)
    assert twice.json()["result"] == made.json()["result"]
    assert len(desk.fake.events) == 1
    assert desk.fake.last(f"{EVENTS}/{event_id}").method == "GET"

    plain = await desk.act(
        google["id"],
        "create_event",
        {**event, "request_id": "", "meet": False, "location": "Office, floor 3"},
    )
    sent = desk.fake.last(EVENTS)
    assert "conferenceData" not in sent.json
    assert "id" not in sent.json
    assert sent.query == {"sendUpdates": "all"}
    assert sent.json["location"] == "Office, floor 3"
    assert plain.json()["result"]["meet_link"] is None
    assert plain.json()["result"]["event_id"] == "evt_2"

    cancelled = await desk.act(google["id"], "cancel_event", {"request_id": "int_42"})
    assert cancelled.json()["result"] == {"cancelled": True}
    gone = desk.fake.last(f"{EVENTS}/{event_id}")
    assert gone.method == "DELETE"
    assert gone.query == {"sendUpdates": "all"}
    again = await desk.act(google["id"], "cancel_event", {"request_id": "int_42"})
    assert again.json()["result"] == {"cancelled": True}
    assert (await desk.act(google["id"], "cancel_event", {"event_id": "evt_2"})).status_code == 200
    assert (await desk.act(google["id"], "cancel_event", {})).status_code == 422

    letter = "سلام سارا، مصاحبه شما شنبه ساعت ۱۰:۳۰ است."
    mailed = await desk.act(
        google["id"],
        "send_mail",
        {
            "to": "sara@example.com",
            "subject": "Your interview at DigiNow",
            "text": letter,
            "reply_to": "hiring@diginow.example",
        },
    )
    assert mailed.json()["result"] == {"message_id": "msg_18c", "thread_id": "thr_18c"}
    raw = desk.fake.last("/google/gmail/v1/users/me/messages/send").json["raw"]
    assert "+" not in raw
    assert "/" not in raw
    message = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)
    assert message["To"] == "sara@example.com"
    assert message["From"] == "sara@diginow.example"
    assert message["Subject"] == "Your interview at DigiNow"
    assert message["Reply-To"] == "hiring@diginow.example"
    assert message.get_content().strip() == letter

    await desk.expire(google["id"])
    assert (await desk.act(google["id"], "free_busy", WINDOW)).status_code == 200
    refresh = desk.fake.last("/google/token")
    assert refresh.form == {
        "grant_type": "refresh_token",
        "refresh_token": "google-refresh-1",
        "client_id": "g-client",
        "client_secret": "g-secret-value",
    }
    renewed = f"Bearer {TOKENS['google']}-refreshed"
    assert desk.fake.last(FREE_BUSY).headers["authorization"] == renewed
    exchanges = len(desk.fake.calls("/google/token"))
    assert (await desk.act(google["id"], "free_busy", WINDOW)).status_code == 200
    assert len(desk.fake.calls("/google/token")) == exchanges
    sealed = await desk.sealed(google["id"])
    assert sealed["refresh_token"] == "google-refresh-1"
    assert sealed["expires_at"] > time.time()

    await desk.expire(google["id"])
    desk.fake.replies["/google/token"] = JSONResponse(
        {"error": "invalid_grant", "error_description": "Token has been expired or revoked."},
        400,
    )
    dead = await desk.act(google["id"], "free_busy", WINDOW)
    assert dead.status_code == 422
    assert dead.json()["code"] == "CORE_CONNECTION_REJECTED"
    assert await desk.status(google["id"]) == "expired"
    assert (await desk.act(google["id"], "free_busy", WINDOW)).status_code == 409
    del desk.fake.replies["/google/token"]
    again_url = await owner.post(
        f"{API}/connections/{google['id']}/authorize", json={"return_to": RETURN}
    )
    assert again_url.status_code == 200, again_url.text
    landed = await desk.land(again_url.json()["authorize_url"], code="good-code")
    assert landed["status"] == "connected"
    assert landed["connection"] == google["id"]
    assert await desk.status(google["id"]) == "active"
    assert (await desk.act(google["id"], "free_busy", WINDOW)).status_code == 200


async def test_github_reads_public_signals_within_the_rate_limit(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(desk.rt.settings, "integration_apps", {"github": GITHUB})
    github = await desk.authorize("github")
    assert github["display_name"] == "GitHub: sara-dev"
    found = await desk.act(github["id"], "signals", {"username": "@sara-dev"}, who="amir")
    assert found.status_code == 200, found.text
    result = found.json()["result"]
    assert result["login"] == "sara-dev"
    assert result["repositories"] == 4
    assert result["forks_of_others"] == 1
    assert result["stars"] == 165
    assert result["languages"] == [
        {"name": "Go", "repositories": 2},
        {"name": "Python", "repositories": 1},
    ]
    assert result["last_push"] == "2026-11-01"
    assert [r["name"] for r in result["top_repositories"]] == [
        "ledger",
        "queue",
        "notes",
        "dotfiles",
    ]
    repos = desk.fake.last("/github/users/sara-dev/repos")
    assert repos.query == {"per_page": "100", "sort": "pushed", "type": "owner"}
    assert repos.headers["accept"] == "application/vnd.github+json"
    assert repos.headers["x-github-api-version"] == "2022-11-28"
    assert repos.headers["authorization"] == f"Bearer {TOKENS['github']}"
    me = await desk.act(github["id"], "profile", {})
    assert me.json()["result"]["login"] == "sara-dev"
    assert me.json()["result"]["member_since"] == "2015-03-04"
    missing = await desk.act(github["id"], "signals", {"username": "ghost"})
    assert missing.status_code == 404
    assert missing.json()["code"] == "CORE_PROVIDER_NOT_FOUND"

    user = "/github/users/sara-dev"
    desk.fake.failures[user] = [429]
    before = len(desk.fake.calls(user))
    assert (await desk.act(github["id"], "signals", {"username": "sara-dev"})).status_code == 200
    assert len(desk.fake.calls(user)) == before + 2
    reset = int(time.time()) + 900
    desk.fake.replies[user] = JSONResponse(
        {"message": "API rate limit exceeded"},
        403,
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset)},
    )
    limited = await desk.act(github["id"], "signals", {"username": "sara-dev"})
    assert limited.status_code == 429
    assert limited.json()["code"] == "CORE_PROVIDER_RATE_LIMITED"
    assert 880 <= int(limited.headers["retry-after"]) <= 900
    assert len(desk.fake.calls(user)) == before + 3
    assert await desk.status(github["id"]) == "active"
    desk.fake.replies[user] = JSONResponse({"message": "Resource not accessible"}, 403)
    closed = await desk.act(github["id"], "signals", {"username": "sara-dev"})
    assert closed.status_code == 422
    assert closed.json()["code"] == "CORE_PROVIDER_FORBIDDEN"


async def test_instagram_publishes_a_picture_with_a_caption(desk: Desk) -> None:
    owner = await desk.person("negar")
    account = {"ig_user_id": "17890"}
    wrong = await owner.post(
        f"{API}/connections",
        json={"provider": "instagram", "credentials": {"access_token": "old"}, "config": account},
    )
    assert wrong.status_code == 422, wrong.text
    assert wrong.json()["code"] == "CORE_CONNECTION_UNAUTHORIZED"
    insta = await desk.connect(
        "instagram", credentials={"access_token": "ig-token"}, config=account
    )
    assert insta["display_name"] == "Instagram: diginow.jobs"
    assert insta["config"] == {"ig_user_id": "17890", "username": "diginow.jobs"}
    assert "ig-token" not in json.dumps(insta)
    words = await desk.act(
        insta["id"],
        "caption",
        {
            "title": "Backend engineer",
            "company": "DigiNow",
            "location": "Tehran",
            "work_mode": "Hybrid",
            "summary": "Go and PostgreSQL.",
            "tags": ["backend", "Go lang", "Backend", "استخدام"],
        },
        who="amir",
    )
    caption = words.json()["result"]["caption"]
    assert caption == (
        "DigiNow is hiring: Backend engineer\n\nTehran · Hybrid\n\nGo and PostgreSQL.\n\n"
        "To apply, open the link in our bio.\n\n#backend #Go_lang #استخدام"
    )

    picture = "https://cdn.diginow.example/jobs/backend.jpg"
    desk.fake.replies["statuses"] = ["IN_PROGRESS", "FINISHED"]
    posted = await desk.act(insta["id"], "publish", {"image_url": picture, "caption": caption})
    assert posted.status_code == 200, posted.text
    assert posted.json()["result"] == {
        "media_id": "media_cont_1",
        "permalink": "https://www.instagram.com/p/media_cont_1/",
    }
    root = "/instagram/v27.0"
    steps = [
        (s.method, s.path)
        for s in desk.fake.seen
        if s.path.startswith(root) and s.path != f"{root}/17890"
    ]
    assert steps == [
        ("POST", f"{root}/17890/media"),
        ("GET", f"{root}/cont_1"),
        ("GET", f"{root}/cont_1"),
        ("POST", f"{root}/17890/media_publish"),
        ("GET", f"{root}/media_cont_1"),
    ]
    media = desk.fake.last(f"{root}/17890/media")
    assert media.json == {"image_url": picture, "caption": caption}
    assert media.headers["authorization"] == "Bearer ig-token"
    assert desk.fake.last(f"{root}/cont_1").query == {"fields": "status_code"}
    assert desk.fake.last(f"{root}/17890/media_publish").json == {"creation_id": "cont_1"}
    assert desk.fake.last(f"{root}/media_cont_1").query == {"fields": "permalink"}

    desk.fake.replies["statuses"] = ["ERROR"]
    failed = await desk.act(insta["id"], "publish", {"image_url": picture})
    assert failed.status_code == 422
    assert failed.json()["code"] == "CORE_PROVIDER_REJECTED"
    desk.fake.replies["statuses"] = ["IN_PROGRESS"]
    slow = await desk.act(insta["id"], "publish", {"image_url": picture})
    assert slow.status_code == 409
    assert slow.json()["code"] == "CORE_PROVIDER_NOT_READY"
    assert len(desk.fake.calls(f"{root}/cont_3")) == 3
    assert len(desk.fake.calls(f"{root}/17890/media_publish")) == 1
    containers = len(desk.fake.calls(f"{root}/17890/media"))
    insecure = await desk.act(insta["id"], "publish", {"image_url": "http://cdn.example/a.jpg"})
    assert insecure.status_code == 422
    assert len(desk.fake.calls(f"{root}/17890/media")) == containers

    left = await desk.act(insta["id"], "publishing_limit", {})
    assert left.json()["result"] == {"used": 3, "limit": 100}
    assert desk.fake.last(f"{root}/17890/content_publishing_limit").query == {
        "fields": "quota_usage,config"
    }
    link = await desk.act(
        insta["id"],
        "bio_link",
        {"url": "https://jobs.diginow.example/?utm_source=old&ref=1", "campaign": "autumn"},
    )
    assert link.json()["result"] == {
        "url": "https://jobs.diginow.example/?ref=1&utm_source=instagram&utm_medium=bio"
        "&utm_campaign=autumn"
    }


async def test_whatsapp_sends_templates_and_takes_signed_replies(desk: Desk) -> None:
    sara = await desk.person("sara")
    made = await desk.connect(
        "whatsapp",
        credentials={"access_token": "wa-token", "app_secret": "wa-app-secret"},
        config={"phone_number_id": "10600"},
    )
    assert made["display_name"] == "WhatsApp Business: DigiNow"
    assert made["config"] == {"phone_number_id": "10600", "display_phone_number": "+98 21 5555"}
    assert len(made["verify_token"]) == 32
    assert "wa-app-secret" not in json.dumps(made)
    messages = "/whatsapp/v21.0/10600/messages"
    sent = await desk.act(
        made["id"],
        "send_template",
        {
            "to": "+989121234567",
            "template": "interview_invite",
            "language": "fa",
            "parameters": ["Sara", "Saturday 10:30"],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["result"] == {"message_id": "wamid.HBgM1", "to": "989121234567"}
    assert desk.fake.last(messages).headers["authorization"] == "Bearer wa-token"
    assert desk.fake.last(messages).json == {
        "messaging_product": "whatsapp",
        "to": "989121234567",
        "type": "template",
        "template": {
            "name": "interview_invite",
            "language": {"code": "fa"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": "Sara"},
                        {"type": "text", "text": "Saturday 10:30"},
                    ],
                }
            ],
        },
    }
    await desk.act(made["id"], "send_text", {"to": "989121234567", "text": "See you then"})
    assert desk.fake.last(messages).json == {
        "messaging_product": "whatsapp",
        "to": "989121234567",
        "type": "text",
        "text": {"body": "See you then"},
    }

    path = made["webhook_url"].removeprefix(desk.stack.platform_url)
    visitor = desk.visitor()
    subscribe = {"hub.mode": "subscribe", "hub.challenge": "1158201444"}
    hello = await visitor.get(path, params={**subscribe, "hub.verify_token": made["verify_token"]})
    assert hello.status_code == 200
    assert hello.text == "1158201444"
    guess = await visitor.get(path, params={**subscribe, "hub.verify_token": "guess"})
    assert guess.status_code == 403
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "1",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "contacts": [
                                    {"wa_id": "989121234567", "profile": {"name": "Sara"}}
                                ],
                                "messages": [
                                    {
                                        "from": "989121234567",
                                        "id": "wamid.IN1",
                                        "type": "text",
                                        "text": {"body": "I can come on Saturday"},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
    ).encode()
    signature = "sha256=" + hmac.new(b"wa-app-secret", body, hashlib.sha256).hexdigest()
    kind = {"Content-Type": "application/json"}
    forged = {**kind, "X-Hub-Signature-256": f"sha256={'0' * 64}"}
    assert (await visitor.post(path, content=body, headers=kind)).status_code == 401
    assert (await visitor.post(path, content=body, headers=forged)).status_code == 401
    changed = body.replace(b"Saturday", b"Sunday")
    signed = {**kind, "X-Hub-Signature-256": signature}
    assert (await visitor.post(path, content=changed, headers=signed)).status_code == 401
    heard = await visitor.post(path, content=body, headers=signed)
    assert heard.status_code == 200, heard.text
    assert heard.json() == {"ok": True, "events": 1}
    await desk.stack.pump()
    event = next(
        e
        for e in desk.stack.core_events("core.integration")
        if e.data.get("connection_id") == made["id"]
    )
    assert event.data["kind"] == "message"
    assert event.data["chat_id"] == ""
    assert "989121234567" not in json.dumps(event.data)
    told = (await sara.get(f"{API}/events/{event.data['event_id']}")).json()
    assert told["text"] == "I can come on Saturday"
    assert told["from_name"] == "Sara"
    assert told["chat_id"] == "989121234567"

    unsigned = await desk.connect(
        "whatsapp", credentials={"access_token": "wa-token"}, config={"phone_number_id": "10600"}
    )
    open_path = unsigned["webhook_url"].removeprefix(desk.stack.platform_url)
    assert (await visitor.post(open_path, content=body, headers=signed)).status_code == 401


async def test_alerts_meeting_rooms_and_the_other_messengers(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await desk.person("negar")
    hook = "/slack/services/T1/B1/good"
    slack = await desk.connect("slack", credentials={"url": f"{desk.origin}{hook}"})
    assert slack["status"] == "active"
    assert desk.fake.last(hook).json == {}
    assert "services/T1" not in json.dumps(slack)
    note = "Sara Rezaei applied for Backend engineer."
    review = "https://app.diginow.example/applications/1"
    alert = await desk.act(
        slack["id"],
        "alert",
        {"title": "New applicant", "text": note, "link": review, "link_label": "Review"},
    )
    assert alert.json()["result"] == {"delivered": True}
    assert desk.fake.last(hook).json == {
        "text": note,
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": "New applicant"}},
            {"type": "section", "text": {"type": "mrkdwn", "text": note}},
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Review"},
                        "url": review,
                    }
                ],
            },
        ],
    }
    for bad in (
        f"{desk.origin}/slack/services/T1/B1/gone",
        "http://127.0.0.2/services/T1/B1/good",
        "ftp://hooks.slack.com/services/T1/B1/good",
    ):
        refused = await owner.post(
            f"{API}/connections", json={"provider": "slack", "credentials": {"url": bad}}
        )
        assert refused.status_code == 422, refused.text
    monkeypatch.setattr(desk.rt.settings, "webhook_allow_private", False)
    private = await owner.post(
        f"{API}/connections",
        json={"provider": "slack", "credentials": {"url": f"{desk.origin}{hook}"}},
    )
    assert private.status_code == 422
    monkeypatch.setattr(desk.rt.settings, "webhook_allow_private", True)

    flow = "/teams/workflows/abc/triggers/manual"
    teams = await desk.connect("teams", credentials={"url": f"{desk.origin}{flow}"})
    offer = "https://app.diginow.example/offers/1"
    told = await desk.act(
        teams["id"],
        "alert",
        {"title": "Offer accepted", "text": "Sara accepted the offer.", "link": offer},
    )
    assert told.json()["result"] == {"delivered": True}
    card = desk.fake.last(flow).json
    assert card["type"] == "message"
    assert card["attachments"][0]["contentType"] == "application/vnd.microsoft.card.adaptive"
    content = card["attachments"][0]["content"]
    assert content["type"] == "AdaptiveCard"
    assert [block["text"] for block in content["body"]] == [
        "Offer accepted",
        "Sara accepted the offer.",
    ]
    assert content["actions"] == [{"type": "Action.OpenUrl", "title": "Open", "url": offer}]

    account = {"account_id": "acc_1", "client_id": "zoom-client"}
    wrong = await owner.post(
        f"{API}/connections",
        json={"provider": "zoom", "credentials": {"client_secret": "nope"}, "config": account},
    )
    assert wrong.status_code == 422
    zoom = await desk.connect("zoom", credentials={"client_secret": "zoom-secret"}, config=account)
    assert zoom["display_name"] == "Zoom: hiring@diginow.example"
    grant = desk.fake.last("/zoom/oauth/token")
    assert grant.query == {"grant_type": "account_credentials", "account_id": "acc_1"}
    basic = base64.b64encode(b"zoom-client:zoom-secret").decode()
    assert grant.headers["authorization"] == f"Basic {basic}"
    meeting = await desk.act(
        zoom["id"],
        "create_meeting",
        {
            "topic": "Interview: Sara Rezaei",
            "start": "2026-11-20T07:00:00Z",
            "duration_minutes": 60,
            "time_zone": "Asia/Tehran",
        },
    )
    assert meeting.json()["result"] == {
        "meeting_id": "88112233",
        "join_url": "https://zoom.us/j/88112233?pwd=x",
        "host_url": "https://zoom.us/s/88112233?zak=y",
        "password": "4321",
    }
    booked = desk.fake.last("/zoom/v2/users/me/meetings")
    assert booked.headers["authorization"] == "Bearer zoom-access"
    assert booked.json == {
        "topic": "Interview: Sara Rezaei",
        "type": 2,
        "start_time": "2026-11-20T07:00:00Z",
        "duration": 60,
        "timezone": "Asia/Tehran",
        "agenda": "",
        "settings": {"waiting_room": True, "join_before_host": False},
    }
    dropped = await desk.act(zoom["id"], "delete_meeting", {"meeting_id": "88112233"})
    assert dropped.json()["result"] == {"cancelled": True}
    assert desk.fake.last("/zoom/v2/meetings/88112233").method == "DELETE"
    assert len(desk.fake.calls("/zoom/oauth/token")) == 2
    assert "zoom-secret" not in json.dumps(await desk.trail(zoom["id"]))

    room_api = "/skyroom/api/sky-key"
    bad_key = await owner.post(
        f"{API}/connections", json={"provider": "skyroom", "credentials": {"api_key": "no"}}
    )
    assert bad_key.status_code == 422
    sky = await desk.connect("skyroom", credentials={"api_key": "sky-key"})
    assert sky["display_name"] == "Skyroom: 2 rooms"
    room = await desk.act(
        sky["id"], "create_room", {"name": "interview-42", "title": "Interview with Sara"}
    )
    assert room.json()["result"] == {"room_id": "4310"}
    assert desk.fake.last(room_api).json == {
        "action": "createRoom",
        "params": {
            "name": "interview-42",
            "title": "Interview with Sara",
            "guest_login": False,
            "op_login_first": True,
            "max_users": 10,
        },
    }
    entry = await desk.act(
        sky["id"],
        "login_url",
        {"room_id": "4310", "user_id": "cand_1", "nickname": "Sara", "ttl_seconds": 3600},
    )
    assert entry.json()["result"] == {"url": "https://www.skyroom.online/ch/x/t/abc"}
    assert desk.fake.last(room_api).json == {
        "action": "createLoginUrl",
        "params": {
            "room_id": 4310,
            "user_id": "cand_1",
            "nickname": "Sara",
            "access": 1,
            "concurrent": 1,
            "language": "en",
            "ttl": 3600,
        },
    }

    rubika = await desk.connect("rubika", credentials={"bot_token": "RUBIKA-GOOD"})
    assert rubika["display_name"] == "Rubika: resana_rubika"
    said = await desk.act(
        rubika["id"],
        "send_message",
        {"chat_id": "b0Abc", "text": "سلام", "buttons": [{"text": "Apply", "data": "apply:1"}]},
    )
    assert said.json()["result"] == {"message_id": "rb_31", "chat_id": "b0Abc"}
    assert desk.fake.last("/rubika/v3/RUBIKA-GOOD/sendMessage").json == {
        "chat_id": "b0Abc",
        "text": "سلام",
        "inline_keypad": {
            "rows": [{"buttons": [{"id": "apply:1", "type": "Simple", "button_text": "Apply"}]}]
        },
    }
    await desk.act(rubika["id"], "enable_updates", {})
    assert desk.fake.last("/rubika/v3/RUBIKA-GOOD/updateBotEndpoints").json == {
        "url": rubika["webhook_url"],
        "type": "ReceiveUpdate",
    }
    heard = await desk.visitor().post(
        rubika["webhook_url"].removeprefix(desk.stack.platform_url),
        json={
            "update": {
                "type": "NewMessage",
                "chat_id": "b0Abc",
                "new_message": {"message_id": "m1", "sender_id": "u0Xyz", "text": "/start c_7"},
            }
        },
    )
    assert heard.json() == {"ok": True, "events": 1}

    eitaa = await desk.connect(
        "eitaa", credentials={"bot_token": "EITAA-GOOD"}, config={"chat_id": "diginow_jobs"}
    )
    assert eitaa["webhook_url"] is None
    posted = await desk.act(
        eitaa["id"],
        "send_message",
        {
            "text": "فرصت شغلی تازه",
            "buttons": [{"text": "ارسال درخواست", "url": "https://jobs.diginow.example/j/1"}],
        },
    )
    assert posted.json()["result"] == {"message_id": "5", "chat_id": "diginow_jobs"}
    assert desk.fake.last("/eitaa/EITAA-GOOD/sendMessage").form == {
        "chat_id": "diginow_jobs",
        "text": "فرصت شغلی تازه\n\nارسال درخواست: https://jobs.diginow.example/j/1",
    }
