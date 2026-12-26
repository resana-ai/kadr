from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import AI, Factory, Stack

from kadr_api.relay import record_hires_once, relay_once
from kadr_common.platform import PlatformError, PlatformUnavailableError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_interview_scorecards_offer_and_hire_close_the_job(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    grants: list[dict[str, Any]] = []
    hires: list[tuple[str, str, dict[str, Any]]] = []
    allowed = False

    async def create_grant(org_id: str, **grant: Any) -> str:
        if not allowed:
            raise PlatformError(403, "no scope", {"code": "CORE_INSUFFICIENT_SCOPE"})
        grants.append({"org_id": org_id, **grant})
        return "grt_1"

    async def put_hire(org_id: str, ref_id: str, record: dict[str, Any]) -> None:
        hires.append((org_id, ref_id, record))

    monkeypatch.setattr(stack.app.state.platform, "create_grant", create_grant)
    monkeypatch.setattr(stack.app.state.platform, "put_hire", put_hire)
    job = await factory.open_job(title="Infrastructure Engineer")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("ali"), "role_in_job": "hiring_manager"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
                {"user_id": stack.uid("reza"), "role_in_job": "interviewer"},
            ]
        },
    )
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "resana"}]}
    )
    assert res.status_code == 201, res.text
    await stack.settle()
    pubs = {
        p["channel"]: p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
    }
    marketplace = pubs["resana"]
    assert marketplace["status"] == "published"
    listed = await stack.platform_rows(
        "select status from platform.market_jobs where id = :id", id=marketplace["external_ref"]
    )
    assert listed == [{"status": "published"}]

    phone = "09124445566"
    applied = await factory.apply(
        job["id"], name="Bahar Soleimani", phone=phone, email="bahar@example.com"
    )
    app_id = applied["application_id"]
    await stack.settle()
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    await sara.post(f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["interview"]})

    start = datetime.now(UTC) + timedelta(days=2)
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "kind": "technical",
            "interviewer_ids": [stack.uid("maryam"), stack.uid("reza")],
            "duration_min": 60,
            "window_from": start.isoformat(),
            "window_to": (start + timedelta(days=10)).isoformat(),
            "slots_count": 3,
            "meeting_url": "https://meet.example.com/kadr",
        },
    )
    assert res.status_code == 201, res.text
    interview = res.json()
    assert len(interview["slots"]) == 3

    token = await factory.portal_token("bahar@example.com")
    offered = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()
    assert offered["slots"]
    slot = offered["slots"][0]
    res = await factory.visitor().post(f"/v1/public/applications/{token}/slots/{slot['id']}/book")
    assert res.status_code == 200, res.text
    booked = (await sara.get(f"/v1/interviews/{interview['id']}")).json()
    assert booked["status"] == "scheduled"
    calendar = await stack.platform_rows(
        "select attendee_user_ids from platform.calendar_events where org_id = :org", org=stack.org
    )
    assert any(stack.uid("maryam") in row["attendee_user_ids"] for row in calendar)
    invite = await stack.wait_mail(stack.email_of("maryam"), after=0, attachment="text/calendar")
    ics = invite.attachment("text/calendar") or ""
    assert "METHOD:REQUEST" in ics
    assert stack.email_of("maryam") in ics.replace("\r\n ", "")
    ics = await factory.visitor().get(
        f"/v1/public/applications/{token}/interviews/{interview['id']}.ics"
    )
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text

    maryam = await stack.as_user("maryam")
    reza = await stack.as_user("reza")
    card = {
        "attributes": [
            {
                "name": "System design",
                "rating": 4,
                "evidence": "Explained the message queue architecture with trade-offs in detail",
            },
            {"name": "Communication", "rating": 3, "evidence": ""},
        ],
        "recommendation": "strong_yes",
        "notes": "Ready for a senior role",
    }
    res = await maryam.post(f"/v1/interviews/{interview['id']}/scorecards", json=card)
    assert res.status_code == 201, res.text
    hidden = (await reza.get(f"/v1/interviews/{interview['id']}/scorecards")).json()
    assert hidden.get("hidden") is True or hidden.get("items") in ([], None)
    weak = {
        "attributes": [{"name": "System design", "rating": 1, "evidence": "Thin"}],
        "recommendation": "no",
    }
    res = await reza.post(f"/v1/interviews/{interview['id']}/scorecards", json=weak)
    assert res.status_code == 422
    res = await reza.post(
        f"/v1/interviews/{interview['id']}/scorecards",
        json={
            "attributes": [{"name": "System design", "rating": 3, "evidence": ""}],
            "recommendation": "yes",
        },
    )
    assert res.status_code == 201, res.text
    visible = (await reza.get(f"/v1/interviews/{interview['id']}/scorecards")).json()
    assert len(visible["items"]) == 2

    debrief = (await (await stack.as_user("ali")).get(f"/v1/applications/{app_id}/debrief")).json()
    assert debrief["summary"]["available"] is AI
    assert debrief["summary"]["sentences"] or not AI
    card_ids = {c["id"] for c in visible["items"]}
    for sentence in debrief["summary"]["sentences"]:
        assert set(sentence["refs"]) <= card_ids

    await sara.post(f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["offer"]})
    res = await sara.post(
        f"/v1/applications/{app_id}/offers",
        json={
            "salary": {"amount": 850_000_000, "currency": "IRR"},
            "start_date": "2026-11-01",
            "benefits": "Supplementary health insurance",
        },
    )
    assert res.status_code == 201, res.text
    offer = res.json()
    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(f"/v1/offers/{offer['id']}/send", json={})
    assert res.status_code == 403
    res = await sara.post(f"/v1/offers/{offer['id']}/send", json={})
    assert res.status_code == 409, res.text
    res = await sara.post(f"/v1/offers/{offer['id']}/submit")
    assert res.status_code == 200, res.text
    viewer = await stack.as_user("amir")
    res = await viewer.get(f"/v1/offers/{offer['id']}")
    assert res.status_code in (403, 404) or res.json().get("salary") is None
    admin = await stack.as_user("leila")
    res = await admin.post(f"/v1/offers/{offer['id']}/approve", json={"comment": "Approved"})
    assert res.status_code == 403
    owner = await stack.as_user("negar")
    approvals = (await owner.get("/v1/approvals")).json()
    assert any(a["subject_id"] == offer["id"] for a in approvals["approvals"])
    res = await owner.post(f"/v1/offers/{offer['id']}/approve", json={"comment": "Approved"})
    assert res.status_code == 200, res.text
    res = await sara.post(f"/v1/offers/{offer['id']}/send", json={"channels": ["email", "sms"]})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "sent"

    mails = await factory.inbox("bahar@example.com")
    offer_mails = [m for m in mails if "/offer" in m["body"] and "offer" in m["subject"].lower()]
    assert offer_mails
    assert all("850" not in m["body"] and "۸۵۰" not in m["body"] for m in offer_mails)

    portal_offer = (await factory.visitor().get(f"/v1/public/applications/{token}/offer")).json()
    assert portal_offer["status"] == "sent"
    assert portal_offer["otp_destination"].endswith("@example.com")
    first = len(stack.sink.to("bahar@example.com"))
    otp = (await factory.visitor().post(f"/v1/public/applications/{token}/offer/otp")).json()
    stale = (await stack.wait_mail("bahar@example.com", after=first)).code
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/offer/accept",
        json={"otp_id": otp["otp_id"], "code": "000000" if stale != "000000" else "111111"},
    )
    assert res.status_code == 400
    before = len(stack.sink.to("bahar@example.com"))
    otp = (await factory.visitor().post(f"/v1/public/applications/{token}/offer/otp")).json()
    code = (await stack.wait_mail("bahar@example.com", after=before)).code
    assert code
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/offer/accept",
        json={"otp_id": otp["otp_id"], "code": code, "onboarding_consent": True},
    )
    assert res.status_code == 200, res.text

    await stack.settle()
    assert hires == []
    allowed = True
    assert await record_hires_once(stack.app.state.sessionmaker, stack.app.state.platform)
    assert await record_hires_once(stack.app.state.sessionmaker, stack.app.state.platform)
    assert [g["subject"] for g in grants] == [f"hire:kadr:{app_id}"]
    assert grants[0]["purpose"] == "pazira.onboarding"
    assert [(org, ref) for org, ref, _ in hires] == [(stack.org, app_id)]
    record = hires[0][2]
    assert record["name"] == "Bahar Soleimani"
    assert record["mobile"] == "+989124445566"
    assert record["position_title"] == "Infrastructure Engineer"
    assert record["start_date"] == "2026-11-01"
    assert record["consent_grant_id"] == "grt_1"
    final = (await sara.get(f"/v1/applications/{app_id}")).json()
    assert final["status"] == "hired"
    job_after = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert job_after["status"] == "filled"
    hired = [
        e
        for e in stack.events("kadr.candidate")
        if e.type == "kadr.candidate.hired" and e.data["application_id"] == app_id
    ]
    assert len(hired) == 1
    pubs = {
        p["channel"]: p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
    }
    assert pubs["resana"]["status"] == "removed"
    closed = await stack.platform_rows(
        "select status from platform.market_jobs where id = :id", id=marketplace["external_ref"]
    )
    assert closed == [{"status": "closed"}]
    sent = [e for e in stack.events("kadr.offer") if e.type == "kadr.offer.sent"]
    assert sent
    assert all("amount" not in str(e.data) for e in sent)


async def test_a_hire_without_the_candidates_choice_is_not_shared(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared: list[str] = []

    async def create_grant(org_id: str, **grant: Any) -> str:
        shared.append(org_id)
        return "grt_1"

    monkeypatch.setattr(stack.app.state.platform, "create_grant", create_grant)
    job = await factory.open_job(title="Accountant Without Consent")
    applied = await factory.apply(
        job["id"], name="Nima Rahimi", phone="09125556677", email="nima.r@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/hire", json={"start_date": "2026-11-01"}
    )
    assert res.status_code == 200, res.text
    await stack.settle()
    assert shared == []


async def test_notifications_wait_for_core_and_other_events_go_on(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    await stack.settle()
    keys: list[str] = []
    down = True

    async def notify(org_id: str, *, idempotency_key: str, **_: Any) -> None:
        if down:
            raise PlatformUnavailableError(503, "core is down")
        keys.append(idempotency_key)

    monkeypatch.setattr(stack.app.state.platform, "notify", notify)
    job = await factory.open_job(title="Waiting Notification Role")
    sara = await stack.as_user("sara")
    form = await sara.get(f"/v1/jobs/{job['id']}/application-form")
    fields = [{"key": f["key"], "required": f["key"] == "phone"} for f in form.json()["fields"]]
    saved = await sara.put(
        f"/v1/jobs/{job['id']}/application-form",
        json={"fields": fields, "questions": form.json()["questions"]},
        headers={"If-Match": form.headers["etag"]},
    )
    assert saved.status_code == 200, saved.text
    applied = await factory.apply(
        job["id"],
        name="Laleh Karimi",
        phone="09126667788",
        email="laleh.k@example.com",
        with_resume=False,
    )
    sessions, publisher = stack.app.state.sessionmaker, stack.app.state.outbox_publisher
    while await relay_once(sessions, publisher):
        pass
    assert keys == []
    received = [
        e
        for e in stack.events("kadr.application")
        if e.data["application_id"] == applied["application_id"]
    ]
    assert received
    down = False
    while await relay_once(sessions, publisher):
        pass
    assert keys
    assert len(keys) == len(set(keys))
