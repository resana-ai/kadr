import json
from typing import Any

import httpx
import pytest
from api_harness import Factory, Stack
from sqlalchemy import text
from test_mcp import Mcp, _agent

from kadr_api.db import system_session
from kadr_api.security import AGENT_SCOPES, principal_from_claims

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def ready(stack: Stack, factory: Factory, title: str, number: int) -> tuple[str, str]:
    job = await factory.open_job(title=title)
    applied = await factory.apply(
        job["id"],
        name="Mina Sadeghi",
        phone=f"0935777{number:04}",
        email=f"mina.{number}@example.com",
    )
    await stack.settle()
    return job["id"], str(applied["application_id"])


async def test_a_write_acts_and_names_its_page_and_undo(stack: Stack, factory: Factory) -> None:
    _, app_id = await ready(stack, factory, "Tagged Role", 1)
    client = await _agent(stack)
    done = await client.call("update_application", application_id=app_id, tags=["python"])
    assert done["status"] == "done", done
    assert done["result"]["tags"] == ["python"]
    assert done["page"].endswith(f"/applications/{app_id}")
    assert done["undo"]
    sara = await stack.as_user("sara")
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["tags"] == ["python"]
    serialized = json.dumps(done, ensure_ascii=False)
    assert "mina.1@example.com" not in serialized
    assert "9357770001" not in serialized


async def test_every_reading_tool_answers(stack: Stack, factory: Factory) -> None:
    job_id, app_id = await ready(stack, factory, "Readable Role", 2)
    other = await factory.apply(
        job_id, name="Ali Moradi", phone="09357770012", email="ali.12@example.com"
    )
    await stack.settle()
    client = await _agent(stack)
    calls: list[tuple[str, dict[str, Any]]] = [
        *(
            ("get_job_part", {"job_id": job_id, "part": p})
            for p in ("ads", "application_form", "history", "team")
        ),
        *(
            ("get_application_part", {"application_id": app_id, "part": p})
            for p in ("messages", "notes", "votes", "history", "screening")
        ),
        *(
            ("list_company_records", {"kind": k})
            for k in (
                "channels",
                "tags",
                "message_templates",
                "offer_templates",
                "interview_kits",
                "custom_fields",
                "saved_reports",
                "saved_views",
                "pipelines",
                "referrals",
                "imports",
                "settings",
                "holidays",
            )
        ),
        ("list_approvals", {}),
        ("list_review_requests", {}),
        ("compare_candidates", {"job_id": job_id, "ids": f"{app_id},{other['application_id']}"}),
        ("search_applications", {"q": "Mina"}),
        ("search_candidates", {"q": "Mina"}),
        ("list_duplicate_candidates", {}),
        ("check_offer_pay", {"application_id": app_id, "amount_toman": 90_000_000}),
        ("get_careers_site", {"part": "draft"}),
        ("preview_message", {"body": "Hello", "application_id": app_id}),
    ]
    failed = {}
    for tool, arguments in calls:
        answer = await client.call(tool, **arguments)
        if "error" in answer:
            failed[f"{tool} {arguments}"] = answer["error"]
        assert "mina.2@example.com" not in json.dumps(answer, ensure_ascii=False)
    assert failed == {}


async def test_a_person_without_the_right_is_refused_with_a_reason(
    stack: Stack, factory: Factory
) -> None:
    job_id, app_id = await ready(stack, factory, "Refused Role", 3)
    client = await _agent(stack, user="amir")
    for tool, arguments in (
        ("update_application", {"application_id": app_id, "tags": ["x"]}),
        ("reopen_job", {"job_id": job_id}),
        ("record_hire", {"application_id": app_id, "start_date": "2027-02-01"}),
    ):
        answer = await client.call(tool, **arguments)
        assert answer["error"]["detail"], tool
        assert answer["error"]["status"] in (403, 404), answer
    wrong = await client.call("get_job_part", job_id=job_id, part="everything")
    assert "application_form" in wrong["error"]["detail"]


async def test_a_critical_action_waits_for_its_person(stack: Stack, factory: Factory) -> None:
    _, app_id = await ready(stack, factory, "Voted Role", 4)
    client = await _agent(stack)
    held = await client.call("cast_vote", application_id=app_id, vote="yes")
    assert held["status"] == "requires_human", held
    assert held["confirm_url"].endswith(f"/approvals?focus={held['draft_id']}")
    path = f"/v1/action-drafts/{held['draft_id']}"
    sara = await stack.as_user("sara")
    assert (await sara.get(f"/v1/applications/{app_id}/votes")).json()["mine"] is None
    [draft] = [
        d for d in (await sara.get("/v1/approvals")).json()["drafts"] if d["id"] == held["draft_id"]
    ]
    assert draft["payload"]["action"] == "cast_vote"
    assert draft["payload"]["values"]["vote"] == "yes"
    assert set(draft["payload"]) == {"action", "values", "page", "names"}
    assert "Voted Role" in draft["payload"]["names"][app_id]

    owner = await stack.as_user("negar")
    assert held["draft_id"] not in (await owner.get("/v1/approvals")).text
    assert (await owner.get(path)).status_code == 404
    assert (await owner.post(f"{path}/confirm")).status_code == 404
    assert (await owner.post(f"{path}/discard")).status_code == 404
    agent = await stack.as_user("sara", actor="agent")
    assert (await agent.post(f"{path}/confirm")).status_code == 403
    assert (await sara.post(f"{path}/execute", json={})).status_code == 409

    res = await sara.post(f"{path}/confirm")
    assert res.status_code == 200, res.text
    assert (await sara.get(f"/v1/applications/{app_id}/votes")).json()["mine"] == "yes"
    assert (await sara.post(f"{path}/confirm")).status_code == 409
    assert (await sara.get(path)).json()["payload"]["values"] == {}


async def test_a_refused_confirmation_can_be_tried_again(stack: Stack, factory: Factory) -> None:
    job_id, _ = await ready(stack, factory, "Open Role Stays", 5)
    client = await _agent(stack)
    held = await client.call("delete_item", kind="job", item_id=job_id)
    assert held["status"] == "requires_human", held
    sara = await stack.as_user("sara")
    path = f"/v1/action-drafts/{held['draft_id']}"
    res = await sara.post(f"{path}/confirm")
    assert res.status_code in (409, 422), res.text
    assert (await sara.get(path)).json()["status"] == "pending"
    assert (await sara.get(f"/v1/jobs/{job_id}")).status_code == 200


async def test_changing_a_template_keeps_what_was_not_named(stack: Stack) -> None:
    client = await _agent(stack)
    made = await client.call(
        "save_message_template",
        kind="custom",
        channel="email",
        name="Follow up",
        subject="A question",
        body="Hello {{candidate.first_name}}",
    )
    assert made["status"] == "done", made
    changed = await client.call(
        "save_message_template", template_id=made["result"]["id"], body="Hi again"
    )
    assert changed["status"] == "done", changed
    assert changed["result"]["subject"] == "A question"
    assert changed["result"]["body"] == "Hi again"


@pytest.fixture
def asked_core(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    send = httpx.AsyncClient.send

    async def watched(self: httpx.AsyncClient, request: httpx.Request, **kw: Any) -> httpx.Response:
        seen.append(request.url.path)
        return await send(self, request, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "send", watched)
    return seen


async def test_a_call_resana_let_through_acts_at_once_and_is_not_asked_again(
    stack: Stack, factory: Factory, asked_core: list[str]
) -> None:
    job_id, _ = await ready(stack, factory, "Approved Once Role", 6)
    sara = await stack.as_user("sara")
    assert (await sara.post(f"/v1/jobs/{job_id}/close", json={"reason": "filled"})).is_success
    client = await _agent(stack)
    asked_core.clear()
    done = await client.call("reopen_job", job_id=job_id)
    assert done["status"] == "done", done
    assert (await sara.get(f"/v1/jobs/{job_id}")).json()["status"] == "open"
    assert "/mcp" in "".join(asked_core)
    assert not [p for p in asked_core if p.endswith(("/policies/check", "/approvals"))]


async def confirm(stack: Stack, held: dict[str, Any], action: str) -> None:
    assert held.get("status") == "requires_human", held
    sara = await stack.as_user("sara")
    path = f"/v1/action-drafts/{held['draft_id']}"
    assert (await sara.get(path)).json()["payload"]["action"] == action
    res = await sara.post(f"{path}/confirm")
    assert res.status_code == 200, res.text


async def through_resana(stack: Stack, app_id: str) -> None:
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            text("update kadr_api.applications set resana_application_id = :r where id = :i"),
            {"r": f"mapp_{app_id}", "i": app_id},
        )


async def test_a_move_the_applicant_sees_waits_for_a_person(stack: Stack, factory: Factory) -> None:
    job_id, app_id = await ready(stack, factory, "Seen Move Role", 7)
    client = await _agent(stack)
    sara = await stack.as_user("sara")
    before = (await sara.get(f"/v1/applications/{app_id}")).json()["stage"]["id"]
    stages = {
        s["category"]: s["id"]
        for s in (await sara.get(f"/v1/jobs/{job_id}/pipeline")).json()["stages"]
    }

    async def now_in() -> str:
        return str((await sara.get(f"/v1/applications/{app_id}")).json()["stage"]["id"])

    quiet = await client.call("move_candidate", application_id=app_id, to_stage_id=stages["screen"])
    assert quiet["undo_until"], quiet
    await through_resana(stack, app_id)
    undo = await client.call("undo_candidate_change", application_id=app_id, what="move")
    assert undo["status"] == "requires_human", undo
    held = await client.call(
        "move_candidate", application_id=app_id, to_stage_id=stages["interview"]
    )
    assert held["status"] == "requires_human", held
    assert await now_in() == stages["screen"] != before
    removed = await sara.post(f"/v1/action-drafts/{held['draft_id']}/discard")
    assert removed.status_code == 200, removed.text
    assert (await sara.post(f"/v1/action-drafts/{held['draft_id']}/confirm")).status_code == 409
    assert await now_in() == stages["screen"]
    again = await client.call(
        "move_candidate", application_id=app_id, to_stage_id=stages["interview"]
    )
    await confirm(stack, again, "move_candidate")
    assert await now_in() == stages["interview"]


async def test_a_message_to_an_applicant_waits_when_nobody_asked_yet(
    stack: Stack, factory: Factory
) -> None:
    _, app_id = await ready(stack, factory, "Written Role", 8)
    client = await _agent(stack)
    sara = await stack.as_user("sara")
    words = {"kind": "custom", "channels": ["email"], "subject": "A question", "body": "Which day?"}

    async def written() -> str:
        return (await sara.get(f"/v1/applications/{app_id}/messages")).text

    held = await client.call("send_message", application_id=app_id, **words)
    assert held["status"] == "requires_human", held
    assert "Which day?" not in await written()
    await confirm(stack, held, "send_message")
    assert "Which day?" in await written()


def test_only_the_gateway_of_resana_can_say_that_a_person_was_asked() -> None:
    def seen(act: Any) -> bool:
        claims = {"sub": "usr_1", "resana_actor": "agent", "act": act}
        return principal_from_claims(claims, "token", None).via_core

    assert seen({"sub": "resana-core", "run": "run_1", "agent": "agt_resana"})
    assert not seen({"sub": "resana-core"})
    assert not seen({"sub": "agt_other", "agent": "agt_resana"})
    assert not seen({"sub": "agt_other"})
    assert not seen(None)


async def with_act(stack: Stack, act: dict[str, str] | None) -> Mcp:
    claims: dict[str, Any] = {
        "sub": stack.uid("sara"),
        "aud": ["kadr", "resana"],
        "client_id": "resana-core",
        "resana_actor": "agent",
        "org_id": stack.org,
        "scope": " ".join(AGENT_SCOPES),
    }
    if act is not None:
        claims["act"] = act
    return Mcp(stack, await stack.prt.keys.sign(claims, 300))


GATEWAY = {"sub": "resana-core", "run": "run_1", "agent": "agt_resana"}


@pytest.mark.parametrize(
    ("act", "asked"),
    [(GATEWAY, True), (None, False), ({"sub": "agt_other", "agent": "agt_resana"}, False)],
    ids=["gateway", "no-act", "another-client"],
)
async def test_an_outward_call_through_the_server_acts_only_after_the_gateway_asked(
    stack: Stack, factory: Factory, act: dict[str, str] | None, asked: bool
) -> None:
    number = 20 + 2 * asked + (act is None)
    job_id, app_id = await ready(stack, factory, f"Asked Role {number}", number)
    client = await with_act(stack, act)
    sara = await stack.as_user("sara")

    message = await client.call(
        "send_message",
        application_id=app_id,
        kind="custom",
        channels=["email"],
        subject="A question",
        body="Which day?",
    )
    written = (await sara.get(f"/v1/applications/{app_id}/messages")).text
    invitation = await client.call(
        "schedule_interview",
        application_id=app_id,
        kind="technical",
        interviewer_ids=[stack.uid("maryam")],
        duration_min=60,
    )
    listed = (await client.call("list_interviews", job_id=job_id))["items"]

    if asked:
        assert message["status"] == "done", message
        assert "Which day?" in written
        assert invitation.get("interview_id"), invitation
        assert [i["interview_id"] for i in listed] == [invitation["interview_id"]]
    else:
        assert message["status"] == "requires_human", message
        assert "Which day?" not in written
        assert invitation["status"] == "requires_human", invitation
        assert listed == []
