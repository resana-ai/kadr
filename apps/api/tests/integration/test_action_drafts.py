from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import update

from kadr_api.db import system_session
from kadr_api.models import ActionDraft

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_drafts_are_executed_once_expire_and_proposals_clear(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Drafted Messages Role")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("ali"), "role_in_job": "hiring_manager"},
            ]
        },
    )
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    rule = await sara.post(
        "/v1/automation-rules",
        json={
            "stage_id": stages["interview"],
            "actions": [{"type": "send_message", "template_kind": "invite", "channels": ["email"]}],
        },
    )
    assert rule.status_code == 201, rule.text
    people = [
        await factory.apply(job["id"], name=name, phone=phone, email=email)
        for name, phone, email in (
            ("Draft Sent", "09127773371", "draft.sent@example.com"),
            ("Draft Late", "09127773372", "draft.late@example.com"),
            ("Draft Proposal", "09127773373", "draft.proposal@example.com"),
        )
    ]
    await stack.settle()
    agent = await stack.as_user("sara", actor="agent")
    drafts = []
    for person in people[:2]:
        res = await agent.post(
            f"/v1/applications/{person['application_id']}/move",
            json={"to_stage_id": stages["interview"]},
        )
        assert res.status_code == 200, res.text
        drafts.append(next(h["draft_id"] for h in res.json()["held_actions"] if h.get("draft_id")))
    await sara.delete(f"/v1/automation-rules/{rule.json()['id']}")

    assert (await agent.post(f"/v1/action-drafts/{drafts[0]}/execute", json={})).status_code == 403
    res = await sara.post(f"/v1/action-drafts/{drafts[0]}/execute", json={})
    assert res.status_code == 200, res.text
    assert res.json()["result"]["messages"]
    assert (await sara.post(f"/v1/action-drafts/{drafts[0]}/execute", json={})).status_code == 409
    assert (await sara.post(f"/v1/action-drafts/{drafts[0]}/discard")).status_code == 409
    sent = (await sara.get(f"/v1/applications/{people[0]['application_id']}/messages")).json()
    assert any(m["kind"] == "invite" for m in sent["items"])

    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(ActionDraft)
            .where(ActionDraft.id == drafts[1])
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    res = await sara.post(f"/v1/action-drafts/{drafts[1]}/execute", json={})
    assert res.status_code == 409
    assert "expired" in res.json()["detail"]
    assert (await sara.get("/v1/action-drafts/drf_missing")).status_code == 404

    ali = await stack.as_user("ali")
    res = await ali.post(
        f"/v1/applications/{people[2]['application_id']}/reject",
        json={"reason_code": "skills_mismatch"},
    )
    assert res.status_code == 200, res.text
    proposal = res.json()
    assert proposal["proposed"] is True
    inbox = (await sara.get("/v1/approvals")).json()
    assert any(proposal["draft_id"] in str(item) for item in inbox.values())
    res = await sara.post(f"/v1/action-drafts/{proposal['draft_id']}/discard")
    assert res.json()["status"] == "discarded"
    app = (await sara.get(f"/v1/applications/{people[2]['application_id']}")).json()
    assert app["status"] == "active"
    assert app["needs_review"] is False
