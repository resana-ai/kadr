from typing import Any

import httpx
import pytest
from api_harness import DOCX, Factory, Stack, make_resume, visitor_ip

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def attempt(stack: Stack, job_id: str, body: dict[str, Any]) -> httpx.Response:
    from kadr_api.services import captcha

    headers = {"X-Forwarded-For": visitor_ip()}
    challenge = (await stack.client.get("/v1/public/captcha", headers=headers)).json()
    token = f"{challenge['token']}:{captcha.solve(challenge['token'], challenge['difficulty'])}"
    return await stack.client.post(
        f"/v1/public/jobs/{job_id}/apply",
        headers=headers,
        json={"consents": {"ai_notice_seen": True}, "captcha_token": token, **body},
    )


async def test_apply_form_rules_are_enforced(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Warehouse Supervisor")
    sara = await stack.as_user("sara")
    res = await sara.get(f"/v1/jobs/{job['id']}/application-form")
    form = res.json()
    fields = [
        {"key": f["key"], "required": f["key"] in ("name", "phone", "email", "resume")}
        for f in form["fields"]
    ]
    if not any(f["key"] == "email" for f in fields):
        fields.append({"key": "email", "required": True})
    if not any(f["key"] == "resume" for f in fields):
        fields.append({"key": "resume", "required": True})
    shift = {"type": "text", "label_fa": "کدام شیفت؟", "label_en": "Which shift?", "required": True}
    res = await sara.put(
        f"/v1/jobs/{job['id']}/application-form",
        json={"fields": fields, "questions": [*form["questions"], shift]},
        headers={"If-Match": res.headers["etag"]},
    )
    assert res.status_code == 200, res.text
    questions = res.json()["questions"]
    shift_id = next(q["id"] for q in questions if q["label_en"] == "Which shift?")
    knockout_answers = [
        {"question_id": q["id"], "value": True if q["type"] == "yes_no" else "yes"}
        for q in questions
        if q.get("knockout_ref")
    ]

    person = {"name": "Hamed Jafari", "phone": "09127773351", "email": "hamed.j@example.com"}
    res = await attempt(stack, job["id"], {**person, "consents": {}})
    assert res.status_code == 422
    assert res.json()["field"] == "consents.ai_notice_seen"
    res = await attempt(stack, job["id"], {**person, "phone": "12345"})
    assert res.json()["field"] == "phone"
    res = await attempt(stack, job["id"], {**person, "email": None})
    assert res.json()["field"] == "email"
    res = await attempt(stack, job["id"], person)
    assert res.json()["field"] == "resume"
    upload = await factory.upload_resume(
        job["id"], make_resume("Hamed Jafari", person["email"], person["phone"])
    )
    res = await attempt(stack, job["id"], {**person, **upload, "name": "  "})
    assert res.json()["field"] == "name"
    res = await attempt(stack, job["id"], {**person, **upload, "answers": knockout_answers})
    assert res.status_code == 422
    assert res.json()["field"] == shift_id
    res = await attempt(stack, job["id"], {**person, **upload, "answers": [{"question_id": "q_x"}]})
    assert res.status_code == 422

    posting = (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"][0]
    res = await attempt(
        stack,
        job["id"],
        {
            **person,
            **upload,
            "answers": [*knockout_answers, {"question_id": shift_id, "value": "Night"}],
            "consents": {"ai_notice_seen": True, "talent_pool": True},
            "tracking_code": posting.get("tracking_code") or "nope",
        },
    )
    assert res.status_code == 201, res.text
    await stack.settle()
    app = (await sara.get(f"/v1/applications/{res.json()['application_id']}")).json()
    assert app["candidate"]["talent_pool_opt_in"] is True

    assert (
        await stack.public().post("/v1/public/tracking/NOPE123/click", json={})
    ).status_code == 404
    res = await stack.public().post(
        f"/v1/public/jobs/{job['id']}/uploads",
        json={"name": "huge.pdf", "content_type": "application/pdf", "size": 50 * 1024 * 1024},
    )
    assert res.status_code == 415
    res = await stack.public().post(
        f"/v1/public/jobs/{job['id']}/uploads",
        json={"name": "song.mp3", "content_type": "audio/mpeg", "size": 2048},
    )
    assert res.status_code == 415

    res = await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "filled"})
    assert res.status_code == 200, res.text
    res = await stack.public().post(
        f"/v1/public/jobs/{job['id']}/uploads",
        json={"name": "cv.docx", "content_type": DOCX, "size": 2048},
    )
    assert res.status_code == 409
    res = await attempt(stack, job["id"], {**person, **upload})
    assert res.status_code == 409
    assert (await attempt(stack, "job_missing", person)).status_code == 404


async def test_careers_site_versions_slugs_and_domains(stack: Stack) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    res = await admin.get("/v1/careers-site")
    site = res.json()
    stale = res.headers["etag"]
    res = await admin.put(
        "/v1/careers-site", json={"headline": "Ship with us"}, headers={"If-Match": stale}
    )
    assert res.status_code == 200, res.text
    res = await admin.put(
        "/v1/careers-site", json={"headline": "Ship again"}, headers={"If-Match": stale}
    )
    assert res.status_code == 412

    first = (await admin.post("/v1/careers-site/publish")).json()["published_version"]
    await admin.put("/v1/careers-site", json={"headline": "A newer headline"})
    second = (await admin.post("/v1/careers-site/publish")).json()["published_version"]
    assert second == first + 1
    res = await admin.post(f"/v1/careers-site/versions/{first}/rollback")
    assert res.status_code == 200, res.text
    assert res.json()["draft"]["headline"] == "Ship with us"
    versions = (await admin.get("/v1/careers-site/versions")).json()["items"]
    assert versions[-1]["rollback_of"] == first
    assert (await admin.post("/v1/careers-site/versions/9999/rollback")).status_code == 404

    other = await stack.as_user("parisa", org=stack.other_org)
    theirs = (await other.get("/v1/careers-site")).json()
    res = await admin.put("/v1/careers-site", json={"slug": theirs["slug"]})
    assert res.status_code == 409
    res = await sara.put("/v1/careers-site", json={"slug": f"{site['slug']}-x"})
    assert res.status_code == 403
    moved = await admin.put("/v1/careers-site", json={"slug": f"{site['slug']}-x"})
    assert moved.status_code == 200, moved.text
    assert (await admin.put("/v1/careers-site", json={"slug": site["slug"]})).status_code == 200

    domain = f"jobs-{stack.run_id}.diginow.example"
    assert (
        await admin.post("/v1/careers-site/domains", json={"domain": "nodots"})
    ).status_code == 422
    res = await admin.post("/v1/careers-site/domains", json={"domain": domain})
    assert res.status_code in (200, 402), res.text
    if res.status_code == 200:
        assert (await admin.get(f"/v1/careers-site/domains/{domain}")).status_code == 200
        res = await other.post("/v1/careers-site/domains", json={"domain": domain})
        assert res.status_code in (402, 403, 409)
        assert (await admin.delete(f"/v1/careers-site/domains/{domain}")).status_code == 204
    assert (await admin.get(f"/v1/careers-site/domains/{domain}")).status_code == 404
