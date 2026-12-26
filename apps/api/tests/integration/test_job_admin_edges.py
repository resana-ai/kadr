from datetime import UTC, datetime, timedelta

import pytest
from api_harness import DESCRIPTION, Factory, Stack
from sqlalchemy import update

from kadr_api.db import system_session
from kadr_api.models import Job

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_departments_locations_and_archived_jobs(stack: Stack, factory: Factory) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    dep = await admin.post("/v1/departments", json={"name": f"Hardware {stack.run_id}"})
    assert dep.status_code == 201, dep.text
    loc = await admin.post(
        "/v1/locations",
        json={"name": "Isfahan studio", "city": "Isfahan", "address": "Chahar Bagh"},
    )
    assert loc.status_code == 201, loc.text
    for path, body in (
        ("/v1/departments/dep_missing", {"name": "Ghost"}),
        ("/v1/locations/loc_missing", {"name": "Ghost", "city": "Qom"}),
    ):
        assert (await admin.patch(path, json=body)).status_code == 404
        assert (await admin.delete(path)).status_code == 404
    template = {"name": "Ghost", "title": "Ghost role"}
    assert (await sara.patch("/v1/job-templates/jt_missing", json=template)).status_code == 404
    assert (await sara.delete("/v1/job-templates/jt_missing")).status_code == 404

    res = await sara.post(
        "/v1/jobs",
        json={
            "title": "PCB Designer",
            "description_en": DESCRIPTION,
            "department_id": dep.json()["id"],
            "location_id": loc.json()["id"],
            "remote_type": "onsite",
        },
    )
    assert res.status_code == 201, res.text
    job = res.json()
    assert job["city"] == "Isfahan"
    listed = (await sara.get("/v1/jobs", params={"department_id": dep.json()["id"]})).json()
    assert [j["id"] for j in listed["items"]] == [job["id"]]
    shown = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert shown["department_id"] == dep.json()["id"]

    team = [
        {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
        {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
    ]
    assert (await sara.put(f"/v1/jobs/{job['id']}/team", json={"members": team})).status_code == 200
    res = await sara.put(f"/v1/jobs/{job['id']}/team", json={"members": team[:1]})
    assert res.status_code == 200, res.text
    assert [m["user_id"] for m in res.json()["items"]] == [stack.uid("sara")]
    activity = (await sara.get(f"/v1/jobs/{job['id']}/activity")).json()["items"]
    assert any(a["kind"] == "job.team_changed" for a in activity)

    res = await sara.post(f"/v1/jobs/{job['id']}/archive")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "archived"
    res = await sara.patch(
        f"/v1/jobs/{job['id']}", json={"title": "PCB Lead"}, headers={"If-Match": '"1"'}
    )
    assert res.status_code == 409
    assert (await admin.delete(f"/v1/departments/{dep.json()['id']}")).status_code == 204
    assert (await admin.delete(f"/v1/locations/{loc.json()['id']}")).status_code == 204
    kept = (await admin.get("/v1/locations")).json()["items"]
    assert any(item["id"] == loc.json()["id"] and item["active"] is False for item in kept)

    closed = await factory.open_job(title="Antenna Engineer")
    res = await sara.post(f"/v1/jobs/{closed['id']}/close", json={"reason": "cancelled"})
    assert res.status_code == 200, res.text
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(
            update(Job)
            .where(Job.id == closed["id"])
            .values(closed_at=datetime.now(UTC) - timedelta(days=120))
        )
    res = await sara.post(f"/v1/jobs/{closed['id']}/reopen", json={})
    assert res.status_code == 409
    assert "90 days" in res.json()["detail"]


async def test_manual_applications_and_filters(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Field Service Technician")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    res = await sara.post(f"/v1/jobs/{job['id']}/applications", json={"name": "No Contact"})
    assert res.status_code == 422
    referred = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={
            "name": "Omid Rostami",
            "email": "omid.r@example.com",
            "phone": "09127773341",
            "source": "referral",
            "referrer_user_id": stack.uid("maryam"),
            "note": "Worked with Maryam on the Kish rollout",
        },
    )
    assert referred.status_code == 201, referred.text
    again = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Omid Rostami", "email": "omid.r@example.com"},
    )
    assert again.status_code == 409
    quick = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Parisa Zand", "email": "parisa.z@example.com", "source": "quick_add"},
    )
    assert quick.status_code == 201, quick.text
    await stack.settle()

    referred_id = referred.json()["application_id"]
    res = await sara.post(
        "/v1/interviews",
        json={
            "application_id": referred_id,
            "interviewer_ids": [stack.uid("maryam")],
            "duration_min": 45,
        },
    )
    assert res.status_code == 422
    assert "referrer" in res.json()["detail"]
    notes = (await sara.get(f"/v1/applications/{referred_id}/notes")).json()["items"]
    assert any("Kish rollout" in n["body"] for n in notes)
    mail = await factory.inbox("parisa.z@example.com")
    assert mail

    res = await sara.patch(
        f"/v1/applications/{referred_id}",
        json={"tags": ["field"], "owner_id": stack.uid("sara"), "source_type": "referral"},
        headers={"If-Match": (await sara.get(f"/v1/applications/{referred_id}")).headers["etag"]},
    )
    assert res.status_code == 200, res.text

    pipeline = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    first = pipeline[0]
    found = (
        await sara.get(
            f"/v1/jobs/{job['id']}/applications",
            params={"stage_category": first["category"], "status": "active", "q": "Omid"},
        )
    ).json()["items"]
    assert [a["id"] for a in found] == [referred_id]
    none = (await sara.get(f"/v1/jobs/{job['id']}/applications", params={"band": "strong"})).json()[
        "items"
    ]
    assert none == []
    now = datetime.now(UTC)
    flagged = {
        flag: {
            a["id"]
            for a in (await sara.get("/v1/applications", params={"needs_review": flag})).json()[
                "items"
            ]
        }
        for flag in (True, False)
    }
    assert (referred_id in flagged[True]) != (referred_id in flagged[False])
    everywhere = (
        await sara.get(
            "/v1/applications",
            params={
                "stage_category": first["category"],
                "owner_id": stack.uid("sara"),
                "applied_from": (now - timedelta(hours=1)).isoformat(),
                "applied_to": (now + timedelta(hours=1)).isoformat(),
                "tag": "field",
            },
        )
    ).json()["items"]
    assert [a["id"] for a in everywhere] == [referred_id]
    stale = (
        await sara.get("/v1/applications", params={"stale_days": 30, "band": "strong"})
    ).json()["items"]
    assert all(a["id"] != referred_id for a in stale)
    assert (await sara.get("/v1/applications/app_missing/resume")).status_code == 404
