import zlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import text

from kadr_api.db import system_session

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
async def negar_settings(stack: Stack) -> AsyncIterator[Any]:
    owner = await stack.as_user("negar")
    yield owner
    res = await owner.patch("/v1/settings", json={"candidate_silent_days": 5})
    assert res.status_code == 200, res.text


async def ready(stack: Stack, factory: Factory, email: str) -> tuple[str, str]:
    job = await factory.open_job(title=f"Clerk {email.split('@')[0]}")
    applied = await factory.apply(
        job["id"],
        name="Omid Sharifi",
        phone=f"0935{zlib.crc32(email.encode()) % 10_000_000:07}",
        email=email,
    )
    await stack.settle()
    return job["id"], str(applied["application_id"])


def about(stack: Stack, topic: str, kind: str, app_id: str) -> list[dict[str, Any]]:
    return [
        e.data
        for e in stack.events(topic)
        if e.type == kind and e.data.get("application_id") == app_id
    ]


async def test_silence_is_told_once_and_a_reply_ends_it(
    stack: Stack, factory: Factory, negar_settings: Any
) -> None:
    _, app_id = await ready(stack, factory, "quiet@example.test")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/applications/{app_id}/messages",
        json={
            "kind": "custom",
            "channels": ["email"],
            "subject": "One question",
            "body": "Hi {{candidate.first_name}}, which day can you start?",
        },
    )
    assert res.status_code in (200, 201, 202), res.text
    await factory.flush_messages()
    kind = "kadr.application.silent"
    now = datetime.now(UTC)

    await stack.run_job("silent_candidates", now + timedelta(days=2))
    await stack.settle()
    assert about(stack, "kadr.application", kind, app_id) == []

    assert (
        await negar_settings.patch("/v1/settings", json={"candidate_silent_days": 0})
    ).status_code == 200
    assert await stack.run_job("silent_candidates", now + timedelta(days=30)) == 0
    assert (
        await negar_settings.patch("/v1/settings", json={"candidate_silent_days": 90})
    ).status_code == 422
    assert (
        await negar_settings.patch("/v1/settings", json={"candidate_silent_days": 7})
    ).status_code == 200

    await stack.run_job("silent_candidates", now + timedelta(days=11))
    await stack.run_job("silent_candidates", now + timedelta(days=12))
    await stack.settle()
    [event] = about(stack, "kadr.application", kind, app_id)
    assert event["days"] >= 7
    assert set(event) == {"application_id", "job_id", "waiting_since", "days"}
    seen = (await sara.get(f"/v1/applications/{app_id}/activity")).json()["items"]
    assert [a["kind"] for a in seen].count("application.silent") == 1


async def test_a_reply_after_the_question_is_not_silence(stack: Stack, factory: Factory) -> None:
    _, app_id = await ready(stack, factory, "answers@example.test")
    sara = await stack.as_user("sara")
    await sara.post(
        f"/v1/applications/{app_id}/messages",
        json={"kind": "custom", "channels": ["email"], "subject": "Q", "body": "When?"},
    )
    await factory.flush_messages()
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            text(
                "INSERT INTO kadr_api.candidate_messages (id, tenant_id, application_id, direction,"
                " kind, channel, body, status, send_at, created_by, created_at, updated_at)"
                " SELECT 'msg_answer_1', tenant_id, id, 'in', 'custom', 'email', 'Monday',"
                " 'received', now(), 'candidate', now() + interval '4 days', now()"
                " FROM kadr_api.applications WHERE id = :id"
            ),
            {"id": app_id},
        )
        await session.commit()
    await stack.run_job("silent_candidates", datetime.now(UTC) + timedelta(days=20))
    await stack.settle()
    assert about(stack, "kadr.application", "kadr.application.silent", app_id) == []


async def test_offer_steps_are_published_without_amounts(stack: Stack, factory: Factory) -> None:
    job_id, app_id = await ready(stack, factory, "offer.events@example.test")
    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job_id}/pipeline")).json()["stages"]
    moved = await sara.post(
        f"/v1/applications/{app_id}/move",
        json={"to_stage_id": next(s["id"] for s in stages if s["category"] == "offer")},
    )
    assert moved.status_code == 200, moved.text
    offer = (
        await sara.post(
            f"/v1/applications/{app_id}/offers",
            json={
                "salary": {"amount": 312345678, "currency": "IRR"},
                "start_date": "2027-03-01",
            },
        )
    ).json()
    assert (await sara.post(f"/v1/offers/{offer['id']}/submit")).status_code == 200
    await stack.settle()
    [asked] = about(stack, "kadr.offer", "kadr.offer.approval_requested", app_id)
    assert asked["offer_id"] == offer["id"]
    assert asked["approver_ids"]

    approver = next(p.key for p in stack.people.values() if p.id == asked["approver_ids"][0])
    res = await (await stack.as_user(approver)).post(f"/v1/offers/{offer['id']}/approve", json={})
    assert res.status_code == 200, res.text
    res = await sara.post(f"/v1/offers/{offer['id']}/send", json={"channels": ["email"]})
    assert res.status_code == 200, res.text
    sent = datetime.fromisoformat(res.json()["expires_at"])
    await stack.run_job("offer_expiry", sent - timedelta(hours=10))
    await stack.run_job("offer_expiry", sent + timedelta(minutes=1))
    await stack.settle()
    states = [e["status"] for e in about(stack, "kadr.offer", "kadr.offer.expiring", app_id)]
    assert states == ["expiring", "expired"]
    everything = [e.data for e in stack.events("kadr.offer")]
    assert "312345678" not in repr(everything)
