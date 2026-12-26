import httpx
import pytest
from api_harness import Factory, Stack, make_resume

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


async def test_careers_listing_filters_and_lookups(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Remote Copywriter", employment_type="part_time")
    sara = await stack.as_user("sara")
    slug = (await sara.get("/v1/careers-site")).json()["slug"]
    await (await stack.as_user("leila")).post("/v1/careers-site/publish")
    sites = (await stack.public().get("/v1/public/sites")).json()
    assert any(s["slug"] == slug for s in sites["items"])
    listing = (await stack.public().get(f"/v1/public/sites/{slug}/jobs")).json()
    assert any(j["id"] == job["id"] for j in listing["items"])
    assert "Tehran" in listing["facets"]["cities"]
    assert listing["total"] >= len(listing["items"])
    part_time = (
        await stack.public().get(
            f"/v1/public/sites/{slug}/jobs", params={"employment_type": "part_time"}
        )
    ).json()["items"]
    assert part_time
    assert all(j["employment_type"] == "part_time" for j in part_time)
    nowhere = (
        await stack.public().get(f"/v1/public/sites/{slug}/jobs", params={"city": "Atlantis"})
    ).json()
    assert nowhere["items"] == []
    detail = (await stack.public().get(f"/v1/public/sites/{slug}/jobs/{job['slug']}")).json()
    assert detail["id"] == job["id"]
    assert detail["json_ld"]["@type"] == "JobPosting"
    assert (await stack.public().get("/v1/public/sites/no-such-company/jobs")).status_code == 404
    assert (await stack.public().get("/v1/public/hosts/jobs.unknown.example")).status_code == 404


async def test_portal_contact_self_id_uploads_and_withdrawal(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Portal Assistant")
    applied = await factory.apply(
        job["id"], name="Mahdis Arya", phone="09127776600", email="mahdis.a@example.com"
    )
    other = await factory.apply(
        job["id"], name="Ramin Saber", phone="09127776611", email="ramin.s@example.com"
    )
    await stack.settle()
    token = await factory.portal_token("mahdis.a@example.com")
    status = (await factory.visitor().get(f"/v1/public/applications/{token}")).json()
    assert status["job"]["title"] == "Portal Assistant"
    assert (
        await factory.visitor().get("/v1/public/applications/not-a-real-token-value")
    ).status_code == 410

    before = len(stack.sink.to("mahdis.a@example.com"))
    res = await factory.visitor().post(
        "/v1/public/portal-links", json={"contact": "mahdis.a@example.com", "locale": "en"}
    )
    assert res.status_code == 202
    await factory.flush_messages()
    assert len(stack.sink.to("mahdis.a@example.com")) > before
    res = await factory.visitor().post(
        "/v1/public/portal-links", json={"contact": "nobody.here@example.com"}
    )
    assert res.status_code == 202

    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/self-id", json={"gender": "dragon"}
    )
    assert res.status_code == 422
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/self-id", json={"gender": "woman", "age_band": "25_34"}
    )
    assert res.json() == {"status": "recorded"}
    res = await factory.visitor().post(f"/v1/public/applications/{token}/self-id", json={})
    assert res.json() == {"status": "already_submitted"}

    res = await factory.visitor().patch(
        f"/v1/public/applications/{token}/contact", json={"phone": "12345"}
    )
    assert res.status_code == 422
    res = await factory.visitor().patch(
        f"/v1/public/applications/{token}/contact", json={"email": "ramin.s@example.com"}
    )
    assert res.json() == {"updated": ["email"]}, "a taken address gets the answer of a free one"
    res = await factory.visitor().patch(
        f"/v1/public/applications/{token}/contact", json={"email": "mahdis.work@example.com"}
    )
    assert res.json() == {"updated": ["email"]}

    resume = make_resume("Mahdis Arya", "mahdis.work@example.com", "09127776600")
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/uploads",
        json={"name": "mahdis.docx", "content_type": DOCX, "size": len(resume)},
    )
    assert res.status_code == 201, res.text
    ticket = res.json()
    async with httpx.AsyncClient(timeout=60) as http:
        put = await http.put(ticket["upload_url"], content=resume, headers={"Content-Type": DOCX})
    assert put.status_code == 204
    res = await factory.visitor().patch(
        f"/v1/public/applications/{token}/contact",
        json={
            "resume_upload_id": ticket["upload_id"],
            "resume_name": "mahdis.docx",
            "resume_type": DOCX,
        },
    )
    assert res.json() == {"updated": ["resume"]}
    await stack.settle()
    sara = await stack.as_user("sara")
    ramin = (await sara.get(f"/v1/applications/{other['application_id']}")).json()["candidate"]
    mine = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()["candidate"]
    assert ramin["id"] != mine["id"]
    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(p for p in pairs if {p["a"]["id"], p["b"]["id"]} == {ramin["id"], mine["id"]})
    assert "same_email" in pair["signals"]
    detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert detail["intake_status"] == "complete"
    profile = (await sara.get(f"/v1/candidates/{detail['candidate']['id']}")).json()
    assert any(f["name"] == "mahdis.docx" for f in profile["files"])

    res = await factory.visitor().post(f"/v1/public/applications/{token}/withdraw")
    assert res.status_code == 200, res.text
    after = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert after["status"] == "withdrawn"
    still = (await sara.get(f"/v1/applications/{other['application_id']}")).json()
    assert still["status"] == "active"


async def test_portal_data_requests_need_a_code(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Privacy Clerk")
    await factory.apply(job["id"], name="Saba Kia", phone="09127776622", email="saba.k@example.com")
    await stack.settle()
    token = await factory.portal_token("saba.k@example.com")
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/data-request", json={"kind": "everything"}
    )
    assert res.status_code == 422
    before = len(stack.sink.to("saba.k@example.com"))
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/data-request", json={"kind": "export"}
    )
    assert res.status_code == 200, res.text
    otp = res.json()
    assert otp["status"] == "otp_sent"
    code = (await stack.wait_mail("saba.k@example.com", after=before)).code
    wrong = "000000" if code != "000000" else "111111"
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/data-request",
        json={"kind": "export", "otp_id": otp["otp_id"], "code": wrong},
    )
    assert res.status_code == 400
    before = len(stack.sink.to("saba.k@example.com"))
    otp = (
        await factory.visitor().post(
            f"/v1/public/applications/{token}/data-request", json={"kind": "export"}
        )
    ).json()
    code = (await stack.wait_mail("saba.k@example.com", after=before)).code
    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/data-request",
        json={"kind": "export", "otp_id": otp["otp_id"], "code": code},
    )
    assert res.status_code == 200, res.text
    received = res.json()
    assert received["status"] == "received"
    owner = await stack.as_user("negar")
    tasks = (await owner.get("/v1/privacy/dsr")).json()["items"]
    assert any(t["id"] == received["dsr_id"] and t["kind"] == "export" for t in tasks)
