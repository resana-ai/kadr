from typing import Any

import pytest
from api_harness import Factory, Stack

from kadr_api.metrics import refresh_backlog

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _setup(
    stack: Stack, factory: Factory, title: str, applicant: str, phone: str
) -> tuple[dict[str, Any], str, dict[str, str]]:
    job = await factory.open_job(title=title)
    api = await stack.as_user("sara")
    await api.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("ali"), "role_in_job": "hiring_manager"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    result = await factory.apply(
        job["id"], name=applicant, phone=phone, email=f"{phone[-4:]}@example.com"
    )
    await stack.settle()
    stages = {
        s["category"] + ":" + str(s["position"]): s["id"]
        for s in (await api.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    }
    by_cat: dict[str, str] = {}
    for key, sid in sorted(stages.items(), key=lambda kv: int(kv[0].split(":")[1])):
        by_cat.setdefault(key.split(":")[0], sid)
    return job, result["application_id"], by_cat


async def test_move_undo_and_terminal_guards(stack: Stack, factory: Factory) -> None:
    _job, app_id, stages = await _setup(
        stack, factory, "Data Analyst", "Nima Rostami", "09121110001"
    )
    api = await stack.as_user("sara")
    res = await api.post(
        f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["interview"]}
    )
    assert res.status_code == 200, res.text
    moved = res.json()
    assert moved["undo_until"]
    res = await api.post(f"/v1/applications/{app_id}/undo")
    assert res.status_code == 200, res.text
    detail = (await api.get(f"/v1/applications/{app_id}")).json()
    assert detail["stage"]["id"] == stages["applied"]

    res = await api.post(f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["hired"]})
    assert res.status_code in (409, 422)

    viewer = await stack.as_user("amir")
    res = await viewer.post(
        f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["screen"]}
    )
    assert res.status_code == 403

    res = await api.post(f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["screen"]})
    assert res.status_code == 200
    await stack.settle()
    changed = [
        e
        for e in stack.events("kadr.application")
        if e.type == "kadr.application.stage_changed" and e.subject == app_id
    ]
    assert changed
    assert changed[-1].data["stage_category"] == "screen"
    assert changed[-1].data["core_status"] == "reviewing"
    assert changed[-1].data["to_stage"] == stages["screen"]


async def test_agents_cannot_reject_but_humans_can_confirm_their_draft(
    stack: Stack, factory: Factory
) -> None:
    _job, app_id, _stages = await _setup(
        stack, factory, "Product Designer", "Sahar Yazdani", "09121110002"
    )
    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(
        f"/v1/applications/{app_id}/reject", json={"reason_code": "skills_mismatch"}
    )
    assert res.status_code == 403, res.text
    problem = res.json()
    assert problem["code"] == "KADR_REQUIRES_HUMAN"
    draft_id = problem["draft_id"]

    res = await agent.post(f"/v1/action-drafts/{draft_id}/execute", json={})
    assert res.status_code == 403

    human = await stack.as_user("sara")
    draft = (await human.get(f"/v1/action-drafts/{draft_id}")).json()
    assert draft["kind"] in ("reject", "propose_reject")
    assert draft["status"] == "pending"
    res = await human.post(f"/v1/action-drafts/{draft_id}/execute", json={})
    assert res.status_code == 200, res.text
    detail = (await human.get(f"/v1/applications/{app_id}")).json()
    assert detail["status"] == "rejection_scheduled"
    assert detail["rejection_send_at"]

    res = await human.post(f"/v1/applications/{app_id}/reject/cancel")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "active"

    res = await human.post(
        f"/v1/applications/{app_id}/reject", json={"reason_code": "skills_mismatch", "send": "now"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "rejected"
    res = await human.post(
        f"/v1/applications/{app_id}/reopen",
        json={"message_body": "Hi, we took another look and would like to keep talking."},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "active"


async def test_hiring_manager_proposes_instead_of_rejecting(stack: Stack, factory: Factory) -> None:
    _job, app_id, _stages = await _setup(
        stack, factory, "Marketing Specialist", "Pouya Kamrani", "09121110003"
    )
    hm = await stack.as_user("ali")
    res = await hm.post(
        f"/v1/applications/{app_id}/reject", json={"reason_code": "skills_mismatch"}
    )
    assert res.status_code in (200, 202, 403), res.text
    detail = (await (await stack.as_user("sara")).get(f"/v1/applications/{app_id}")).json()
    assert detail["status"] == "active"
    proposals = (await (await stack.as_user("sara")).get("/v1/rejection-proposals")).json()
    assert any(
        p["subject_id"] == app_id and p["kind"] == "propose_reject" for p in proposals["items"]
    )


async def test_notes_mentions_and_blind_votes(stack: Stack, factory: Factory) -> None:
    _job, app_id, _stages = await _setup(
        stack, factory, "Product Manager", "Arash Niknam", "09121110004"
    )
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/applications/{app_id}/notes",
        json={
            "body": "Strong payments background. @Ali what do you think?",
            "mentions": [stack.uid("ali"), stack.uid("reza")],
            "visibility": "team",
        },
        headers={"Idempotency-Key": f"note-{app_id}"},
    )
    assert res.status_code == 201, res.text
    note = res.json()
    assert note["mentioned_outside_team"] == [stack.uid("reza")]
    replay = await sara.post(
        f"/v1/applications/{app_id}/notes",
        json={
            "body": "Strong payments background. @Ali what do you think?",
            "mentions": [stack.uid("ali"), stack.uid("reza")],
            "visibility": "team",
        },
        headers={"Idempotency-Key": f"note-{app_id}"},
    )
    assert replay.status_code == 201
    assert replay.headers.get("idempotent-replayed") == "true"
    assert replay.json()["id"] == note["id"]
    notes = (await sara.get(f"/v1/applications/{app_id}/notes")).json()["items"]
    assert len(notes) == 1

    before_mail = len(stack.sink.to(stack.email_of("ali")))
    await stack.settle()
    ali_account = await stack.as_platform_user("ali")
    feed = (await ali_account.get("/platform/v1/notifications", params={"product": "kadr"})).json()
    mention = next(n for n in feed["items"] if n["kind"] == "mention")
    assert mention["read"] is False
    assert feed["unread"] >= 1
    await stack.wait_mail(stack.email_of("ali"), after=before_mail)

    ali = await stack.as_user("ali")
    before = (await ali.get(f"/v1/applications/{app_id}/votes")).json()
    assert before["hidden"] is True
    await sara.post(f"/v1/applications/{app_id}/votes", json={"vote": "yes"})
    after_other = (await ali.get(f"/v1/applications/{app_id}/votes")).json()
    assert after_other["hidden"] is True
    assert after_other["votes"] == []
    mine = (await ali.post(f"/v1/applications/{app_id}/votes", json={"vote": "strong_yes"})).json()
    assert mine["hidden"] is False
    assert mine["tally"]["yes"] == 1
    assert mine["tally"]["strong_yes"] == 1


async def test_tenants_are_isolated(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Security Engineer")
    outsider = await stack.as_user("parisa", org=stack.other_org)
    res = await outsider.get(f"/v1/jobs/{job['id']}")
    assert res.status_code == 404
    listing = (await outsider.get("/v1/jobs")).json()
    assert all(item["id"] != job["id"] for item in listing["items"])
    res = await outsider.get("/v1/candidates", params={"q": "Mahsa"})
    assert res.status_code == 200
    assert res.json()["items"] == []


@pytest.mark.ai
async def test_ai_drafts_messages_the_recruiter_then_sends(stack: Stack, factory: Factory) -> None:
    from kadr_platform.providers.llm import LlmRouter

    _job, app_id, _stages = await _setup(
        stack, factory, "Support Specialist", "Leila Karimi", "09121110077"
    )
    api = await stack.as_user("sara")
    res = await api.post(f"/v1/applications/{app_id}/messages/draft", json={"kind": "reject"})
    assert res.status_code == 200, res.text
    rejection = res.json()
    assert rejection["available"] is True
    assert rejection["prompt_version"].startswith("prompts/kadr/rejection_drafter@")
    assert "Leila" in rejection["body"]
    assert len(rejection["body"].split()) >= 30

    res = await api.post(
        f"/v1/applications/{app_id}/messages/draft",
        json={"kind": "invite", "notes": "Pick a time for a 30 minute video call", "locale": "fa"},
    )
    assert res.status_code == 200, res.text
    invite = res.json()
    assert invite["available"] is True
    assert invite["locale"] == "fa"
    assert any("؀" <= ch <= "ۿ" for ch in invite["body"])

    res = await api.post(
        f"/v1/applications/{app_id}/messages",
        json={
            "kind": "invite",
            "channels": ["email"],
            "subject": invite["subject"],
            "body": invite["body"],
        },
    )
    assert res.status_code == 201, res.text
    mail = await factory.inbox("0077@example.com")
    assert any(invite["body"][:40] in str(m["body"]) for m in mail)

    live = stack.platform_app.state.rt
    working = live.llm
    live.llm = LlmRouter(live.http, [])
    try:
        res = await api.post(
            f"/v1/applications/{app_id}/messages/draft", json={"kind": "reviewing"}
        )
    finally:
        live.llm = working
    assert res.status_code == 200, res.text
    fallback = res.json()
    assert fallback["available"] is False
    assert fallback["body"]

    viewer = await stack.as_user("amir")
    res = await viewer.post(f"/v1/applications/{app_id}/messages/draft", json={"kind": "ack"})
    assert res.status_code in (403, 404)


async def test_metrics_expose_requests_and_backlogs(stack: Stack, factory: Factory) -> None:
    api = await stack.as_user("sara")
    assert (await api.get("/v1/jobs")).status_code == 200
    await refresh_backlog(stack.app.state.sessionmaker)
    body = (await stack.client.get("/metrics")).text
    assert 'kadr_http_requests_total{method="GET",route="/v1/jobs",status="200"}' in body
    assert (
        'kadr_http_request_duration_seconds_bucket{le="0.3",method="GET",route="/v1/jobs"}' in body
    )
    assert "kadr_outbox_pending " in body
    assert "kadr_outbox_oldest_age_seconds " in body
    assert 'kadr_applications_screening{status="pending_ai"}' in body
