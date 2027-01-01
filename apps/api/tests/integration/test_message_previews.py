import re
import zlib
from typing import Any

import pytest
from api_harness import Factory, Stack, User
from sqlalchemy import text

from kadr_api.db import system_session

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

LIVE = re.compile(r"/p/[A-Za-z0-9_-]{20,}")
HIDDEN = "/p/••••••"
BODY = "Hi {{candidate.first_name}}, this is about {{job.title}}: {{portal.url}}"


async def tokens(stack: Stack, application_id: str) -> int:
    async with system_session(stack.app.state.sessionmaker) as session:
        return int(
            await session.scalar(
                text("select count(*) from kadr_api.portal_tokens where application_id = :id"),
                {"id": application_id},
            )
            or 0
        )


async def make(
    stack: Stack, factory: Factory, title: str, email: str
) -> tuple[User, dict[str, Any], str]:
    job = await factory.open_job(title=title)
    applied = await factory.apply(
        job["id"],
        name="Tara Kamali",
        phone=f"0935{zlib.crc32(email.encode()) % 10_000_000:07}",
        email=email,
    )
    await stack.settle()
    return await stack.as_user("sara"), job, str(applied["application_id"])


async def stage_ids(api: User, job_id: str) -> dict[str, str]:
    rows = (await api.get(f"/v1/jobs/{job_id}/pipeline")).json()["stages"]
    return {s["name_en"]: s["id"] for s in rows}


async def set_anonymous(stack: Stack, value: bool) -> None:
    res = await (await stack.as_user("negar")).patch(
        "/v1/settings", json={"anonymous_review": value}
    )
    assert res.status_code == 200, res.text


def rule(stage_id: str) -> dict[str, Any]:
    return {
        "name": "Preview only",
        "trigger": "stage_entered",
        "stage_id": stage_id,
        "actions": [{"type": "send_message", "body": BODY, "subject": "About {{job.title}}"}],
    }


async def test_previews_hold_no_working_link_and_store_no_token(
    stack: Stack, factory: Factory
) -> None:
    sara, job, app_id = await make(stack, factory, "Preview Role", "tara.preview@example.com")
    stages = await stage_ids(sara, job["id"])
    created = await sara.post("/v1/automation-rules", json=rule(stages["Phone screen"]))
    assert created.status_code == 201, created.text
    moved = await sara.post(
        f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["Phone screen"]}
    )
    assert moved.status_code == 200, moved.text
    before = await tokens(stack, app_id)
    assert before > 0
    tested = await sara.post(
        f"/v1/automation-rules/{created.json()['id']}/test", json={"application_id": app_id}
    )
    tried = await sara.post(
        "/v1/automation-rules/try", json={"rule": rule(stages["Phone screen"]), "days": 7}
    )
    shown = await sara.post(
        "/v1/messages/preview", json={"channel": "email", "body": BODY, "application_id": app_id}
    )
    for res in (tested, tried, shown):
        assert res.status_code == 200, res.text
        assert HIDDEN in res.text
        assert not LIVE.search(res.text)
    assert await tokens(stack, app_id) == before
    sent = await sara.get(f"/v1/applications/{app_id}/messages")
    assert HIDDEN in sent.text
    assert not LIVE.search(sent.text)
    assert await factory.portal_token("tara.preview@example.com")


async def test_previews_follow_anonymous_review(stack: Stack, factory: Factory) -> None:
    sara, job, app_id = await make(stack, factory, "Unnamed Role", "tara.unnamed@example.com")
    stages = await stage_ids(sara, job["id"])
    created = await sara.post("/v1/automation-rules", json=rule(stages["Phone screen"]))
    moved = await sara.post(
        f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["Screening"]}
    )
    assert moved.status_code == 200, moved.text
    opened = (await sara.get(f"/v1/applications/{app_id}")).json()["candidate"]
    previews = [
        await sara.post(
            f"/v1/automation-rules/{created.json()['id']}/test", json={"application_id": app_id}
        ),
        await sara.post(
            "/v1/messages/preview",
            json={"channel": "email", "body": BODY, "application_id": app_id},
        ),
    ]
    assert opened["display_name"] != "Tara Kamali"
    for res in previews:
        assert res.status_code == 200, res.text
        assert "Tara" not in res.text
        assert opened["display_name"] in res.text
    await set_anonymous(stack, False)
    try:
        res = await sara.post(
            "/v1/messages/preview",
            json={"channel": "email", "body": BODY, "application_id": app_id},
        )
        assert "Hi Tara" in res.json()["body"]
    finally:
        await set_anonymous(stack, True)


async def test_a_member_without_the_job_cannot_preview_its_people(
    stack: Stack, factory: Factory
) -> None:
    sara, _, app_id = await make(stack, factory, "Closed Door Role", "tara.closed@example.com")
    ali = await stack.as_user("ali")
    other = await ali.get(f"/v1/applications/{app_id}")
    assert other.status_code == 403
    res = await ali.post(
        "/v1/messages/preview", json={"channel": "email", "body": BODY, "application_id": app_id}
    )
    assert res.status_code == 403
    assert "Tara" not in res.text
    admin = await stack.as_user("leila")
    own = await factory.open_job(title="Another Role")
    stages = await stage_ids(sara, own["id"])
    created = await sara.post("/v1/automation-rules", json=rule(stages["Phone screen"]))
    path = f"/v1/automation-rules/{created.json()['id']}/test"
    assert (await ali.post(path, json={"application_id": app_id})).status_code == 403
    assert (await admin.post(path, json={"application_id": app_id})).status_code == 404
