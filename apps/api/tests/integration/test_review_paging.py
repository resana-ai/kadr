import json
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select
from test_mcp import _agent

from kadr_api.db import tenant_session
from kadr_api.models import (
    ActionDraft,
    Application,
    Candidate,
    Interview,
    Job,
    ReviewRequest,
    ScreeningResult,
    Stage,
)
from kadr_common.ids import new_id

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def prepare(stack: Stack, factory: Factory) -> tuple[str, list[str]]:
    opened = await factory.open_job("sara", title="Read the whole queue")
    job_id = opened["id"]
    stamp = datetime.now(UTC)
    ids = [new_id("app") for _ in range(106)]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        job = await db.get(Job, job_id)
        assert job
        stage = await db.scalar(
            select(Stage).where(Stage.pipeline_id == job.pipeline_id, Stage.category == "screen")
        )
        assert stage
        stage.anonymous = True
        for number, key in enumerate(ids, 1):
            visible = number == 104
            candidate_id = new_id("cand")
            db.add(
                Candidate(
                    id=candidate_id,
                    tenant_id=stack.org,
                    name="Almond Reviewer" if visible else "Juniper Person",
                )
            )
            db.add(
                Application(
                    id=key,
                    tenant_id=stack.org,
                    candidate_id=candidate_id,
                    job_id=job_id,
                    stage_id=stage.id,
                    applied_at=stamp,
                    stage_entered_at=stamp,
                    source_type="form",
                    last_activity_at=stamp,
                    needs_review=number != 106,
                    anon_number=number,
                    revealed_to=[stack.uid("sara")] if visible else [],
                    band="A",
                    screening_status="complete",
                )
            )
        db.add(
            ScreeningResult(
                id=new_id("scr"),
                tenant_id=stack.org,
                application_id=ids[0],
                criteria_version=1,
                band="A",
                model_version="test",
                prompt_version="test",
                criteria=[
                    {
                        "criterion_id": "crit_1",
                        "kind": "must",
                        "text": "Service operations",
                        "verdict": "met",
                        "evidence": [
                            {"quote": "JUNIPER PERSON managed a release. person@resana.test"}
                        ],
                    }
                ],
            )
        )
        db.add(
            Interview(
                id=new_id("int"),
                tenant_id=stack.org,
                application_id=ids[0],
                job_id=job_id,
                kind="technical",
                status="scheduled",
                interviewers=[stack.uid("maryam")],
                created_by=stack.uid("sara"),
            )
        )
    return job_id, ids[:-1]


async def test_review_query_and_agent_share_order_and_applied_permissions(
    stack: Stack, factory: Factory
) -> None:
    job_id, ids = await prepare(stack, factory)
    api = await stack.as_user("sara")
    agent = await _agent(stack)
    route = "/v1/review-queue"

    for sort in ("oldest", "newest", "band"):
        options = {"job_id": job_id, "sort": sort, "limit": 100}
        first = await api.get(route, params=options)
        assert first.status_code == 200, first.text[:160]
        page = first.json()
        assert page["total"] == 105
        assert page["next_rows_from"] == 101
        assert page["can_review"]
        second = (await api.get(route, params={**options, "rows_from": 101})).json()
        assert second["next_rows_from"] is None
        expected = sorted(ids, reverse=sort == "newest")
        assert [r["application_id"] for r in page["items"] + second["items"]] == expected
        mcp = await agent.call(
            "list_review_queue", job_id=job_id, sort=sort, limit=10, rows_from=101
        )
        assert [r["application_id"] for r in mcp["items"]] == expected[100:]
        assert mcp["rows_shown"]["items"] == "101 to 105 of 105"
        assert "more" not in mcp

    for search, expected in (
        ("Juniper", []),
        ("almond", [ids[103]]),
        ("کاندید ۱۰۵", [ids[104]]),
        ("Candidate 1", [ids[0]]),
        ("#۱۰۶", []),
        ("%", []),
        ("_", []),
    ):
        direct = (await api.get(route, params={"job_id": job_id, "q": search})).json()
        result = await agent.call("list_review_queue", job_id=job_id, q=search)
        assert direct["total"] == len(expected)
        assert [r["application_id"] for r in direct["items"]] == expected
        assert [r["application_id"] for r in result["items"]] == expected
        serialized = json.dumps([direct, result]).lower()
        assert "juniper" not in serialized
        assert "person@resana.test" not in serialized
    summary = (await api.get(f"/v1/applications/{ids[0]}/screening")).json()
    assert summary["anonymized"]
    quote = summary["criteria"][0]["evidence"][0]["quote"]
    assert "managed a release" in quote
    assert "juniper" not in quote.lower()
    assert "@" not in quote
    for invalid in ({"rows_from": 0}, {"limit": 0}, {"limit": 201}, {"q": "a" * 101}):
        assert (await api.get(route, params=invalid)).status_code == 422

    member = await stack.as_user("maryam")
    viewer = await member.get(route, params={"job_id": job_id})
    assert viewer.status_code == 200, viewer.text[:160]
    assert viewer.json()["total"] == 1
    assert not viewer.json()["can_review"]
    assert viewer.json()["items"][0]["application_id"] == ids[0]
    interviewer = await _agent(stack, "maryam")
    for tool in ("list_review_queue", "list_candidates"):
        response = await interviewer.call(tool, job_id=job_id)
        assert [r["application_id"] for r in response["items"]] == [ids[0]]
        assert "juniper" not in json.dumps(response).lower()


async def test_review_appeals_and_drafts_respect_the_assigned_application(
    stack: Stack, factory: Factory
) -> None:
    job_id, ids = await prepare(stack, factory)
    expiry = datetime.now(UTC) + timedelta(days=1)
    drafts = [new_id("drf"), new_id("drf")]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        for target, draft in zip(ids[:2], drafts, strict=True):
            db.add(
                ReviewRequest(
                    id=new_id("rr"),
                    tenant_id=stack.org,
                    application_id=target,
                    due_at=expiry,
                    reason="Juniper Person private details",
                )
            )
            db.add(
                ActionDraft(
                    id=draft,
                    tenant_id=stack.org,
                    kind="propose_reject",
                    subject_id=target,
                    job_id=job_id,
                    expires_at=expiry,
                    requested_by_type="user",
                    requested_by_id=stack.uid("sara"),
                    payload={
                        "reason_code": "skills_mismatch",
                        "rationale": "Juniper Person private details",
                    },
                )
            )
    member = await stack.as_user("maryam")
    first, other = [f"/v1/action-drafts/{draft}" for draft in drafts]
    for path, field, identity in (
        ("/v1/review-requests", "items", "application_id"),
        ("/v1/rejection-proposals", "items", "subject_id"),
        ("/v1/approvals", "drafts", "subject_id"),
    ):
        response = await member.get(path)
        assert response.status_code == 200, response.text[:160]
        relevant = [item for item in response.json()[field] if item[identity] in ids[:2]]
        assert [item[identity] for item in relevant] == ids[:1]
        assert "juniper" not in json.dumps(relevant).lower()
    visible = await member.get(first)
    assert visible.status_code == 200
    assert visible.json()["payload"] == {"reason_code": "skills_mismatch", "rationale": None}
    assert (await member.get(other)).status_code == 404
    assert (await member.post(other + "/discard")).status_code == 404
    assert (await member.post(first + "/discard")).status_code == 403
    owner = await stack.as_user("sara")
    assert (await owner.get(first)).json()["status"] == "pending"
    assert (await owner.post(other + "/discard")).status_code == 200
