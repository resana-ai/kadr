from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import AI, CRITERIA, DESCRIPTION, KNOCKOUT, Factory, Stack, User

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

BIASED = "We need a young and energetic salesman, under 30 years old, to grow our accounts. " * 2


def etag(job: dict[str, Any]) -> dict[str, str]:
    return {"If-Match": f'"{job["version"]}"'}


async def fresh(api: User, job_id: str) -> dict[str, Any]:
    return dict((await api.get(f"/v1/jobs/{job_id}")).json())


async def test_jobs_from_templates_copies_and_raw_text(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    template = {
        "name": "Support engineer",
        "title": "Support Engineer",
        "description_en": DESCRIPTION,
        "criteria": CRITERIA[:2],
        "knockouts": [KNOCKOUT],
        "remote_type": "remote",
        "default_team": [{"user_id": stack.uid("maryam"), "role_in_job": "interviewer"}],
    }
    saved = (await sara.post("/v1/job-templates", json=template)).json()
    res = await sara.post(
        "/v1/jobs", json={"title": "Support Engineer", "template_id": saved["id"], "city": "Yazd"}
    )
    assert res.status_code == 201, res.text
    from_template = res.json()
    assert [c["text"] for c in from_template["criteria"]] == [c["text"] for c in CRITERIA[:2]]
    assert len(from_template["knockouts"]) == 1
    roles = {m["user_id"]: m["role_in_job"] for m in from_template["team"]}
    assert roles[stack.uid("maryam")] == "interviewer"
    assert roles[stack.uid("sara")] == "owner_recruiter"
    res = await sara.post("/v1/jobs", json={"title": "Ghost", "template_id": "jtpl_missing"})
    assert res.status_code == 404

    source = await factory.open_job(title="Copied Source Role")
    await sara.put(
        f"/v1/jobs/{source['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("reza"), "role_in_job": "interviewer"},
            ]
        },
    )
    res = await sara.post(
        "/v1/jobs", json={"title": "Copied Target Role", "copy_from_job_id": source["id"]}
    )
    assert res.status_code == 201, res.text
    copy = res.json()
    assert copy["description_en"] == source["description_en"]
    assert len(copy["criteria"]) == len(source["criteria"])
    assert stack.uid("reza") in {m["user_id"] for m in copy["team"]}
    res = await sara.post("/v1/jobs", json={"title": "Ghost", "copy_from_job_id": "job_missing"})
    assert res.status_code == 404

    english = "We are hiring a data engineer.\nYou will own our pipelines.   \n"
    res = await sara.post("/v1/jobs", json={"title": "Raw Data Engineer", "raw_text": english})
    assert res.status_code == 201, res.text
    raw = res.json()
    assert raw["description_en"] == english.strip().replace("   ", "")
    assert raw["draft"]["state"] == "preparing"
    persian = "به یک مهندس داده نیاز داریم.\nمسئولیت خطوط داده با شماست."
    res = await sara.post(
        "/v1/jobs", json={"title": "مهندس داده", "raw_text": persian, "languages": ["fa"]}
    )
    assert res.status_code == 201, res.text
    assert "مهندس داده" in res.json()["description_fa"]

    res = await sara.post(f"/v1/jobs/{raw['id']}/ai-draft", json={"languages": ["en"]})
    assert res.status_code == 200, res.text
    draft = res.json()
    assert draft["available"] is AI
    if not AI:
        assert (await fresh(sara, raw["id"]))["ai_meta"]["assistant_unavailable_at"]


async def test_inclusive_checks_typo_edits_and_limits(stack: Stack) -> None:
    sara = await stack.as_user("sara")
    res = await sara.post(
        "/v1/jobs", json={"title": "Sales Lead", "description_en": BIASED, "city": "Tabriz"}
    )
    assert res.status_code == 201, res.text
    job = res.json()
    check = (await sara.post(f"/v1/jobs/{job['id']}/inclusive-check")).json()
    assert check["ai_available"] is AI
    categories = {f["category"] for f in check["flags"]}
    assert "age" in categories
    assert check["unresolved"]

    res = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"description_en": DESCRIPTION, "typo_only": True},
        headers=etag(job),
    )
    assert res.status_code == 200, res.text
    typo = res.json()
    assert typo["content_version"] == job["content_version"]
    res = await sara.patch(
        f"/v1/jobs/{job['id']}", json={"title": "Sales Team Lead"}, headers=etag(typo)
    )
    edited = res.json()
    assert edited["content_version"] == job["content_version"] + 1
    assert edited["inclusive_flags"] == []
    stale = await sara.patch(f"/v1/jobs/{job['id']}", json={"title": "Stale"}, headers=etag(typo))
    assert stale.status_code == 412
    assert (await sara.patch(f"/v1/jobs/{job['id']}", json={"title": "No etag"})).status_code == 428

    bad_salary = {
        "salary": {
            "min": {"amount": 900_000_000, "currency": "IRR"},
            "max": {"amount": 600_000_000, "currency": "IRR"},
        }
    }
    res = await sara.patch(f"/v1/jobs/{job['id']}", json=bad_salary, headers=etag(edited))
    assert res.status_code == 422
    many = [{**CRITERIA[0], "text": f"Criterion number {i}"} for i in range(16)]
    res = await sara.patch(f"/v1/jobs/{job['id']}", json={"criteria": many}, headers=etag(edited))
    assert res.status_code == 422
    knockouts = [{**KNOCKOUT, "question": f"Question {i}?"} for i in range(6)]
    res = await sara.patch(
        f"/v1/jobs/{job['id']}", json={"knockouts": knockouts}, headers=etag(edited)
    )
    assert res.status_code == 422
    empty = await sara.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    assert empty.status_code == 422
    maryam = await stack.as_user("maryam")
    assert (await maryam.post(f"/v1/jobs/{job['id']}/criteria/confirm")).status_code in (403, 404)

    salaried = {
        "salary": {
            "min": {"amount": 500_000_000, "currency": "IRR"},
            "max": {"amount": 700_000_000, "currency": "IRR"},
            "period": "monthly",
            "visible": True,
        }
    }
    res = await sara.patch(f"/v1/jobs/{job['id']}", json=salaried, headers=etag(edited))
    assert res.status_code == 200, res.text
    assert res.json()["salary"]["min"]["amount"] == 500_000_000
    assert (await sara.delete(f"/v1/jobs/{job['id']}")).status_code == 204
    assert (await sara.get(f"/v1/jobs/{job['id']}")).status_code == 404


async def test_hiring_manager_hands_drafts_to_recruiters(stack: Stack) -> None:
    ali = await stack.as_user("ali")
    res = await ali.post(
        "/v1/jobs",
        json={"title": "Hand-off Designer", "description_en": DESCRIPTION, "city": "Rasht"},
    )
    assert res.status_code == 201, res.text
    job = res.json()
    assert job["my_team_role"] == "hiring_manager"
    res = await ali.patch(f"/v1/jobs/{job['id']}", json={"criteria": CRITERIA}, headers=etag(job))
    assert res.status_code == 200, res.text
    assert (await ali.post(f"/v1/jobs/{job['id']}/criteria/confirm")).status_code == 200
    res = await ali.post(
        f"/v1/jobs/{job['id']}/submit", json={"channels": [{"channel": "careers"}]}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "pending_approval"
    again = await ali.post(
        f"/v1/jobs/{job['id']}/submit", json={"channels": [{"channel": "careers"}]}
    )
    assert again.status_code == 409
    owner = await stack.as_user("negar")
    res = await owner.post(f"/v1/jobs/{job['id']}/approve", json={})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "open"
    viewer = await stack.as_user("amir")
    res = await viewer.post(
        f"/v1/jobs/{job['id']}/submit", json={"channels": [{"channel": "careers"}]}
    )
    assert res.status_code in (403, 404)


async def test_reopening_closed_and_filled_jobs(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Reopen Rules Role", headcount=1)
    applied = await factory.apply(
        job["id"], name="Reopen Person", phone="09126669900", email="reopen@example.com"
    )
    await stack.settle()
    assert (await sara.delete(f"/v1/jobs/{job['id']}")).status_code == 409
    res = await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "cancelled"})
    assert res.status_code == 200, res.text
    assert res.json()["suggest_result_message"] is True
    assert (
        await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "cancelled"})
    ).status_code == 409
    res = await sara.post(f"/v1/jobs/{job['id']}/reopen", json={})
    assert res.status_code == 200, res.text
    assert res.json()["closed_reason"] is None

    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/hire",
        json={"start_date": (datetime.now(UTC) + timedelta(days=30)).date().isoformat()},
    )
    assert res.status_code == 200, res.text
    filled = await fresh(sara, job["id"])
    assert filled["status"] == "filled"
    res = await sara.post(f"/v1/jobs/{job['id']}/reopen", json={"headcount": 1})
    assert res.status_code == 422
    res = await sara.post(f"/v1/jobs/{job['id']}/reopen", json={"headcount": 2})
    assert res.status_code == 200, res.text
    assert res.json()["headcount"] == 2
    assert res.json()["status"] == "open"


async def test_job_list_filters(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    place = (await admin.post("/v1/locations", json={"name": "Kish office", "city": "Kish"})).json()
    before = datetime.now(UTC) - timedelta(seconds=5)
    job = await factory.open_job(title="Filter Island Role", location_id=place["id"])
    draft = (
        await sara.post("/v1/jobs", json={"title": "Filter Island Draft", "city": "Kish"})
    ).json()

    async def ids(**params: Any) -> set[str]:
        res = await sara.get("/v1/jobs", params=params)
        assert res.status_code == 200, res.text
        return {j["id"] for j in res.json()["items"]}

    assert job["id"] in await ids(status="active", q="Filter Island")
    assert draft["id"] not in await ids(status="active", q="Filter Island")
    assert {job["id"], draft["id"]} <= await ids(status="draft,open", q="Filter Island")
    assert await ids(location_id=place["id"]) == {job["id"]}
    assert job["id"] in await ids(owner_id=stack.uid("sara"), q="Island Role")
    assert draft["id"] in await ids(updated_since=before.isoformat(), q="Filter")
    assert await ids(q="Filter Nowhere") == set()


async def test_persian_text_is_stored_as_it_was_written(stack: Stack) -> None:
    sara = await stack.as_user("sara")
    title = "مسئول فروش منطقه‌ی ۲"
    created = await sara.post(
        "/v1/jobs", json={"title": "مسئول  فروش منطقه‌ی ۲", "city": "Tehran", "languages": ["fa"]}
    )
    assert created.status_code == 201, created.text
    job = created.json()
    assert job["title"] == title
    criteria = [
        {"text": "تسلط به كوئری‌نویسی در PostgreSQL", "kind": "must"},
        {"text": "دست‌کم ۴ سال سابقه‌ی مسئولیت فروش", "kind": "nice"},
    ]
    patched = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"criteria": criteria},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert patched.status_code == 200, patched.text
    assert [c["text"] for c in patched.json()["criteria"]] == [
        "تسلط به کوئری‌نویسی در PostgreSQL",
        "دست‌کم ۴ سال سابقه‌ی مسئولیت فروش",
    ]
    for query in ("مسئول فروش", "مسيول فروش", "مسیول فروش"):
        found = await sara.get("/v1/jobs", params={"status": "all", "q": query})
        assert job["id"] in {j["id"] for j in found.json()["items"]}, query
