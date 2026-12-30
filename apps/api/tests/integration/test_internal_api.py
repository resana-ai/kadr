import secrets

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select

from kadr_api.db import system_session
from kadr_api.models import Outbox
from kadr_api.relay import ANSWERS

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

MISSING = [
    ("GET", "/internal/v1/publications/pub_missing", None),
    ("POST", "/internal/v1/publications/pub_missing/status", {"status": "published"}),
    ("GET", "/internal/v1/resana-jobs/rj_missing", None),
    ("GET", "/internal/v1/files/file_missing", None),
    ("POST", "/internal/v1/files/file_missing/parsed", {"status": "parsed"}),
    ("POST", "/internal/v1/imports/imp_missing", {"status": "done"}),
    ("GET", "/internal/v1/applications/app_missing/screening-input", None),
    ("POST", "/internal/v1/applications/app_missing/screening-result", {}),
    ("GET", "/internal/v1/applications/by-resana/ra_missing", None),
    ("GET", "/internal/v1/applications/by-grant/grt_missing", None),
    ("POST", "/internal/v1/applications/app_missing/withdrawn", {}),
    ("GET", "/internal/v1/tenants/org_missing/careers-site", None),
    ("GET", "/internal/v1/jobs/job_missing", None),
]


async def test_internal_lookups_report_missing_records(stack: Stack) -> None:
    service = await stack.as_service("kadr-intake")
    for method, path, body in MISSING:
        res = (
            await service.request(method, path, json=body)
            if body is not None
            else await service.get(path)
        )
        assert res.status_code == 404, f"{method} {path}: {res.status_code} {res.text[:200]}"
    assert (await stack.client.get("/internal/v1/jobs/job_missing")).status_code == 401
    person = await stack.as_user("sara")
    assert (await person.get("/internal/v1/jobs/job_missing")).status_code in (401, 403)


async def test_publications_parsing_and_withdrawals(stack: Stack, factory: Factory) -> None:
    service = await stack.as_service("kadr-publisher")
    job = await factory.open_job(title="Internal Plumbing Role")
    sara = await stack.as_user("sara")
    summary = (await service.get(f"/internal/v1/jobs/{job['id']}")).json()
    assert summary["tenant_id"] == stack.org
    assert summary["status"] == "open"
    postings = (await service.get(f"/internal/v1/jobs/{job['id']}/publications")).json()["items"]
    careers = next(p for p in postings if p["channel"] == "careers")
    detail = (await service.get(f"/internal/v1/publications/{careers['id']}")).json()
    assert detail["job"]["title"] == "Internal Plumbing Role"
    assert detail["tracking_url"]
    listed = (
        await service.get(
            "/internal/v1/publications",
            params={"mode": "careers", "status": "published", "limit": 500},
        )
    ).json()["items"]
    assert any(p["id"] == careers["id"] for p in listed)
    site = (await service.get(f"/internal/v1/tenants/{stack.org}/careers-site")).json()
    assert site["slug"]

    removed = await sara.delete(f"/v1/publications/{careers['id']}")
    assert removed.status_code in (200, 204), removed.text
    await stack.settle()
    ignored = await service.post(
        f"/internal/v1/publications/{careers['id']}/status", json={"status": "published"}
    )
    assert ignored.json()["ignored"] is True

    applied = await factory.apply(
        job["id"], name="Parsing Person", phone="09126660101", email="parsing@example.com"
    )
    await stack.settle()
    app_id = applied["application_id"]
    file_id = (await sara.get(f"/v1/applications/{app_id}")).json()["resume"]["file_id"]
    info = (await service.get(f"/internal/v1/files/{file_id}")).json()
    assert info["application_id"] == app_id

    res = await service.post(
        f"/internal/v1/files/{file_id}/parsed",
        json={
            "status": "parsed",
            "pages": ["Parsing Person\nSenior engineer in Isfahan\nparsing.alt@example.com"],
            "fields": {
                "headline": {"value": "Senior engineer", "confidence": 0.9},
                "city": {"value": "Isfahan", "confidence": 0.6},
                "links": {"value": ["https://github.com/parsing"], "confidence": 0.95},
                "email": {"value": "parsing.alt@example.com", "confidence": 0.9},
                "phone": {"value": "09126660199", "confidence": 0.8},
                "skills": {"value": ["Go", "SQL"], "confidence": 0.8},
                "gender": {"value": "x", "confidence": 1.0},
            },
            "sha256": "ab" * 32,
            "size": 2048,
            "content_type": "application/pdf",
        },
    )
    assert res.status_code == 200, res.text
    candidate_id = (await sara.get(f"/v1/applications/{app_id}")).json()["candidate"]["id"]
    candidate = (await sara.get(f"/v1/candidates/{candidate_id}")).json()
    assert candidate["emails"] == ["parsing@example.com"]
    assert len(candidate["phones"]) == 1
    assert candidate["phones"][0].endswith("9126660101")
    assert "https://github.com/parsing" in candidate["links"]
    assert "gender" not in (candidate.get("profile") or {})

    for status, tag in (("parse_failed", "Résumé not parsed"), ("rejected", "Invalid file")):
        res = await service.post(f"/internal/v1/files/{file_id}/parsed", json={"status": status})
        assert res.status_code == 200, res.text
        assert tag in (await sara.get(f"/v1/applications/{app_id}")).json()["tags"]
    assert (await sara.get(f"/v1/applications/{app_id}/resume")).status_code == 404
    res = await service.post(
        f"/internal/v1/files/{file_id}/parsed", json={"status": "parsed", "pages": ["again"]}
    )
    assert res.status_code == 200
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["intake_status"] == "complete"

    screening_input = (
        await service.get(f"/internal/v1/applications/{app_id}/screening-input")
    ).json()
    assert screening_input["application_id"] == app_id
    pending = (
        await service.get(
            f"/internal/v1/tenants/{stack.org}/pending-screening", params={"status": "pending_ai"}
        )
    ).json()
    assert pending["status"] == "pending_ai"
    everywhere = (await service.get("/internal/v1/pending-screening", params={"limit": 5})).json()
    assert len(everywhere["items"]) <= 5

    res = await service.post(
        f"/internal/v1/applications/{app_id}/withdrawn", json={"reason": "Took another offer"}
    )
    assert res.json()["status"] == "withdrawn"
    again = await service.post(f"/internal/v1/applications/{app_id}/withdrawn", json={})
    assert again.json()["status"] == "withdrawn"
    assert (
        await service.get(f"/internal/v1/applications/{app_id}/screening-input")
    ).status_code == 404
    late = await service.post(
        f"/internal/v1/applications/{app_id}/screening-result",
        json={"status": "pending_quota", "knockout_flags": [{"question": "late"}]},
    )
    assert late.json() == {
        "application_id": app_id,
        "result_id": None,
        "screening_status": "skipped",
    }
    deferred = await service.get(
        f"/internal/v1/tenants/{stack.org}/pending-screening", params={"status": "pending_quota"}
    )
    assert app_id not in deferred.json()["items"]
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["screening_status"] == "skipped"


async def test_intake_replies_deliveries_and_privacy_requests(
    stack: Stack, factory: Factory
) -> None:
    service = await stack.as_service("kadr-intake")
    job = await factory.open_job(title="Internal Intake Role")
    external = f"ra_{secrets.token_hex(4)}"
    body = {
        "tenant_id": stack.org,
        "job_id": job["id"],
        "source_type": "resana",
        "external_id": external,
        "name": "Marketplace Applicant",
        "emails": [f"{external}@example.com"],
        "phones": ["09126660202"],
        "resana_application_id": external,
        "locale": "fa",
    }
    first = await service.post("/internal/v1/intake/applications", json=body)
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    again = await service.post("/internal/v1/intake/applications", json=body)
    assert again.json() == {
        **again.json(),
        "application_id": first.json()["application_id"],
        "created": False,
    }
    found = (await service.get(f"/internal/v1/applications/by-resana/{external}")).json()
    assert found["application_id"] == first.json()["application_id"]
    wrong = await service.post(
        "/internal/v1/intake/applications",
        json={**body, "job_id": "job_missing", "resana_application_id": None},
    )
    assert wrong.status_code == 404
    other = await service.post(
        "/internal/v1/intake/applications",
        json={**body, "tenant_id": stack.other_org, "resana_application_id": None},
    )
    assert other.status_code == 404

    app_id = first.json()["application_id"]
    message = {
        "tenant_id": stack.org,
        "application_id": app_id,
        "channel": "email",
        "body": "Thank you, I am available next week.",
        "comms_message_id": f"cm_{secrets.token_hex(4)}",
    }
    received = await service.post("/internal/v1/messages/inbound", json=message)
    assert received.status_code == 200, received.text
    duplicate = await service.post("/internal/v1/messages/inbound", json=message)
    assert duplicate.json()["message_id"] == received.json()["message_id"]
    stranger = await service.post(
        "/internal/v1/messages/inbound", json={**message, "tenant_id": stack.other_org}
    )
    assert stranger.status_code == 404
    sara = await stack.as_user("sara")
    replies = (await sara.get(f"/v1/applications/{app_id}/messages")).json()["items"]
    assert any(m["direction"] == "in" and "available next week" in m["body"] for m in replies)
    delivered = await service.post(
        "/internal/v1/messages/delivery",
        json={"tenant_id": stack.org, "comms_message_id": "cm_unknown", "status": "delivered"},
    )
    assert delivered.json() == {"message_id": None}

    bad = await service.post(
        "/internal/v1/dsr", json={"core_dsr_id": "dsr_x", "kind": "mystery", "subject": {}}
    )
    assert bad.status_code == 422
    request = {
        "core_dsr_id": f"dsr_{secrets.token_hex(4)}",
        "kind": "access",
        "subject": {"email": f"{external}@example.com"},
    }
    for bad_id in (None, 1, "", " ", ".", "..", "a/b", "dsrr_1:org", "a%20", "a" * 65):
        invalid = {**request, "kind": "delete", "core_dsr_id": bad_id}
        assert (await service.post("/internal/v1/dsr", json=invalid)).status_code == 422
    for products in ([], ["other"], "kadr", ["kadr", 1]):
        wrong = {**request, "kind": "delete", "products": products}
        assert (await service.post("/internal/v1/dsr", json=wrong)).status_code == 422
    res = await service.post("/internal/v1/dsr", json=request)
    assert res.status_code == 200, res.text
    assert len(res.json()["tasks"]) == 1
    assert (await service.post("/internal/v1/dsr", json=request)).json()["tasks"] == []
    account = await stack.as_account("amir")
    real = await account.post(
        "/platform/v1/me/dsr",
        json={"kind": "delete"},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert real.status_code == 202, real.text
    dsr_id = real.json()["dsr_id"]
    nobody = await service.post(
        "/internal/v1/dsr",
        json={
            "core_dsr_id": dsr_id,
            "kind": "erasure",
            "subject": {"email": "nobody@nowhere.example"},
        },
    )
    assert nobody.status_code == 200, nobody.text
    assert nobody.json()["tasks"] == []
    missing_id = f"dsr_unknown_{secrets.token_hex(4)}"
    unknown = await service.post(
        "/internal/v1/dsr",
        json={
            "core_dsr_id": missing_id,
            "kind": "delete",
            "subject": {"email": "nobody@nowhere.example"},
        },
    )
    assert unknown.status_code == 200
    assert unknown.json() == {"tasks": []}
    async with system_session(stack.app.state.sessionmaker) as session:
        answer = (
            await session.scalars(
                select(Outbox).where(Outbox.topic == ANSWERS, Outbox.key == missing_id)
            )
        ).one()
        assert answer.refused == "deletion"
        assert answer.published_at is None
        await session.delete(answer)


async def test_a_withdrawn_consent_and_an_account_find_the_resana_applicant(
    stack: Stack, factory: Factory
) -> None:
    service = await stack.as_service("kadr-intake")
    job = await factory.open_job(title="Consent Role")
    ref = secrets.token_hex(4)
    body = {
        "tenant_id": stack.org,
        "job_id": job["id"],
        "source_type": "resana",
        "external_id": f"ra_{ref}",
        "name": "Marketplace Applicant",
        "emails": [f"{ref}@example.com"],
        "resana_application_id": f"ra_{ref}",
        "resana_user_id": f"usr_{ref}",
        "grant_id": f"grt_{ref}",
        "locale": "fa",
    }
    created = (await service.post("/internal/v1/intake/applications", json=body)).json()
    found = await service.get(f"/internal/v1/applications/by-grant/grt_{ref}")
    assert found.json()["application_id"] == created["application_id"]

    request = {
        "core_dsr_id": f"dsr_{ref}",
        "kind": "delete",
        "subject": {"emails": [], "phones": [], "user_id": f"usr_{ref}"},
    }
    res = await service.post("/internal/v1/dsr", json=request)
    assert res.status_code == 200, res.text
    assert len(res.json()["tasks"]) == 1
