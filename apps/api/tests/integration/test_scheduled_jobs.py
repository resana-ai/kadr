from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import CRITERIA, DESCRIPTION, Factory, Stack, User
from sqlalchemy import select

from kadr_api.db import system_session
from kadr_api.models import Application

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def at(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


async def messages(api: User, app_id: str, kind: str) -> list[dict[str, Any]]:
    items = (await api.get(f"/v1/applications/{app_id}/messages")).json()["items"]
    return [m for m in items if m["kind"] == kind]


async def interview_ready(
    stack: Stack, factory: Factory, title: str, name: str, phone: str, email: str
) -> tuple[dict[str, Any], str, User]:
    job = await factory.open_job(title=title)
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("reza"), "role_in_job": "interviewer"},
            ]
        },
    )
    applied = await factory.apply(job["id"], name=name, phone=phone, email=email)
    await stack.settle()
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    interview = next(s for s in stages if s["category"] == "interview")
    await sara.post(
        f"/v1/applications/{applied['application_id']}/move",
        json={"to_stage_id": interview["id"]},
    )
    return job, applied["application_id"], sara


async def test_interview_reminders_followups_and_scorecards(stack: Stack, factory: Factory) -> None:
    _job, app_id, sara = await interview_ready(
        stack, factory, "Firmware Tester", "Saman Rad", "09127774400", "saman.rad@example.com"
    )
    free = (
        await sara.get(
            "/v1/availability", params={"interviewer_ids": stack.uid("reza"), "count": 2}
        )
    ).json()["items"]
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "interviewer_ids": [stack.uid("reza")],
            "duration_min": 60,
            "manual_slots": [{"start": s["start"], "end": s["end"]} for s in free],
        },
    )
    assert res.status_code == 201, res.text
    interview = res.json()
    token = await factory.portal_token("saman.rad@example.com")
    offered = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()
    await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{offered['slots'][0]['id']}/book"
    )
    start = at((await sara.get(f"/v1/interviews/{interview['id']}")).json()["starts_at"])

    assert await stack.run_job("interview_reminders", start - timedelta(hours=23)) >= 1
    assert len(await messages(sara, app_id, "reminder")) == 1
    await stack.run_job("interview_reminders", start - timedelta(hours=22))
    assert len(await messages(sara, app_id, "reminder")) == 1
    await stack.run_job("interview_reminders", start - timedelta(minutes=30))
    reminders = await messages(sara, app_id, "reminder")
    assert len(reminders) == 2
    assert {m["channel"] for m in reminders} <= {"sms", "email"}

    assert await stack.run_job("scorecard_reminders", start + timedelta(hours=4)) >= 1
    done = (await sara.get(f"/v1/interviews/{interview['id']}")).json()
    assert done["status"] == "completed"

    later = free[1]
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "interviewer_ids": [stack.uid("reza")],
            "manual_slots": [{"start": later["start"], "end": later["end"]}],
        },
    )
    proposed = res.json()
    invites = len(await messages(sara, app_id, "invite"))
    now = datetime.now(UTC)
    assert await stack.run_job("scheduling_link_followups", now + timedelta(hours=25)) >= 1
    assert len(await messages(sara, app_id, "invite")) == invites + 1
    expires = at(proposed["link_expires_at"])
    assert await stack.run_job("scheduling_link_followups", expires + timedelta(hours=1)) >= 1


async def test_offers_expire_and_candidates_hear_we_are_still_reviewing(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Customs Broker")
    sara = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    applied = await factory.apply(
        job["id"], name="Kamyar Tehrani", phone="09127774411", email="kamyar.t@example.com"
    )
    quiet = await factory.apply(
        job["id"], name="Leyla Navid", phone="09127774422", email="leyla.n@example.com"
    )
    await stack.settle()
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    offer_stage = next(s for s in stages if s["category"] == "offer")
    app_id = applied["application_id"]
    await sara.post(f"/v1/applications/{app_id}/move", json={"to_stage_id": offer_stage["id"]})
    res = await sara.post(
        f"/v1/applications/{app_id}/offers",
        json={"salary": {"amount": 700_000_000, "currency": "IRR"}, "start_date": "2027-02-01"},
    )
    offer_id = res.json()["id"]
    await sara.post(f"/v1/offers/{offer_id}/submit")
    await owner.post(f"/v1/offers/{offer_id}/approve", json={})
    expires = datetime.now(UTC) + timedelta(days=3)
    res = await sara.post(
        f"/v1/offers/{offer_id}/send",
        json={"channels": ["email"], "expires_at": expires.isoformat()},
    )
    assert res.json()["status"] == "sent"

    assert await stack.run_job("offer_expiry", expires - timedelta(hours=24)) >= 1
    nudges = [
        m
        for m in await messages(sara, app_id, "custom")
        if "about to expire" in (m["subject"] or "")
    ]
    assert len(nudges) == 1
    await stack.run_job("offer_expiry", expires - timedelta(hours=20))
    assert (await sara.get(f"/v1/offers/{offer_id}")).json()["status"] == "sent"
    assert await stack.run_job("offer_expiry", expires + timedelta(hours=1)) >= 1
    assert (await sara.get(f"/v1/offers/{offer_id}")).json()["status"] == "expired"
    activity = (await sara.get(f"/v1/applications/{app_id}/activity")).json()["items"]
    assert any(a["kind"] == "offer.expired" for a in activity)

    assert await stack.run_job("sla_marks", datetime.now(UTC) + timedelta(days=5)) >= 1
    async with system_session(stack.app.state.sessionmaker) as session:
        flagged = await session.scalar(
            select(Application.sla_breached).where(Application.id == quiet["application_id"])
        )
    assert flagged is True
    assert await stack.run_job("still_reviewing", datetime.now(UTC) + timedelta(days=15)) >= 1
    assert len(await messages(sara, quiet["application_id"], "still_reviewing")) == 1
    await stack.run_job("still_reviewing", datetime.now(UTC) + timedelta(days=16))
    assert len(await messages(sara, quiet["application_id"], "still_reviewing")) == 1


async def test_postings_drafts_reviews_and_exports_age_out(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    job = (
        await sara.post(
            "/v1/jobs",
            json={"title": "Store Manager", "description_en": DESCRIPTION, "city": "Mashhad"},
        )
    ).json()
    await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"criteria": CRITERIA},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    await sara.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    later = datetime.now(UTC) + timedelta(days=2)
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={
            "channels": [
                {"channel": "jobinja", "mode": "guided_manual"},
                {"channel": "careers", "scheduled_at": later.isoformat()},
            ]
        },
    )
    assert res.status_code == 201, res.text
    assert await stack.run_job("guided_reminders", datetime.now(UTC) + timedelta(hours=25)) >= 1
    assert await stack.run_job("scheduled_careers", later + timedelta(minutes=1)) >= 1
    pubs = {
        p["channel"]: p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
    }
    assert pubs["careers"]["status"] == "published"

    applied = await factory.apply(
        job["id"], name="Pouya Ansari", phone="09127774433", email="pouya.a@example.com"
    )
    await stack.settle()
    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(
        f"/v1/applications/{applied['application_id']}/reject",
        json={"reason_code": "skills_mismatch"},
    )
    assert res.status_code == 403
    draft = res.json()
    assert draft["code"] == "KADR_REQUIRES_HUMAN"
    assert await stack.run_job("expire_drafts", datetime.now(UTC) + timedelta(days=8)) >= 1
    expired = (await sara.get(f"/v1/action-drafts/{draft['draft_id']}")).json()
    assert expired["status"] == "expired"

    await sara.post(
        f"/v1/applications/{applied['application_id']}/reject",
        json={"reason_code": "skills_mismatch", "send": "now"},
    )
    await factory.flush_messages()
    token = await factory.portal_token("pouya.a@example.com")
    await factory.visitor().post(
        f"/v1/public/applications/{token}/human-review", json={"reason": "Please look again"}
    )
    assert (
        await stack.run_job("review_request_reminders", datetime.now(UTC) + timedelta(days=4)) >= 1
    )

    export = (
        await sara.post(
            "/v1/exports", json={"kind": "applications_csv", "filters": {"job_id": job["id"]}}
        )
    ).json()
    assert (await sara.get(f"/v1/exports/{export['id']}")).json()["row_count"] == 1
    assert await stack.run_job("purge", datetime.now(UTC) + timedelta(days=8)) >= 1
    assert (await sara.get(f"/v1/exports/{export['id']}")).status_code == 404


async def test_retention_deletes_closed_rejections(stack: Stack, factory: Factory) -> None:
    owner = await stack.as_user("negar")
    sara = await stack.as_user("sara")
    assert (
        await sara.put("/v1/privacy/retention-policy", json={"rejected_months": 6})
    ).status_code == 403
    res = await owner.put("/v1/privacy/retention-policy", json={"rejected_months": 3})
    assert res.status_code == 422
    res = await owner.put("/v1/privacy/retention-policy", json={"rejected_months": 6})
    assert res.status_code == 200, res.text
    assert (await owner.get("/v1/privacy/retention-policy")).json()["rejected_months"] == 6
    try:
        job = await factory.open_job(title="Seasonal Packer")
        applied = await factory.apply(
            job["id"], name="Arman Delavar", phone="09127774444", email="arman.d@example.com"
        )
        kept = await factory.apply(
            job["id"], name="Shadi Farr", phone="09127774455", email="shadi.f@example.com"
        )
        await stack.settle()
        await sara.post(
            f"/v1/applications/{applied['application_id']}/reject",
            json={"reason_code": "skills_mismatch", "send": "now"},
        )
        detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
        gone = detail["candidate"]["id"]
        await stack.run_job("retention", datetime.now(UTC) + timedelta(days=200))
        assert (await sara.get(f"/v1/candidates/{gone}")).status_code == 200
        await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "filled"})
        await sara.post(
            f"/v1/applications/{kept['application_id']}/reject",
            json={"reason_code": "skills_mismatch", "send": "now"},
        )
        assert await stack.run_job("retention", datetime.now(UTC) + timedelta(days=200)) >= 1
        assert (await sara.get(f"/v1/candidates/{gone}")).status_code == 404
        await stack.settle()
        assert any(
            e.type == "kadr.candidate.deleted" and e.data["candidate_id"] == gone
            for e in stack.events("kadr.candidate")
        )
    finally:
        await owner.put("/v1/privacy/retention-policy", json={"rejected_months": 12})
