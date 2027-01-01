from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack, User
from sqlalchemy import update

from kadr_api.db import system_session
from kadr_api.models import Interview

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def staffed_application(
    stack: Stack, factory: Factory, title: str, name: str, phone: str, email: str, stage: str
) -> tuple[dict[str, Any], str, dict[str, str], User]:
    job = await factory.open_job(title=title)
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
                {"user_id": stack.uid("reza"), "role_in_job": "interviewer"},
            ]
        },
    )
    applied = await factory.apply(job["id"], name=name, phone=phone, email=email)
    await stack.settle()
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/move", json={"to_stage_id": stages[stage]}
    )
    assert res.status_code == 200, res.text
    return job, applied["application_id"], stages, sara


async def interview_with(
    sara: User, app_id: str, interviewers: list[str], slots: list[dict[str, str]]
) -> dict[str, Any]:
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "kind": "technical",
            "interviewer_ids": interviewers,
            "duration_min": 45,
            "manual_slots": slots,
            "meeting_url": "https://meet.example.com/first",
        },
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def test_scheduling_reschedule_cancel_and_no_show(stack: Stack, factory: Factory) -> None:
    job, app_id, stages, sara = await staffed_application(
        stack,
        factory,
        "Embedded Software Engineer",
        "Babak Esfandiari",
        "09127772200",
        "babak.e@example.com",
        "interview",
    )
    people = [stack.uid("maryam"), stack.uid("reza")]
    viewer = await stack.as_user("amir")
    questions = ["Walk us through a firmware bug you chased down"]
    kit = {
        "stage_id": stages["interview"],
        "duration_min": 45,
        "questions": questions,
        "attributes": [{"name": "Debugging"}, {"name": "C and C++"}],
    }
    assert (await viewer.post("/v1/interview-kits", json=kit)).status_code == 403
    res = await sara.post("/v1/interview-kits", json=kit)
    assert res.status_code == 201, res.text
    assert res.json()["version"] == 1
    res = await sara.patch(
        f"/v1/interview-kits/{stages['interview']}",
        json={**kit, "questions": [*questions, "How do you test hardware?"]},
    )
    assert res.json()["version"] == 2
    kits = (await sara.get("/v1/interview-kits", params={"job_id": job["id"]})).json()["items"]
    mine = next(k for k in kits if k["stage_id"] == stages["interview"])
    assert len(mine["questions"]) == 2

    earliest = datetime.now(UTC) + timedelta(hours=6)
    free = (
        await sara.get(
            "/v1/availability",
            params={
                "interviewer_ids": ",".join(people),
                "duration_min": 45,
                "count": 5,
                "from": earliest.isoformat(),
            },
        )
    ).json()["items"]
    assert len(free) == 5
    assert all(datetime.fromisoformat(s["start"]) >= earliest for s in free)
    past = datetime.now(UTC) - timedelta(days=1)
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "interviewer_ids": people,
            "manual_slots": [
                {"start": past.isoformat(), "end": (past + timedelta(minutes=45)).isoformat()}
            ],
        },
    )
    assert res.status_code == 422
    slots = [{"start": s["start"], "end": s["end"]} for s in free[:2]]
    interview = await interview_with(sara, app_id, people, slots)
    assert len(interview["slots"]) == 2
    res = await sara.patch(
        f"/v1/interviews/{interview['id']}", json={"meeting_url": "https://meet.example.com/new"}
    )
    assert res.json()["meeting_url"] == "https://meet.example.com/new"
    maryam = await stack.as_user("maryam")
    mine = (await maryam.get("/v1/interviews", params={"mine": True})).json()["items"]
    assert any(i["id"] == interview["id"] for i in mine)
    for_job = (await sara.get("/v1/interviews", params={"job_id": job["id"]})).json()["items"]
    assert [i["id"] for i in for_job] == [interview["id"]]

    token = await factory.portal_token("babak.e@example.com")
    offered = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{offered['slots'][0]['id']}/book"
    )
    assert res.status_code == 200, res.text
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/interviews/{interview['id']}/reschedule"
    )
    assert res.status_code == 200, res.text
    moved = res.json()
    assert moved["status"] == "proposed"
    assert moved["slots"]
    offered = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()
    await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{offered['slots'][-1]['id']}/book"
    )
    booked = (await sara.get(f"/v1/interviews/{interview['id']}")).json()
    assert booked["status"] == "scheduled"
    assert booked["reschedule_count"] == 1

    res = await maryam.post(f"/v1/interviews/{interview['id']}/no-show")
    assert res.status_code == 409
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(Interview)
            .where(Interview.id == interview["id"])
            .values(
                starts_at=datetime.now(UTC) - timedelta(hours=1),
                ends_at=datetime.now(UTC) - timedelta(minutes=15),
            )
        )
    res = await maryam.post(f"/v1/interviews/{interview['id']}/no-show")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "no_show"

    second = await interview_with(sara, app_id, people[:1], slots)
    before = len(stack.sink.to("babak.e@example.com"))
    res = await sara.post(f"/v1/interviews/{second['id']}/cancel")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "cancelled"
    assert (await sara.post(f"/v1/interviews/{second['id']}/cancel")).status_code == 409
    await factory.flush_messages()
    assert any("was cancelled" in m.text for m in stack.sink.to("babak.e@example.com")[before:])

    later = (
        await sara.get(
            "/v1/availability",
            params={
                "interviewer_ids": people[1],
                "duration_min": 45,
                "count": 2,
                "from": earliest.isoformat(),
            },
        )
    ).json()["items"]
    third = await interview_with(
        sara, app_id, people[1:], [{"start": s["start"], "end": s["end"]} for s in later]
    )
    offered = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()
    await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{offered['slots'][0]['id']}/book"
    )
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/interviews/{third['id']}/cancel"
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "cancelled"
    activity = (await sara.get(f"/v1/applications/{app_id}/activity")).json()["items"]
    assert {"interview.no_show", "interview.cancelled"} <= {a["kind"] for a in activity}


async def test_scorecards_are_edited_only_by_their_author(stack: Stack, factory: Factory) -> None:
    _job, app_id, _stages, sara = await staffed_application(
        stack,
        factory,
        "Network Engineer",
        "Golnaz Rahbar",
        "09127772211",
        "golnaz.r@example.com",
        "interview",
    )
    free = (
        await sara.get(
            "/v1/availability", params={"interviewer_ids": stack.uid("maryam"), "count": 1}
        )
    ).json()["items"]
    interview = await interview_with(
        sara, app_id, [stack.uid("maryam")], [{"start": free[0]["start"], "end": free[0]["end"]}]
    )
    maryam = await stack.as_user("maryam")
    card = {
        "attributes": [
            {"name": "Routing", "rating": 4, "evidence": "Designed the BGP failover clearly"}
        ],
        "recommendation": "yes",
    }
    res = await maryam.post(f"/v1/interviews/{interview['id']}/scorecards", json=card)
    assert res.status_code == 201, res.text
    card_id = res.json()["id"]
    reza = await stack.as_user("reza")
    res = await reza.patch(f"/v1/scorecards/{card_id}", json=card)
    assert res.status_code in (403, 404)
    edited = {**card, "recommendation": "strong_yes", "notes": "Second look at the notes"}
    res = await maryam.patch(f"/v1/scorecards/{card_id}", json=edited)
    assert res.status_code == 200, res.text
    assert res.json()["edited"] is True
    cards = (await maryam.get(f"/v1/interviews/{interview['id']}/scorecards")).json()["items"]
    assert cards[0]["recommendation"] == "strong_yes"
    assert (await maryam.patch("/v1/scorecards/sc_missing", json=card)).status_code == 404


async def test_offer_changes_withdrawal_decline_and_recorded_acceptance(
    stack: Stack, factory: Factory
) -> None:
    admin = await stack.as_user("leila")
    owner = await stack.as_user("negar")
    template = {
        "name": "Engineering offer",
        "body_html": "<p>Dear {{ candidate.name }}, we are pleased to offer you the role.</p>",
    }
    sara = await stack.as_user("sara")
    assert (await sara.post("/v1/offer-templates", json=template)).status_code == 403
    res = await admin.post("/v1/offer-templates", json=template)
    assert res.status_code == 201, res.text
    tpl = res.json()
    res = await admin.patch(
        f"/v1/offer-templates/{tpl['id']}", json={**template, "name": "Engineering offer v2"}
    )
    assert res.json()["version"] == 2
    names = [t["name"] for t in (await sara.get("/v1/offer-templates")).json()["items"]]
    assert "Engineering offer v2" in names

    _job, app_id, _stages, sara = await staffed_application(
        stack,
        factory,
        "Security Engineer",
        "Farhad Kiani",
        "09127772222",
        "farhad.k@example.com",
        "offer",
    )
    res = await sara.post(
        f"/v1/applications/{app_id}/offers",
        json={
            "template_id": tpl["id"],
            "salary": {"amount": 1_100_000_000, "currency": "IRR"},
            "start_date": "2026-12-15",
            "benefits": "Health insurance",
        },
    )
    assert res.status_code == 201, res.text
    offer = res.json()
    res = await sara.patch(f"/v1/offers/{offer['id']}", json={"benefits": "Health and dental"})
    assert res.status_code == 428
    version = (await sara.get(f"/v1/offers/{offer['id']}")).headers["etag"]
    res = await sara.patch(
        f"/v1/offers/{offer['id']}",
        json={"benefits": "Health and dental", "probation_months": 2},
        headers={"If-Match": version},
    )
    assert res.status_code == 200, res.text
    assert res.json()["benefits"] == "Health and dental"
    preview = (await sara.get(f"/v1/offers/{offer['id']}/preview")).json()
    assert "Farhad Kiani" in preview["html"]
    assert preview["doc_hash"]

    await sara.post(f"/v1/offers/{offer['id']}/submit")
    res = await owner.post(
        f"/v1/offers/{offer['id']}/request-changes", json={"comment": "Probation of three months"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "draft"
    version = (await sara.get(f"/v1/offers/{offer['id']}")).headers["etag"]
    change = await sara.patch(
        f"/v1/offers/{offer['id']}", json={"probation_months": 3}, headers={"If-Match": version}
    )
    assert change.status_code == 200
    edited = change.json()
    assert edited["document_url"] is None
    assert edited["preview_html"] is None
    assert edited["doc_hash"] is None
    await sara.post(f"/v1/offers/{offer['id']}/submit")
    await owner.post(f"/v1/offers/{offer['id']}/approve", json={})
    res = await sara.post(f"/v1/offers/{offer['id']}/send", json={"channels": ["email"]})
    assert res.json()["status"] == "sent"
    approved_hash = res.json()["doc_hash"]
    assert approved_hash
    refreshed = await sara.get(f"/v1/offers/{offer['id']}/preview")
    assert refreshed.json()["doc_hash"] == approved_hash
    rows = (await sara.get("/v1/offers")).json()["items"]
    assert rows
    assert all(item["document_url"] is None for item in rows)
    res = await sara.post(
        f"/v1/offers/{offer['id']}/withdraw", json={"reason": "The role was re-scoped"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "withdrawn"
    assert (await sara.post(f"/v1/offers/{offer['id']}/withdraw", json={})).status_code == 409
    token = await factory.portal_token("farhad.k@example.com")
    assert (await factory.visitor().get(f"/v1/public/applications/{token}/offer")).json()[
        "status"
    ] == "withdrawn"

    async def sent_offer(amount: int) -> str:
        res = await sara.post(
            f"/v1/applications/{app_id}/offers",
            json={"salary": {"amount": amount, "currency": "IRR"}, "start_date": "2027-01-05"},
        )
        assert res.status_code == 201, res.text
        oid = str(res.json()["id"])
        await sara.post(f"/v1/offers/{oid}/submit")
        await owner.post(f"/v1/offers/{oid}/approve", json={})
        await sara.post(f"/v1/offers/{oid}/send", json={"channels": ["email"]})
        return oid

    declined = await sent_offer(1_000_000_000)
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/offer/decline", json={"reason_code": "compensation"}
    )
    assert res.status_code == 200, res.text
    assert (await sara.get(f"/v1/offers/{declined}")).json()["status"] == "declined"
    listed = (await sara.get("/v1/offers", params={"status": "declined,withdrawn"})).json()
    assert {declined, offer["id"]} <= {o["id"] for o in listed["items"]}

    accepted = await sent_offer(1_200_000_000)
    agent = await stack.as_user("sara", actor="agent")
    record = {"response": "accepted", "evidence": "Signed paper copy received on 2026-11-02"}
    res = await agent.post(f"/v1/offers/{accepted}/record-response", json=record)
    assert res.status_code == 403
    res = await sara.post(f"/v1/offers/{accepted}/record-response", json=record)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "accepted"
    await stack.settle()
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["status"] == "hired"


async def test_message_templates_preview_and_cancel(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Office Manager")
    applied = await factory.apply(
        job["id"], name="Roya Zamani", phone="09127772233", email="roya.z@example.com"
    )
    await stack.settle()
    app_id = applied["application_id"]
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    mine = {
        "kind": "custom",
        "channel": "email",
        "name": "Friendly nudge",
        "subject": "About {{job.title}}",
        "body": "Hi {{candidate.first_name}}, a quick update on {{job.title}}.",
    }
    res = await sara.post("/v1/message-templates", json=mine)
    assert res.status_code == 201, res.text
    personal = res.json()
    assert personal["scope"] == "personal"
    org = {**mine, "scope": "org", "name": "Team nudge"}
    assert (await sara.post("/v1/message-templates", json=org)).status_code == 403
    bad_sms = {**mine, "channel": "sms", "scope": "org", "body": "Your salary: {{offer.salary}}"}
    assert (await admin.post("/v1/message-templates", json=bad_sms)).status_code == 422
    org_tpl = (await admin.post("/v1/message-templates", json=org)).json()
    seen = {
        t["id"]
        for t in (await sara.get("/v1/message-templates", params={"kind": "custom"})).json()[
            "items"
        ]
    }
    assert {personal["id"], org_tpl["id"]} <= seen
    others = await stack.as_user("ali")
    theirs = {t["id"] for t in (await others.get("/v1/message-templates")).json()["items"]}
    assert personal["id"] not in theirs
    assert org_tpl["id"] in theirs
    res = await sara.patch(
        f"/v1/message-templates/{personal['id']}",
        json={**mine, "body": "Hello {{candidate.first_name}}, news about {{job.title}}."},
    )
    assert res.status_code == 200, res.text

    preview = (
        await sara.post(
            "/v1/messages/preview",
            json={"template_id": personal["id"], "application_id": app_id},
        )
    ).json()
    assert preview["body"].startswith("Hello Roya")
    assert preview["subject"] == "About Office Manager"
    assert (await sara.post("/v1/messages/preview", json={"channel": "email"})).status_code == 422

    res = await sara.post(
        f"/v1/applications/{app_id}/messages",
        json={"kind": "custom", "template_id": personal["id"], "channels": ["email"]},
    )
    assert res.status_code == 201, res.text
    queued = res.json()["items"][0]
    assert queued["status"] == "scheduled"
    res = await sara.delete(f"/v1/messages/{queued['id']}")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "cancelled"
    assert (await sara.delete(f"/v1/messages/{queued['id']}")).status_code == 409
    await factory.flush_messages()
    assert not any(
        "news about Office Manager" in m.text for m in stack.sink.to("roya.z@example.com")
    )
    history = (await sara.get(f"/v1/applications/{app_id}/messages")).json()["items"]
    assert any(m["id"] == queued["id"] and m["status"] == "cancelled" for m in history)

    assert (await sara.delete(f"/v1/message-templates/{personal['id']}")).status_code == 204
    assert (await admin.delete(f"/v1/message-templates/{org_tpl['id']}")).status_code == 204
