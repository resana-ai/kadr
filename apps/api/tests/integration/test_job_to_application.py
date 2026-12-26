import asyncio
from typing import Any

import pytest
from api_harness import AI, RAW_JOB, RAW_JOB_FA, Factory, Stack, User

from kadr_common.platform import Entitlements, PlatformError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_me_resolves_role_from_core(stack: Stack) -> None:
    api = await stack.as_user("sara")
    res = await api.get("/v1/me")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["id"] == stack.uid("sara")
    assert body["role"] == "recruiter"


async def test_requests_without_token_or_membership_are_refused(stack: Stack) -> None:
    res = await stack.client.get("/v1/jobs", headers={"X-Resana-Org": stack.org})
    assert res.status_code == 401
    assert res.headers["content-type"].startswith("application/problem+json")
    assert res.json()["code"] == "KADR_UNAUTHENTICATED"
    outsider = await stack.as_user("parisa", org=stack.org)
    res = await outsider.get("/v1/jobs")
    assert res.status_code == 403
    employee = await stack.as_user("kian")
    assert (await employee.get("/v1/jobs")).status_code == 403


async def test_inclusive_flags_block_publishing_until_resolved(stack: Stack) -> None:
    api = await stack.as_user("sara")
    biased = "به یک کارشناس فروش با روابط عمومی بالا نیاز داریم. فقط آقا، حداکثر ۳۰ سال سن. " * 2
    res = await api.post(
        "/v1/jobs", json={"title": "کارشناس فروش", "description_fa": biased, "city": "اصفهان"}
    )
    assert res.status_code == 201, res.text
    job = res.json()
    categories = {f["category"] for f in job["inclusive_flags"]}
    assert {"gender", "age"} <= categories
    res = await api.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "careers"}]}
    )
    assert res.status_code == 422, res.text
    assert res.json()["code"] == "KADR_UNRESOLVED_INCLUSIVE_FLAGS"
    overrides = [
        {
            "category": f["category"],
            "text": f["text"],
            "justification": "الزام قانونی ثبت‌شده در آیین‌نامه",
        }
        for f in job["inclusive_flags"]
    ]
    res = await api.patch(
        f"/v1/jobs/{job['id']}",
        json={"inclusive_overrides": overrides},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 403
    admin = await stack.as_user("leila")
    res = await admin.patch(
        f"/v1/jobs/{job['id']}",
        json={"inclusive_overrides": overrides},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    assert res.json()["unresolved_flags"] == []
    res = await api.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "careers"}]}
    )
    assert res.status_code == 201, res.text


async def prepared(stack: Stack, api: User, job_id: str) -> dict[str, Any]:
    assert await stack.run_job("job_drafts") == 1
    return dict((await api.get(f"/v1/jobs/{job_id}")).json())


@pytest.mark.ai
async def test_job_draft_ai_criteria_and_publish(stack: Stack) -> None:
    api = await stack.as_user("sara")
    res = await api.post(
        "/v1/jobs",
        json={"title": "Data Engineer", "raw_text": RAW_JOB, "city": "Tehran"},
    )
    assert res.status_code == 201, res.text
    job = await prepared(stack, api, res.json()["id"])
    assert job["status"] == "draft"
    assert job["description_en"]
    assert "men only" not in job["description_en"].lower()
    assert not job["description_fa"]
    assert job["inclusive_flags"] == []
    assert job["criteria"]
    assert all(c["suggested"] for c in job["criteria"])

    res = await api.post(
        f"/v1/jobs/{job['id']}/ai-draft", json={"raw_text": RAW_JOB, "languages": ["en", "fa"]}
    )
    assert res.status_code == 200, res.text
    draft = res.json()
    assert draft["available"] is True
    assert any(f["category"] == "gender" for f in draft["inclusive_flags"])
    assert draft["suggested_criteria"]
    assert draft["prompt_version"].startswith("prompts/kadr/job_writer@")
    assert len(draft["description_en"]) > 60
    assert draft["description_fa"]

    res = await api.patch(f"/v1/jobs/{job['id']}", json={"description_en": draft["description_en"]})
    assert res.status_code == 428, res.text
    res = await api.patch(
        f"/v1/jobs/{job['id']}",
        json={"description_en": draft["description_en"]},
        headers={"If-Match": '"999"'},
    )
    assert res.status_code == 412
    res = await api.patch(
        f"/v1/jobs/{job['id']}",
        json={
            "description_en": draft["description_en"],
            "description_fa": draft["description_fa"],
            "criteria": draft["suggested_criteria"][:3],
            "knockouts": [
                {
                    "question": "Can you work on-site at the Tehran office?",
                    "answer_type": "yes_no",
                    "expected": True,
                    "justification": "The role is on-site and needs regular office presence.",
                }
            ],
        },
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    updated = res.json()
    assert len(updated["criteria"]) == min(3, len(draft["suggested_criteria"]))
    assert len(updated["knockouts"]) == 1
    assert res.headers["etag"] == f'"{updated["version"]}"'

    viewer = await stack.as_user("ali")
    res = await viewer.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    assert res.status_code == 403
    res = await api.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("ali"), "role_in_job": "hiring_manager"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    assert res.status_code == 200, res.text
    res = await viewer.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    assert res.status_code == 200, res.text
    assert res.json()["criteria_confirmed_by"] == stack.uid("ali")

    form = (await api.get(f"/v1/jobs/{job['id']}/application-form")).json()
    assert any(q.get("knockout_ref") for q in form["questions"])

    res = await api.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "careers"}, {"channel": "jobinja"}]},
    )
    assert res.status_code == 201, res.text
    pubs = {p["channel"]: p for p in res.json()["publications"]}
    assert pubs["careers"]["status"] == "published"
    assert pubs["jobinja"]["status"] == "queued"
    assert pubs["jobinja"]["mode"] == "companion"
    assert pubs["jobinja"]["manual_kit"] is None
    assert res.json()["job_status"] == "open"

    await stack.settle()
    published = [
        e
        for e in stack.events("kadr.job")
        if e.type == "kadr.job.published" and e.subject == job["id"]
    ]
    assert len(published) == 1
    channels = {c["channel"]: c for c in (await api.get("/v1/channels")).json()["items"]}
    assert channels["resana"]["available"] is True
    assert all(c["mode"] != "api" for c in channels.values())

    site = (await stack.public().get("/v1/public/sites/diginow/jobs")).json()
    assert any(item["id"] == job["id"] for item in site["items"])
    public = (await stack.public().get(f"/v1/public/jobs/{job['id']}")).json()
    assert public["json_ld"]["@type"] == "JobPosting"
    assert public["status"] == "open"


@pytest.mark.ai
async def test_persian_notes_are_drafted_in_both_languages(stack: Stack) -> None:
    api = await stack.as_user("sara")
    res = await api.post(
        "/v1/jobs",
        json={
            "title": "مهندس داده",
            "title_en": "Data Engineer",
            "raw_text": RAW_JOB_FA,
            "languages": ["fa", "en"],
            "city": "تهران",
        },
        headers={"Accept-Language": "fa"},
    )
    assert res.status_code == 201, res.text
    job = await prepared(stack, api, res.json()["id"])
    assert job["slug"].startswith("data-engineer")
    assert len(job["description_fa"]) > 60
    assert "فقط آقا" not in job["description_fa"]
    assert job["description_en"]
    assert job["inclusive_flags"] == []


async def test_applicants_hear_back_in_their_own_language(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Site Reliability Engineer")
    english = await factory.apply(
        job["id"], name="Dara Kamali", phone="09124440001", email="dara@example.com"
    )
    persian = await factory.apply(
        job["id"],
        name="نازنین کمالی",
        phone="09124440002",
        email="nazanin@example.com",
        locale="fa",
    )
    assert english["message"].startswith("We received your application")
    assert persian["message"].startswith("درخواست شما رسید")
    english_mail = next(
        m for m in await factory.inbox("dara@example.com") if "/p/" in str(m["body"])
    )
    persian_mail = next(
        m for m in await factory.inbox("nazanin@example.com") if "/p/" in str(m["body"])
    )
    assert english_mail["subject"].startswith("We received your application")
    assert "/fa/p/" not in str(english_mail["body"])
    assert "رسید" in persian_mail["subject"]
    assert "/fa/p/" in str(persian_mail["body"])


async def test_candidate_applies_and_lands_in_pipeline(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job()
    result = await factory.apply(
        job["id"], name="Mahsa Kazemi", phone="0912 345 6789", email="mahsa@example.com"
    )
    assert result["status"] == "received"
    application_id = result["application_id"]

    await stack.settle()

    api = await stack.as_user("sara")
    pipeline = (await api.get(f"/v1/jobs/{job['id']}/pipeline")).json()
    first = pipeline["stages"][0]
    assert first["count"] == 1
    listing = (
        await api.get(f"/v1/jobs/{job['id']}/applications", params={"stage_id": first["id"]})
    ).json()
    card = listing["items"][0]
    assert card["id"] == application_id
    assert card["intake_status"] == "complete"
    assert card["screening_status"] == ("done" if AI else "pending_ai")
    assert card["band"] in (("A", "B", "C") if AI else (None,))
    assert card["source"]["type"] == "careers"

    received = [
        e
        for e in stack.events("kadr.application")
        if e.type == "kadr.application.received" and e.subject == application_id
    ]
    assert len(received) == 1
    assert "name" not in received[0].data

    if AI:
        screening = (await api.get(f"/v1/applications/{application_id}/screening")).json()
        assert screening["band"] == card["band"]
        assert screening["prompt_version"].startswith("prompts/kadr/evidence_extractor@")
        assert any(item["verdict"] == "met" and item["evidence"] for item in screening["criteria"])
        for item in screening["criteria"]:
            assert item["verdict"] in ("met", "partial", "not_met", "unknown")
            for evidence in item["evidence"]:
                assert "1991" not in evidence["quote"]
                assert "married" not in evidence["quote"].lower()
        detail = (await api.get(f"/v1/applications/{application_id}")).json()
        assert detail["candidate"]["profile"].get("skills")

    token = await factory.portal_token("mahsa@example.com")
    status = (await factory.visitor().get(f"/v1/public/applications/{token}")).json()
    assert status["status"] in ("received", "reviewing")
    assert status["job"]["title"] == job["title"]


async def test_bad_captcha_and_missing_ai_notice_are_refused(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Support Specialist")
    res = await stack.public().post(
        f"/v1/public/jobs/{job['id']}/apply",
        json={
            "name": "Test Person",
            "phone": "09120000000",
            "consents": {"ai_notice_seen": True},
            "captcha_token": "bad:1",
        },
    )
    assert res.status_code == 400
    assert res.json()["code"] == "KADR_CAPTCHA_FAILED"
    from kadr_api.services import captcha

    challenge = (await stack.public().get("/v1/public/captcha")).json()
    solution = f"{challenge['token']}:{captcha.solve(challenge['token'], challenge['difficulty'])}"
    res = await stack.public().post(
        f"/v1/public/jobs/{job['id']}/apply",
        json={
            "name": "Test Person",
            "phone": "09120000000",
            "consents": {},
            "captcha_token": solution,
        },
    )
    assert res.status_code == 422
    assert res.json()["field"] == "consents.ai_notice_seen"


async def test_free_plan_limits_active_jobs(stack: Stack) -> None:
    owner = await stack.as_user("parisa", org=stack.other_org)
    jobs = []
    for index in range(3):
        res = await owner.post(
            "/v1/jobs",
            json={
                "title": f"Open role {index + 1}",
                "description_en": "A complete description of this role for the company careers site. "
                * 2,
                "city": "Tehran",
            },
        )
        assert res.status_code == 201, res.text
        jobs.append(res.json()["id"])

    async def publish(job_id: str) -> int:
        res = await owner.post(
            f"/v1/jobs/{job_id}/publications", json={"channels": [{"channel": "careers"}]}
        )
        return res.status_code

    together = await asyncio.gather(publish(jobs[0]), publish(jobs[1]))
    assert sorted(together) == [201, 402]
    assert await publish(jobs[2]) == 402
    channels = {c["channel"]: c for c in (await owner.get("/v1/channels")).json()["items"]}
    assert channels["resana"]["available"] is False
    assert channels["resana"]["reason"] == "company_not_verified"


async def test_plan_check_failure_during_activation_and_recovery(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await stack.as_user("sara")
    new = await owner.post(
        "/v1/jobs",
        json={
            "title": "Temporary plan checks",
            "description_en": "Reviewing an opening with its sign-off history and criteria. " * 2,
            "city": "Tehran",
        },
    )
    assert new.status_code == 201, new.text
    job_id = new.json()["id"]
    state: dict[str, Any] = {"plan": "growth", "limits": {"active_jobs": 0}}

    async def check(org_id: str) -> Entitlements:
        assert org_id == stack.org
        if not state:
            raise PlatformError(503, "internal billing response")
        return Entitlements.model_validate(state)

    monkeypatch.setattr(stack.app.state.platform, "entitlements", check)

    async def publish() -> int:
        response = await owner.post(
            f"/v1/jobs/{job_id}/publications", json={"channels": [{"channel": "careers"}]}
        )
        assert "internal billing response" not in response.text
        return response.status_code

    assert await publish() == 402
    state.clear()
    assert await publish() == 503
    assert (await owner.get("/v1/me")).json()["plan"] is None
    state.update(plan="growth", limits={})
    assert await publish() == 503
    assert (await owner.get(f"/v1/jobs/{job_id}")).json()["status"] == "draft"
    state.update(plan="enterprise", limits={"active_jobs": None}, reserved={"ai_screening": 7})
    info = (await owner.get("/v1/me")).json()
    assert info["plan"]["reserved"] == {"ai_screening": 7}
    assert await publish() == 201
