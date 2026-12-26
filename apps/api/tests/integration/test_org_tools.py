import csv
import io
import json

import httpx
import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_careers_site_draft_publish_and_rollback(stack: Stack) -> None:
    sara = await stack.as_user("sara")
    res = await sara.get("/v1/careers-site")
    assert res.status_code == 200, res.text
    site = res.json()
    etag = res.headers["etag"]
    res = await sara.put(
        "/v1/careers-site",
        json={"headline": "Build with DigiNow", "benefits": ["Health insurance", "Flexible hours"]},
        headers={"If-Match": etag},
    )
    assert res.status_code == 200, res.text
    assert res.json()["draft"]["headline"] == "Build with DigiNow"
    res = await sara.post("/v1/careers-site/publish")
    assert res.status_code == 403
    admin = await stack.as_user("leila")
    res = await admin.post("/v1/careers-site/publish")
    assert res.status_code == 200, res.text
    published = res.json()
    public = (await stack.public().get(f"/v1/public/sites/{site['slug']}")).json()
    assert public["config"]["headline"] == "Build with DigiNow"
    assert public["org"]["verified"] is True
    preview = (await sara.post("/v1/careers-site/preview")).json()
    assert preview["url"].startswith("http")
    if published["published_version"] and published["published_version"] > 1:
        res = await admin.post(
            f"/v1/careers-site/versions/{published['published_version'] - 1}/rollback"
        )
        assert res.status_code == 200, res.text


async def test_anonymous_screen_hides_identity_until_revealed(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="QA Engineer")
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
    applied = await factory.apply(
        job["id"], name="Yasaman Maleki", phone="09126667788", email="yasaman@example.com"
    )
    await stack.settle()
    stages = {
        s["category"]: s
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    assert stages["screen"]["anonymous"] is True
    await sara.post(
        f"/v1/applications/{applied['application_id']}/move",
        json={"to_stage_id": stages["screen"]["id"]},
    )

    ali = await stack.as_user("ali")
    detail = (await ali.get(f"/v1/applications/{applied['application_id']}")).json()
    assert detail["candidate"]["display_name"].startswith("Candidate")
    serialized = str(detail)
    assert "Yasaman" not in serialized
    assert "yasaman@example.com" not in serialized
    res = await ali.get(f"/v1/applications/{applied['application_id']}/resume")
    assert res.status_code == 403
    assert res.json()["code"] == "KADR_IDENTITY_HIDDEN"

    res = await ali.post(
        f"/v1/applications/{applied['application_id']}/reveal-identity",
        json={"reason": "Needed to arrange the on-site interview"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["candidate"]["display_name"] == "Yasaman Maleki"
    again = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert again["candidate"]["display_name"].startswith("Candidate")
    await stack.settle()
    owner = await stack.as_platform_user("negar")
    audit = (await owner.get("/platform/v1/audit/events", params={"product": "kadr"})).json()
    revealed = [a for a in audit["items"] if a["action"] == "kadr.identity.revealed"]
    assert revealed
    assert revealed[0]["actor"]["id"] == stack.uid("ali")
    assert revealed[0]["subject"] == applied["application_id"]
    assert revealed[0]["meta"]["reason"] == "Needed to arrange the on-site interview"


async def test_reports_and_fairness_are_role_gated(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Enterprise Account Executive")
    for i in range(3):
        await factory.apply(
            job["id"], name=f"Applicant {i}", phone=f"0912800000{i}", email=f"lead{i}@example.com"
        )
    await stack.settle()
    sara = await stack.as_user("sara")
    funnel = (await sara.get("/v1/reports/funnel", params={"job_id": job["id"]})).json()
    assert funnel["funnel"][0]["count"] >= 3
    sources = (await sara.get("/v1/reports/sources", params={"job_id": job["id"]})).json()
    assert any(s["channel"] == "careers" for s in sources["sources"])
    tth = (await sara.get("/v1/reports/time-to-hire")).json()
    assert "time_to_hire_median_days" in tth
    by_job = (await sara.get("/v1/reports/jobs")).json()["items"]
    row = next(r for r in by_job if r["job_id"] == job["id"])
    assert row["applications"] == 3
    assert row["status"] == "open"
    assert row["days_open"] == 0
    assert row["hires"] == 0
    assert row["applications"] >= row["interviewing"] >= row["offers"] >= row["hires"]
    counts = [r["applications"] for r in by_job]
    assert counts == sorted(counts, reverse=True)
    res = await sara.get("/v1/reports/fairness")
    assert res.status_code == 403
    owner = await stack.as_user("negar")
    fairness = (await owner.get("/v1/reports/fairness")).json()
    for stage in fairness.get("stages", []):
        for group in stage["groups"]:
            if group["hidden"]:
                assert group["passed"] is None
    viewer = await stack.as_user("kian")
    assert (await viewer.get("/v1/reports/funnel")).status_code == 403
    assert (await viewer.get("/v1/reports/jobs")).status_code == 403


async def test_csv_export_and_dsr_from_resana_account(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Payments Specialist")
    applied = await factory.apply(
        job["id"], name="Sepideh Rahimi", phone="09121212121", email="sepideh@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    res = await sara.post(
        "/v1/exports", json={"kind": "applications_csv", "filters": {"job_id": job["id"]}}
    )
    assert res.status_code == 201, res.text
    export = res.json()
    res = await sara.get(f"/v1/exports/{export['id']}/download")
    assert res.status_code == 200
    rows = list(csv.DictReader(io.StringIO(res.content.decode("utf-8-sig"))))
    assert any(
        r.get("application_id") == applied["application_id"] or "Sepideh Rahimi" in r.values()
        for r in rows
    )

    await stack.signup("sepideh", "Sepideh Rahimi", email_address="sepideh@example.com")
    account = await stack.as_account("sepideh")
    res = await account.post(
        "/platform/v1/me/dsr",
        json={"kind": "access"},
        headers={"Idempotency-Key": f"dsr-{stack.run_id}"},
    )
    assert res.status_code == 202, res.text
    dsr_id = res.json()["dsr_id"]
    await stack.settle()
    owner = await stack.as_user("negar")
    tasks = (await owner.get("/v1/privacy/dsr")).json()["items"]
    assert any(t["kind"] == "export" and t["status"] == "open" for t in tasks), tasks
    before = len(stack.sink.to("sepideh@example.com"))
    assert await stack.run_job("process_dsr") >= 1
    await stack.settle()
    mine = (await account.get("/platform/v1/me/dsr")).json()["items"]
    done = next(r for r in mine if r["id"] == dsr_id)
    assert done["status"] == "completed"
    assert done["export_url"]
    async with httpx.AsyncClient(timeout=30) as http:
        export = (await http.get(done["export_url"])).json()
    kadr = export["products"]["kadr"]["summary"]
    assert kadr["kind"] == "export"
    assert kadr["candidates"] == 1
    assert "Sepideh Rahimi" in json.dumps(kadr["records"], ensure_ascii=False)
    notice = await stack.wait_mail("sepideh@example.com", after=before)
    assert "/account/privacy" in notice.text
    still = await sara.get(f"/v1/applications/{applied['application_id']}")
    assert still.status_code == 200
