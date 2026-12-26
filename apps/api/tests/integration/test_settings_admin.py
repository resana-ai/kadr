from datetime import date

import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

STAGES = [
    {"name": "Applied", "category": "applied"},
    {"name": "Phone screen", "category": "screen", "sla_hours": 48},
    {"name": "Panel", "category": "interview"},
    {"name": "Offer", "category": "offer"},
    {"name": "Hired", "category": "hired"},
    {"name": "Not a fit", "category": "rejected"},
]


async def test_org_settings_use_versions_and_reject_unknown_keys(stack: Stack) -> None:
    admin = await stack.as_user("leila")
    res = await admin.get("/v1/settings")
    assert res.status_code == 200, res.text
    before = res.json()
    version = res.headers["etag"]
    assert before["timezone"] == "Asia/Tehran"

    res = await admin.patch("/v1/settings", json={"colour": "blue"})
    assert res.status_code == 422
    res = await admin.patch(
        "/v1/settings", json={"still_reviewing_days": 10}, headers={"If-Match": '"999"'}
    )
    assert res.status_code == 412
    assert res.json()["current_version"] == int(version.strip('"'))

    try:
        res = await admin.patch(
            "/v1/settings",
            json={"still_reviewing_days": 10, "self_id_form": False},
            headers={"If-Match": version},
        )
        assert res.status_code == 200, res.text
        assert res.json()["still_reviewing_days"] == 10
        assert res.headers["etag"] != version
        me = (await (await stack.as_user("sara")).get("/v1/me")).json()
        assert me["org_settings"]["timezone"] == "Asia/Tehran"
        recruiter = await stack.as_user("sara")
        res = await recruiter.patch("/v1/settings", json={"still_reviewing_days": 3})
        assert res.status_code == 403
    finally:
        await admin.patch(
            "/v1/settings",
            json={
                "still_reviewing_days": before["still_reviewing_days"],
                "self_id_form": before["self_id_form"],
            },
        )


async def test_pipeline_templates_and_job_pipelines_keep_applications(
    stack: Stack, factory: Factory
) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    res = await admin.post("/v1/pipelines", json={"name": "Engineering", "stages": STAGES})
    assert res.status_code == 201, res.text
    template = res.json()
    assert [s["category"] for s in template["stages"]] == [s["category"] for s in STAGES]
    screen = template["stages"][1]
    assert screen["anonymous"] is True
    assert screen["sla_hours"] == 48

    res = await sara.post("/v1/pipelines", json={"name": "Mine", "stages": STAGES})
    assert res.status_code == 403
    res = await admin.post("/v1/pipelines", json={"stages": STAGES[:2] + STAGES[2:3]})
    assert res.status_code == 422

    listed = (await sara.get("/v1/pipelines")).json()["items"]
    assert any(p["id"] == template["id"] for p in listed)
    res = await admin.get(f"/v1/pipelines/{template['id']}")
    version = res.headers["etag"]
    renamed = [
        {"id": s["id"], "name": s["name"], "category": s["category"]} for s in template["stages"]
    ]
    renamed[2]["name"] = "Technical panel"
    res = await admin.put(
        f"/v1/pipelines/{template['id']}",
        json={"name": "Engineering v2", "stages": renamed},
        headers={"If-Match": version},
    )
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "Engineering v2"
    assert res.json()["stages"][2]["name"] == "Technical panel"
    res = await admin.put(
        f"/v1/pipelines/{template['id']}",
        json={"stages": renamed},
        headers={"If-Match": version},
    )
    assert res.status_code == 412
    assert (await admin.get("/v1/pipelines/pipe_missing")).status_code == 404

    job = await factory.open_job(title="Site Reliability Engineer")
    applied = await factory.apply(
        job["id"], name="Arash Mohebbi", phone="09127770011", email="arash@example.com"
    )
    await stack.settle()
    pipeline = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()
    first = pipeline["stages"][0]
    rest = [
        {"id": s["id"], "name": s["name"], "category": s["category"]}
        for s in pipeline["stages"][1:]
    ]
    fresh = {"name": "New applicants", "category": "applied"}
    res = await sara.put(f"/v1/pipelines/{pipeline['id']}", json={"stages": [fresh, *rest]})
    assert res.status_code == 428
    version = (await sara.get(f"/v1/pipelines/{pipeline['id']}")).headers["etag"]
    res = await sara.put(
        f"/v1/pipelines/{pipeline['id']}",
        json={"stages": [fresh, *rest]},
        headers={"If-Match": version},
    )
    assert res.status_code == 409
    assert "choose where to move them" in res.json()["detail"]
    target = rest[0]["id"]
    res = await sara.put(
        f"/v1/pipelines/{pipeline['id']}",
        json={"stages": [{**fresh, "move_applications_to": target}, *rest]},
        headers={"If-Match": version},
    )
    assert res.status_code == 200, res.text
    assert all(s["id"] != first["id"] for s in res.json()["stages"])
    card = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert card["stage"]["id"] == target


async def test_automation_rules_preview_without_sending(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Customer Success Lead")
    applied = await factory.apply(
        job["id"], name="Shirin Abbasi", phone="09127770022", email="shirin@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    interview = next(s for s in stages if s["category"] == "interview")

    res = await sara.post(
        "/v1/automation-rules",
        json={"stage_id": interview["id"], "actions": [{"type": "delete_everything"}]},
    )
    assert res.status_code == 422
    res = await sara.post(
        "/v1/automation-rules",
        json={
            "stage_id": interview["id"],
            "actions": [
                {"type": "send_message", "template_kind": "invite", "channels": ["email"]},
                {"type": "notify_team"},
            ],
        },
    )
    assert res.status_code == 201, res.text
    rule = res.json()
    listed = (await sara.get("/v1/automation-rules", params={"stage_id": interview["id"]})).json()
    assert [r["id"] for r in listed["items"]] == [rule["id"]]

    await factory.flush_messages()
    before = len(stack.sink.to("shirin@example.com"))
    res = await admin.post(
        f"/v1/automation-rules/{rule['id']}/test",
        json={"application_id": applied["application_id"]},
    )
    assert res.status_code == 200, res.text
    preview = res.json()
    assert preview["dry_run"] is True
    assert preview["sent"] is False
    assert preview["previews"][0]["channel"] == "email"
    assert "Shirin" in (preview["previews"][0]["body"] or "")
    assert preview["previews"][1]["recipients"] == [job["owner_id"]]
    await factory.flush_messages()
    assert len(stack.sink.to("shirin@example.com")) == before

    res = await admin.patch(
        f"/v1/automation-rules/{rule['id']}",
        json={"stage_id": interview["id"], "actions": [{"type": "notify_team"}], "enabled": False},
    )
    assert res.status_code == 200, res.text
    assert res.json()["enabled"] is False
    assert (await admin.delete(f"/v1/automation-rules/{rule['id']}")).status_code == 204
    assert (await admin.delete(f"/v1/automation-rules/{rule['id']}")).status_code == 404
    res = await admin.post(
        "/v1/automation-rules/run_missing/test", json={"application_id": "app_x"}
    )
    assert res.status_code == 404


async def test_rejection_reasons_are_versioned_by_code(stack: Stack) -> None:
    admin = await stack.as_user("leila")
    original = (await admin.get("/v1/rejection-reasons")).json()["items"]
    assert any(r["code"] == "skills_mismatch" for r in original)
    extra = {
        "code": "relocation",
        "label_fa": "امکان جابه‌جایی نیست",
        "label_en": "Cannot relocate",
        "candidate_facing": True,
    }
    try:
        res = await admin.put("/v1/rejection-reasons", json=[extra, *original[:2]])
        assert res.status_code == 200, res.text
        items = {r["code"]: r for r in res.json()["items"]}
        assert items["relocation"]["active"] is True
        assert items["relocation"]["label_en"] == "Cannot relocate"
        assert all(items[r["code"]]["active"] is False for r in original[2:])
        sara = await stack.as_user("sara")
        assert (await sara.put("/v1/rejection-reasons", json=original)).status_code == 403
    finally:
        await admin.put(
            "/v1/rejection-reasons",
            json=[*original, {**extra, "active": False}],
        )
    restored = {r["code"]: r for r in (await admin.get("/v1/rejection-reasons")).json()["items"]}
    assert all(restored[r["code"]]["active"] == r["active"] for r in original)


async def test_saved_views_are_private_unless_shared(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Growth Marketer")
    sara = await stack.as_user("sara")
    ali = await stack.as_user("ali")
    mine = (
        await sara.post(
            "/v1/saved-views",
            json={
                "name": "Band A only",
                "scope": "job_pipeline",
                "filters": {"bands": ["A"], "view": "list"},
                "job_id": job["id"],
            },
        )
    ).json()
    shared = (
        await sara.post(
            "/v1/saved-views",
            json={
                "name": "Needs review",
                "scope": "job_pipeline",
                "filters": {"review_only": True},
                "shared": True,
            },
        )
    ).json()
    res = await sara.post("/v1/saved-views", json={"name": "Bad", "scope": "everything"})
    assert res.status_code == 422

    seen = {v["id"] for v in (await ali.get("/v1/saved-views?scope=job_pipeline")).json()["items"]}
    assert shared["id"] in seen
    assert mine["id"] not in seen
    own = {v["id"] for v in (await sara.get("/v1/saved-views")).json()["items"]}
    assert {mine["id"], shared["id"]} <= own

    res = await ali.patch(
        f"/v1/saved-views/{shared['id']}", json={"name": "Hijacked", "scope": "job_pipeline"}
    )
    assert res.status_code == 404
    assert (await ali.delete(f"/v1/saved-views/{shared['id']}")).status_code == 404
    res = await sara.patch(
        f"/v1/saved-views/{mine['id']}",
        json={"name": "Band A and B", "scope": "job_pipeline", "filters": {"bands": ["A", "B"]}},
    )
    assert res.status_code == 200
    assert res.json()["filters"]["bands"] == ["A", "B"]
    for view in (mine, shared):
        assert (await sara.delete(f"/v1/saved-views/{view['id']}")).status_code == 204


async def test_holidays_and_mailbox_are_admin_settings(stack: Stack) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    official = (await sara.get("/v1/holidays", params={"year": 1405})).json()
    assert official["jalali_year"] == 1405
    national = {h["date"]: h for h in official["items"] if h["source"] == "official"}
    assert national["2026-03-21"]["title_en"] == "Nowruz"
    assert national["2026-03-21"]["jalali"] == "1405/01/01"
    assert national["2026-04-02"]["title_en"] == "Nature Day"
    assert all(h["jalali"].startswith("1405/") for h in national.values())
    assert len(national) >= 12
    next_year = (await sara.get("/v1/holidays", params={"year": 1406})).json()["items"]
    assert any(h["date"] == "2027-03-21" for h in next_year)
    res = await admin.put(
        "/v1/holidays",
        json=[
            {"date": "2026-11-05", "title": "Company retreat", "title_en": "Company retreat"},
            {"date": "2026-12-24", "title": "Year-end close"},
        ],
    )
    assert res.status_code == 200, res.text
    days = {h["title"]: h for h in res.json()["items"]}
    assert days["Company retreat"]["source"] == "org"
    assert days["Company retreat"]["jalali"] == "1405/08/14"
    assert (await sara.put("/v1/holidays", json=[])).status_code == 403
    after = (await sara.get("/v1/holidays", params={"year": 1405})).json()["items"]
    assert any(h["date"] == str(date(2026, 11, 5)) for h in after)
    assert (await admin.put("/v1/holidays", json=[])).status_code == 200

    assert (await sara.get("/v1/mailbox")).status_code == 403
    res = await admin.put("/v1/mailbox", json={"connection_id": "conn_gmail", "label": "Hiring"})
    assert res.status_code == 200
    assert (await admin.get("/v1/mailbox")).json()["mailbox"] == {
        "connection_id": "conn_gmail",
        "label": "Hiring",
    }


async def test_people_preferences_and_invitations(stack: Stack) -> None:
    sara = await stack.as_user("sara")
    res = await sara.patch("/v1/me/settings", json={"default_view": "list", "theme": "dark"})
    assert res.status_code == 200
    assert res.json()["default_view"] == "list"
    assert (await sara.patch("/v1/me/settings", json={"theme": "neon"})).status_code == 422
    assert (await sara.get("/v1/me/settings")).json()["theme"] == "dark"
    me = (await sara.get("/v1/me")).json()
    assert me["settings"]["default_view"] == "list"
    assert me["role"] == "recruiter"
    await sara.patch("/v1/me/settings", json={"default_view": "kanban", "theme": "system"})

    tasks = (await sara.get("/v1/me/tasks")).json()
    assert {"reviews_waiting", "upcoming_interviews", "approvals_waiting"} <= set(tasks)
    org = (await sara.get("/v1/org")).json()
    assert org["id"] == stack.org
    assert org["verified"] is True

    members = (await sara.get("/v1/members", params={"refresh": True})).json()["items"]
    roles = {m["user_id"]: m["role"] for m in members}
    assert roles[stack.uid("negar")] == "owner"
    assert roles[stack.uid("ali")] == "hiring_manager"

    invite = {"email": f"newhire.{stack.run_id}@diginow.example", "name": "Nima Jafari"}
    res = await sara.post("/v1/members/invitations", json={**invite, "role": "recruiter"})
    assert res.status_code == 403
    admin = await stack.as_user("leila")
    res = await admin.post("/v1/members/invitations", json={**invite, "role": "owner"})
    assert res.status_code == 422
    res = await admin.post("/v1/members/invitations", json={**invite, "role": "interviewer"})
    assert res.status_code == 201, res.text
    mail = await stack.wait_mail(invite["email"], after=0)
    assert "/invitations/" in mail.text or "invit" in mail.text.lower()
