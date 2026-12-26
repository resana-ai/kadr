import asyncio
from typing import Any

import pytest
from api_harness import CRITERIA, DESCRIPTION, KNOCKOUT, Factory, Stack, User
from sqlalchemy import func, select

from kadr_api.db import system_session
from kadr_api.models import Outbox

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def careers_refreshes(stack: Stack) -> int:
    async with system_session(stack.app.state.sessionmaker) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(Outbox)
            .where(Outbox.tenant_id == stack.org, Outbox.topic.contains("careers"))
        )
    return int(count or 0)


async def draft_job(api: User, title: str, **extra: Any) -> dict[str, Any]:
    res = await api.post(
        "/v1/jobs",
        json={"title": title, "description_en": DESCRIPTION, "city": "Shiraz", **extra},
    )
    assert res.status_code == 201, res.text
    job = res.json()
    res = await api.patch(
        f"/v1/jobs/{job['id']}",
        json={"criteria": CRITERIA, "knockouts": [KNOCKOUT]},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    res = await api.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    assert res.status_code == 200, res.text
    return dict(res.json())


async def test_job_approval_requests_changes_then_publishes(stack: Stack) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    await admin.patch(
        "/v1/settings", json={"job_approval": True, "job_approver_ids": [stack.uid("negar")]}
    )
    try:
        job = await draft_job(sara, "Treasury Analyst")
        res = await sara.post(
            f"/v1/jobs/{job['id']}/submit", json={"channels": [{"channel": "careers"}]}
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "pending_approval"
        res = await sara.post(f"/v1/jobs/{job['id']}/submit", json={"channels": []})
        assert res.status_code == 409

        inbox = (await owner.get("/v1/approvals")).json()
        assert any(a["subject_id"] == job["id"] for a in inbox["approvals"])
        assert (await sara.post(f"/v1/jobs/{job['id']}/approve", json={})).status_code == 403
        agent = await stack.as_user("negar", actor="agent")
        res = await agent.post(f"/v1/jobs/{job['id']}/approve", json={})
        assert res.status_code == 403

        res = await owner.post(
            f"/v1/jobs/{job['id']}/request-changes",
            json={"comment": "Add the salary band before we post it"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "draft"
        res = await owner.post(f"/v1/jobs/{job['id']}/approve", json={})
        assert res.status_code == 409

        res = await sara.post(
            f"/v1/jobs/{job['id']}/submit", json={"channels": [{"channel": "careers"}]}
        )
        assert res.json()["status"] == "pending_approval"
        res = await owner.post(f"/v1/jobs/{job['id']}/approve", json={"comment": "Looks good"})
        assert res.status_code == 200, res.text
        await stack.settle()
        approved = (await sara.get(f"/v1/jobs/{job['id']}")).json()
        assert approved["status"] == "open"
        pubs = (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
        assert [p["channel"] for p in pubs] == ["careers"]
        assert pubs[0]["status"] == "published"

        kinds = [
            a["kind"] for a in (await sara.get(f"/v1/jobs/{job['id']}/activity")).json()["items"]
        ]
        assert {"job.approval_requested", "job.changes_requested", "job.approved"} <= set(kinds)
        page = (await sara.get(f"/v1/jobs/{job['id']}/activity", params={"limit": 1})).json()
        assert len(page["items"]) == 1
        assert page["next_cursor"]
        more = await sara.get(
            f"/v1/jobs/{job['id']}/activity", params={"limit": 1, "cursor": page["next_cursor"]}
        )
        assert more.json()["items"][0]["id"] != page["items"][0]["id"]
    finally:
        await admin.patch("/v1/settings", json={"job_approval": False, "job_approver_ids": []})


async def test_pause_close_reopen_archive_and_duplicate(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Logistics Coordinator")
    applied = await factory.apply(
        job["id"], name="Omid Rostami", phone="09127770033", email="omid@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    viewer = await stack.as_user("amir")
    assert (await viewer.post(f"/v1/jobs/{job['id']}/pause")).status_code in (403, 404)

    res = await sara.post(f"/v1/jobs/{job['id']}/pause")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "paused"
    assert (await sara.post(f"/v1/jobs/{job['id']}/pause")).status_code == 409
    await stack.settle()
    res = await sara.post(f"/v1/jobs/{job['id']}/resume")
    assert res.json()["status"] == "open"
    await stack.settle()

    res = await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "cancelled"})
    assert res.status_code == 200, res.text
    closed = res.json()
    assert closed["job"]["status"] == "closed"
    assert closed["suggest_result_message"] is True
    assert closed["open_applications"] == [
        {"application_id": applied["application_id"], "status": "active"}
    ]
    await stack.settle()
    public = (await stack.public().get(f"/v1/public/jobs/{job['id']}")).json()
    assert public["status"] == "closed"
    assert public["json_ld"] is None
    closed_events = [
        e
        for e in stack.events("kadr.job")
        if e.type == "kadr.job.closed" and e.data["job_id"] == job["id"]
    ]
    assert closed_events[-1].data["reason"] == "cancelled"

    res = await sara.post(f"/v1/jobs/{job['id']}/reopen", json={})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "open"
    await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "expired"})
    res = await sara.post(f"/v1/jobs/{job['id']}/archive")
    assert res.json()["status"] == "archived"
    assert (await sara.post(f"/v1/jobs/{job['id']}/reopen", json={})).status_code == 409
    assert (await sara.delete(f"/v1/jobs/{job['id']}")).status_code == 409

    res = await sara.post(f"/v1/jobs/{job['id']}/duplicate")
    assert res.status_code == 201, res.text
    copy = res.json()
    assert copy["title"] == "Logistics Coordinator (copy)"
    assert copy["status"] == "draft"
    assert [c["text"] for c in copy["criteria"]] == [c["text"] for c in job["criteria"]]
    assert (await sara.delete(f"/v1/jobs/{copy['id']}")).status_code == 204
    assert (await sara.get(f"/v1/jobs/{copy['id']}")).status_code == 404


async def test_application_form_team_and_rescreen(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Field Sales Representative")
    sara = await stack.as_user("sara")
    res = await sara.get(f"/v1/jobs/{job['id']}/application-form")
    assert res.status_code == 200, res.text
    form = res.json()
    version = res.headers["etag"]
    assert {f["key"] for f in form["fields"]} >= {"name", "phone"}
    assert any(q.get("knockout_ref") for q in form["questions"])

    no_phone = [f for f in form["fields"] if f["key"] != "phone"]
    res = await sara.put(f"/v1/jobs/{job['id']}/application-form", json={"fields": no_phone})
    assert res.status_code == 422
    question = {
        "type": "choice",
        "label_fa": "کدام منطقه را پوشش می‌دهید؟",
        "label_en": "Which area can you cover?",
        "options": ["North", "South"],
        "required": True,
    }
    refreshes = await careers_refreshes(stack)
    res = await sara.put(
        f"/v1/jobs/{job['id']}/application-form",
        json={
            "fields": [*form["fields"], {"key": "linkedin", "required": False}],
            "questions": [question],
            "self_id_enabled": False,
        },
        headers={"If-Match": version},
    )
    assert res.status_code == 200, res.text
    assert await careers_refreshes(stack) == refreshes + 1
    saved = res.json()
    assert saved["self_id_enabled"] is False
    custom = next(q for q in saved["questions"] if not q.get("knockout_ref"))
    assert custom["id"].startswith("q_")
    assert any(q.get("knockout_ref") for q in saved["questions"])
    stale = await sara.put(
        f"/v1/jobs/{job['id']}/application-form",
        json={"fields": form["fields"]},
        headers={"If-Match": version},
    )
    assert stale.status_code == 412
    public = (await stack.public().get(f"/v1/public/jobs/{job['id']}")).json()
    labels = [q["label_en"] for q in public["form"]["questions"]]
    assert "Which area can you cover?" in labels

    applied = await factory.apply(
        job["id"], name="Parsa Navabi", phone="09127770044", email="parsa@example.com"
    )
    await stack.settle()
    detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert any(a["question_id"] == custom["id"] for a in detail["answers"])

    team = (await sara.get(f"/v1/jobs/{job['id']}/team")).json()["items"]
    assert any(m["user_id"] == stack.uid("sara") for m in team)
    res = await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={"members": [{"user_id": "usr_nobody", "role_in_job": "interviewer"}]},
    )
    assert res.status_code == 422
    res = await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    assert res.status_code == 200, res.text
    assert {m["role_in_job"] for m in res.json()["items"]} == {"owner_recruiter", "interviewer"}

    res = await sara.post(f"/v1/jobs/{job['id']}/rescreen", json={"dry_run": True})
    assert res.status_code == 200, res.text
    plan = res.json()
    assert plan["applications"] >= 1
    assert plan["quota_needed"] == plan["applications"]
    assert plan["queued"] is False

    path = f"/v1/jobs/{job['id']}/rescreen"
    both = await asyncio.gather(
        sara.post(path, json={"dry_run": False}), sara.post(path, json={"dry_run": False})
    )
    assert sorted(r.status_code for r in both) == [200, 409], [r.text for r in both]
    refused = next(r for r in both if r.status_code == 409)
    assert refused.json()["type"].endswith("screening-running")
    assert refused.json()["waiting"] == plan["applications"]


async def test_job_templates_departments_and_locations(stack: Stack) -> None:
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    res = await sara.post("/v1/departments", json={"name": "Platform engineering", "active": True})
    assert res.status_code == 403
    dep = (await admin.post("/v1/departments", json={"name": "Platform engineering"})).json()
    child = (
        await admin.post("/v1/departments", json={"name": "Data", "parent_id": dep["id"]})
    ).json()
    names = [d["name"] for d in (await sara.get("/v1/departments")).json()["items"]]
    assert {"Platform engineering", "Data"} <= set(names)
    res = await admin.patch(
        f"/v1/departments/{child['id']}", json={"name": "Data and analytics", "active": True}
    )
    assert res.json()["name"] == "Data and analytics"

    loc = (
        await admin.post("/v1/locations", json={"name": "Isfahan office", "city": "Isfahan"})
    ).json()
    res = await admin.patch(
        f"/v1/locations/{loc['id']}", json={"name": "Isfahan hub", "city": "Isfahan"}
    )
    assert res.json()["name"] == "Isfahan hub"

    job = await draft_job(
        sara, "Analytics Engineer", department_id=child["id"], location_id=loc["id"]
    )
    assert job["department"] == "Data and analytics"
    assert (await admin.delete(f"/v1/departments/{child['id']}")).status_code == 204
    kept = {d["id"]: d for d in (await sara.get("/v1/departments")).json()["items"]}
    assert kept[child["id"]]["active"] is False
    assert (await admin.delete(f"/v1/locations/{loc['id']}")).status_code == 204
    assert any(
        place["id"] == loc["id"] and place["active"] is False
        for place in (await sara.get("/v1/locations")).json()["items"]
    )
    assert (await sara.delete(f"/v1/jobs/{job['id']}")).status_code == 204
    assert (await admin.delete(f"/v1/locations/{loc['id']}")).status_code == 204
    assert all(
        place["id"] != loc["id"] for place in (await sara.get("/v1/locations")).json()["items"]
    )
    assert (await admin.delete(f"/v1/departments/{dep['id']}")).status_code == 204
    assert (await admin.delete(f"/v1/departments/{dep['id']}")).status_code == 404

    template = {
        "name": "Backend engineer",
        "title": "Backend Engineer",
        "description_en": DESCRIPTION,
        "criteria": CRITERIA[:2],
        "knockouts": [KNOCKOUT],
        "remote_type": "hybrid",
    }
    res = await sara.post("/v1/job-templates", json=template)
    assert res.status_code == 201, res.text
    saved = res.json()
    assert saved["remote_type"] == "hybrid"
    assert len(saved["criteria"]) == 2
    listed = (await sara.get("/v1/job-templates")).json()["items"]
    assert any(t["id"] == saved["id"] for t in listed)
    res = await sara.patch(
        f"/v1/job-templates/{saved['id']}",
        json={"name": "Senior backend engineer", "criteria": CRITERIA[:1]},
    )
    assert res.status_code == 200, res.text
    fetched = (await sara.get(f"/v1/job-templates/{saved['id']}")).json()
    assert fetched["name"] == "Senior backend engineer"
    assert len(fetched["criteria"]) == 1
    assert (await sara.delete(f"/v1/job-templates/{saved['id']}")).status_code == 204
    assert (await sara.get(f"/v1/job-templates/{saved['id']}")).status_code == 404
