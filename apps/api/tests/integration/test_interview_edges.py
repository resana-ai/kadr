from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack, User
from sqlalchemy import select, update

from kadr_api.db import system_session
from kadr_api.models import Interview, SchedulingLink, Scorecard

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def staffed_job(stack: Stack, factory: Factory, title: str) -> tuple[dict[str, Any], User]:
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
    return job, sara


async def interviewing(
    stack: Stack, factory: Factory, sara: User, job: dict[str, Any], name: str, phone: str
) -> tuple[str, str]:
    email = f"{name.split()[0].lower()}.{phone[-4:]}@example.com"
    applied = await factory.apply(job["id"], name=name, phone=phone, email=email)
    await stack.settle()
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/move",
        json={"to_stage_id": stages["interview"]},
    )
    assert res.status_code == 200, res.text
    return applied["application_id"], email


async def slots_ahead(sara: User, people: list[str], count: int) -> list[dict[str, str]]:
    earliest = datetime.now(UTC) + timedelta(hours=6)
    res = await sara.get(
        "/v1/availability",
        params={
            "interviewer_ids": ",".join(people),
            "duration_min": 45,
            "count": count,
            "from": earliest.isoformat(),
        },
    )
    assert res.status_code == 200, res.text
    return [{"start": s["start"], "end": s["end"]} for s in res.json()["items"]]


async def propose(sara: User, app_id: str, people: list[str], slots: list[dict[str, str]]) -> str:
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "kind": "technical",
            "interviewer_ids": people,
            "duration_min": 45,
            "manual_slots": slots,
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["meeting_url"]
    return str(res.json()["id"])


async def shift(stack: Stack, interview_id: str, start: datetime, minutes: int = 45) -> None:
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(Interview)
            .where(Interview.id == interview_id)
            .values(starts_at=start, ends_at=start + timedelta(minutes=minutes))
        )


async def test_interview_requests_are_validated(stack: Stack, factory: Factory) -> None:
    job, sara = await staffed_job(stack, factory, "Firmware Test Engineer")
    app_id, email = await interviewing(stack, factory, sara, job, "Kian Alavi", "09127773301")
    people = [stack.uid("maryam")]
    base = {"application_id": app_id, "interviewer_ids": people, "duration_min": 45}
    res = await sara.post("/v1/interviews", json={**base, "kind": "dinner"})
    assert res.status_code == 422
    assert "kind" in res.json()["detail"]
    res = await sara.post("/v1/interviews", json={**base, "interviewer_ids": ["usr_nobody"]})
    assert res.status_code == 422
    assert "not a member" in res.json()["detail"]

    soon = datetime.now(UTC) + timedelta(days=2)
    res = await sara.get(
        "/v1/availability",
        params={
            "interviewer_ids": people[0],
            "duration_min": 120,
            "from": soon.isoformat(),
            "to": (soon + timedelta(minutes=30)).isoformat(),
        },
    )
    assert res.status_code == 409
    assert res.json()["code"] == "KADR_NO_AVAILABLE_SLOTS"
    assert res.json()["suggestion"]["to"]

    assert (await sara.get("/v1/interviews/int_missing")).status_code == 404
    token = await factory.portal_token(email)
    visitor = factory.visitor()
    assert (await visitor.get(f"/v1/public/applications/{token}/slots")).json() == {
        "interview": None,
        "slots": [],
    }
    res = await visitor.post(f"/v1/public/applications/{token}/slots/slot_missing/book")
    assert res.status_code == 404
    res = await visitor.post(f"/v1/public/applications/{token}/interviews/int_missing/cancel")
    assert res.status_code == 404

    interview_id = await propose(sara, app_id, people, await slots_ahead(sara, people, 2))
    res = await visitor.get(f"/v1/public/applications/{token}/interviews/{interview_id}.ics")
    assert res.status_code == 409
    res = await visitor.post(f"/v1/public/applications/{token}/slots/slot_missing/book")
    assert res.status_code == 404
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(SchedulingLink)
            .where(SchedulingLink.interview_id == interview_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    offered = (await visitor.get(f"/v1/public/applications/{token}/slots")).json()
    assert offered["expired"] is True
    assert offered["slots"] == []
    res = await visitor.post(
        f"/v1/public/applications/{token}/slots/{offered['interview']['link_id']}/book"
    )
    assert res.status_code == 410

    res = await visitor.post(f"/v1/public/applications/{token}/withdraw", json={})
    assert res.status_code == 200, res.text
    res = await sara.post("/v1/interviews", json={**base, "kind": "technical"})
    assert res.status_code == 409
    assert res.json()["code"] == "KADR_INVALID_STAGE_TRANSITION"


async def test_candidates_reschedule_within_limits(stack: Stack, factory: Factory) -> None:
    job, sara = await staffed_job(stack, factory, "Robotics Engineer")
    people = [stack.uid("reza")]
    first_app, first_email = await interviewing(
        stack, factory, sara, job, "Arash Sohrabi", "09127773311"
    )
    second_app, second_email = await interviewing(
        stack, factory, sara, job, "Bahar Sadeghi", "09127773312"
    )
    slots = await slots_ahead(sara, people, 2)
    first = await propose(sara, first_app, people, slots)
    second = await propose(sara, second_app, people, slots)

    first_token = await factory.portal_token(first_email)
    second_token = await factory.portal_token(second_email)
    visitor = factory.visitor()
    offered = (await visitor.get(f"/v1/public/applications/{first_token}/slots")).json()
    taken = offered["slots"][0]
    res = await visitor.post(f"/v1/public/applications/{first_token}/slots/{taken['id']}/book")
    assert res.status_code == 200, res.text
    assert res.json()["ics_url"].endswith(".ics")
    ics = await visitor.get(f"/v1/public/applications/{first_token}/interviews/{first}.ics")
    assert ics.status_code == 200
    assert "BEGIN:VEVENT" in ics.text

    rival = (await visitor.get(f"/v1/public/applications/{second_token}/slots")).json()
    assert all(s["start"] != taken["start"] for s in rival["slots"])
    async with system_session(stack.app.state.sessionmaker) as session:
        link = await session.scalar(
            select(SchedulingLink).where(SchedulingLink.interview_id == second)
        )
    assert link is not None
    clash = next(s["id"] for s in link.slots if s["start"] == taken["start"])
    res = await visitor.post(f"/v1/public/applications/{second_token}/slots/{clash}/book")
    assert res.status_code == 409
    assert res.json()["code"] == "KADR_NO_AVAILABLE_SLOTS"

    await shift(stack, first, datetime.now(UTC) + timedelta(hours=2))
    res = await visitor.post(f"/v1/public/applications/{first_token}/interviews/{first}/reschedule")
    assert res.status_code == 409
    res = await visitor.post(f"/v1/public/applications/{first_token}/interviews/{first}/cancel")
    assert res.status_code == 409

    await shift(stack, first, datetime.fromisoformat(taken["start"]))
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(Interview).where(Interview.id == first).values(reschedule_count=2)
        )
    res = await visitor.post(f"/v1/public/applications/{first_token}/interviews/{first}/reschedule")
    assert res.status_code == 409
    assert "twice" in res.json()["detail"]

    assert (await sara.post(f"/v1/interviews/{second}/cancel")).status_code == 200
    res = await visitor.post(
        f"/v1/public/applications/{second_token}/interviews/{second}/reschedule"
    )
    assert res.status_code == 409

    upcoming = (
        await sara.get(
            "/v1/interviews",
            params={
                "status": "scheduled",
                "from": datetime.now(UTC).isoformat(),
                "to": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
            },
        )
    ).json()["items"]
    assert first in {i["id"] for i in upcoming}
    assert second not in {i["id"] for i in upcoming}
    cancelled = (await sara.get("/v1/interviews", params={"status": "cancelled"})).json()["items"]
    assert second in {i["id"] for i in cancelled}


async def test_scorecards_follow_the_rules(stack: Stack, factory: Factory) -> None:
    job, sara = await staffed_job(stack, factory, "Platform Reliability Engineer")
    people = [stack.uid("maryam")]
    app_id, email = await interviewing(stack, factory, sara, job, "Dara Kamali", "09127773321")
    slots = await slots_ahead(sara, people, 2)
    missed = await propose(sara, app_id, people, slots[:1])
    token = await factory.portal_token(email)
    visitor = factory.visitor()
    offered = (await visitor.get(f"/v1/public/applications/{token}/slots")).json()
    await visitor.post(f"/v1/public/applications/{token}/slots/{offered['slots'][0]['id']}/book")
    await shift(stack, missed, datetime.now(UTC) - timedelta(hours=2))
    res = await sara.post(f"/v1/interviews/{missed}/no-show")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "no_show"

    held = await propose(sara, app_id, people, slots[1:])
    token = await factory.portal_token(email)
    offered = (await visitor.get(f"/v1/public/applications/{token}/slots")).json()
    await visitor.post(f"/v1/public/applications/{token}/slots/{offered['slots'][0]['id']}/book")
    await shift(stack, held, datetime.now(UTC) - timedelta(hours=1))

    card = {
        "attributes": [{"name": "Incident response", "rating": 4, "evidence": "Calm triage"}],
        "recommendation": "yes",
    }
    reza = await stack.as_user("reza")
    res = await reza.post(f"/v1/interviews/{held}/scorecards", json=card)
    assert res.status_code == 403
    agent = await stack.as_user("maryam", actor="agent")
    res = await agent.post(f"/v1/interviews/{held}/scorecards", json=card)
    assert res.status_code == 403
    assert res.json()["code"] == "KADR_REQUIRES_HUMAN"
    maryam = await stack.as_user("maryam")
    res = await maryam.post(
        f"/v1/interviews/{held}/scorecards",
        json={**card, "attributes": [{"name": "Incident response", "rating": 9}]},
    )
    assert res.status_code == 422
    res = await maryam.post(f"/v1/interviews/{held}/scorecards", json=card)
    assert res.status_code == 201, res.text
    card_id = res.json()["id"]
    assert (await maryam.get(f"/v1/interviews/{held}")).json()["status"] == "completed"
    res = await maryam.post(f"/v1/interviews/{held}/scorecards", json=card)
    assert res.status_code == 409
    res = await maryam.patch(f"/v1/scorecards/{card_id}", json={**card, "recommendation": "maybe"})
    assert res.status_code == 422

    debrief = (await sara.get(f"/v1/applications/{app_id}/debrief")).json()
    assert debrief["matrix"][0]["attribute"] == "Incident response"
    assert debrief["scorecards"][0]["id"] == card_id
    assert {i["id"] for i in debrief["interviews"]} == {missed, held}
    assert "available" in debrief["summary"]

    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(Scorecard)
            .where(Scorecard.id == card_id)
            .values(submitted_at=datetime.now(UTC) - timedelta(days=2))
        )
    res = await maryam.patch(
        f"/v1/scorecards/{card_id}", json={**card, "recommendation": "strong_yes"}
    )
    assert res.status_code == 409
    completed = await maryam.get("/v1/interviews", params={"mine": True, "status": "completed"})
    assert held in {i["id"] for i in completed.json()["items"]}
