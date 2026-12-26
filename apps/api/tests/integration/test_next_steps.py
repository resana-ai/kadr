import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack, User
from sqlalchemy import text

from kadr_api.db import system_session

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def change(stack: Stack, statement: str, **values: Any) -> None:
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(text(statement), values)


async def ready(stack: Stack, factory: Factory, email: str) -> tuple[str, str]:
    job = await factory.open_job(title=f"Planner {email.split('@')[0]}")
    applied = await factory.apply(
        job["id"],
        name="Roya Sadeghi",
        phone=f"0936{zlib.crc32(email.encode()) % 10_000_000:07}",
        email=email,
    )
    await stack.settle()
    return str(job["id"]), str(applied["application_id"])


async def steps(api: User, **query: str) -> dict[str, dict[str, Any]]:
    res = await api.get("/v1/me/next-steps", params=query)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) <= 4
    return {i["kind"]: i for i in items}


async def interview(stack: Stack, sara: User, app_id: str) -> str:
    start = datetime.now(UTC) + timedelta(days=2)
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "kind": "technical",
            "interviewer_ids": [stack.uid("maryam")],
            "duration_min": 45,
            "window_from": start.isoformat(),
            "window_to": (start + timedelta(days=10)).isoformat(),
            "slots_count": 3,
            "meeting_url": "https://meet.example.com/kadr-steps",
        },
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


async def test_an_unanswered_invitation_is_shown_and_reminded_once_a_day(
    stack: Stack, factory: Factory
) -> None:
    _, app_id = await ready(stack, factory, "steps.invite@example.com")
    sara = await stack.as_user("sara")
    interview_id = await interview(stack, sara, app_id)
    assert "invitation_unanswered" not in await steps(sara, application_id=app_id)

    await change(
        stack,
        "update kadr_api.interviews set updated_at = now() - interval '3 days' where id = :id",
        id=interview_id,
    )
    step = (await steps(sara, application_id=app_id))["invitation_unanswered"]
    assert step["interview_id"] == interview_id
    assert step["date"]
    assert step["href"] == f"/applications/{app_id}"

    maryam = await stack.as_user("maryam")
    refused = await maryam.post(f"/v1/interviews/{interview_id}/remind")
    assert refused.status_code == 403, refused.text

    before = len(await factory.inbox("steps.invite@example.com"))
    res = await sara.post(f"/v1/interviews/{interview_id}/remind")
    assert res.status_code == 200, res.text
    assert len(await factory.inbox("steps.invite@example.com")) == before + 1
    assert (await sara.post(f"/v1/interviews/{interview_id}/remind")).status_code == 409
    assert "invitation_unanswered" not in await steps(sara, application_id=app_id)

    await change(
        stack,
        "update kadr_api.interviews set updated_at = now() - interval '3 days' where id = :id",
        id=interview_id,
    )
    await change(
        stack,
        "update kadr_api.scheduling_links set expires_at = now() - interval '1 hour' "
        "where interview_id = :id",
        id=interview_id,
    )
    ended = (await steps(sara, application_id=app_id))["invitation_expired"]
    assert ended["interview_id"] is None
    assert (await sara.post(f"/v1/interviews/{interview_id}/remind")).status_code == 409


async def test_a_finished_interview_asks_first_for_the_scorecard_then_for_a_decision(
    stack: Stack, factory: Factory
) -> None:
    _, app_id = await ready(stack, factory, "steps.decide@example.com")
    sara, maryam = await stack.as_user("sara"), await stack.as_user("maryam")
    interview_id = await interview(stack, sara, app_id)
    await change(
        stack,
        "update kadr_api.interviews set status = 'completed', "
        "starts_at = now() - interval '3 days', ends_at = now() - interval '2 days' "
        "where id = :id",
        id=interview_id,
    )
    await change(
        stack,
        "update kadr_api.applications set stage_entered_at = now() - interval '5 days' "
        "where id = :id",
        id=app_id,
    )
    mine = await steps(maryam, application_id=app_id)
    assert mine["scorecard"]["href"] == f"/interviews/{interview_id}/scorecard"
    assert "decide" not in mine
    assert not {"scorecard", "decide"} & (await steps(sara, application_id=app_id)).keys()

    await change(
        stack,
        "insert into kadr_api.scorecards (id, tenant_id, interview_id, application_id, "
        "interviewer_id, attributes, recommendation, submitted_at, history) values "
        "(:id, :tenant, :interview, :app, :who, '[]', 'yes', now(), '[]')",
        id=f"sc_{interview_id[-20:]}",
        tenant=stack.org,
        interview=interview_id,
        app=app_id,
        who=stack.uid("maryam"),
    )
    assert "scorecard" not in await steps(maryam, application_id=app_id)
    decision = (await steps(sara, application_id=app_id))["decide"]
    assert decision["href"] == f"/applications/{app_id}/debrief"


async def test_job_steps_show_the_count_and_the_page_and_stay_hidden_when_not_useful(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    quiet = await factory.open_job(title="Quiet Ad Role")
    assert "no_applicants" not in await steps(sara, job_id=quiet["id"])
    await change(
        stack,
        "update kadr_api.jobs set published_at = now() - interval '9 days' where id = :id",
        id=quiet["id"],
    )
    step = (await steps(sara, job_id=quiet["id"]))["no_applicants"]
    assert step["href"] == f"/jobs/{quiet['id']}/publish"
    assert step["count"] >= 1

    res = await sara.post("/v1/me/next-steps/hide", json={"key": step["key"]})
    assert res.status_code == 204, res.text
    assert "no_applicants" not in await steps(sara, job_id=quiet["id"])
    negar = await stack.as_user("negar")
    assert "no_applicants" in await steps(negar, job_id=quiet["id"])
    assert (
        await sara.post("/v1/me/next-steps/hide", json={"key": "drop table"})
    ).status_code == 422


async def test_steps_follow_the_same_permissions_as_the_pages(
    stack: Stack, factory: Factory
) -> None:
    job_id, app_id = await ready(stack, factory, "steps.closed@example.com")
    outsider = await stack.as_user("maryam")
    assert (await outsider.get("/v1/me/next-steps", params={"job_id": job_id})).status_code == 403
    assert (
        await outsider.get("/v1/me/next-steps", params={"application_id": app_id})
    ).status_code == 403
    everywhere = (await outsider.get("/v1/me/next-steps")).json()["items"]
    assert all(app_id not in i["href"] and job_id not in i["href"] for i in everywhere)
