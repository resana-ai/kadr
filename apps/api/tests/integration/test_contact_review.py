import pytest
from api_harness import Factory, Stack

from kadr_api.db import system_session
from kadr_api.models import Candidate, CandidateMessage
from kadr_api.services.candidates import delivery_contacts

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_scan_contacts_require_review_before_delivery(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Planning Lead")
    sara = await stack.as_user("sara")
    applicant = await factory.apply(
        job["id"], name="Roya Nasiri", phone="09127776112", email="old-scan@example.com"
    )
    await stack.settle()
    token = await factory.portal_token("old-scan@example.com")
    route = f"/v1/applications/{applicant['application_id']}"
    cid = (await sara.get(route)).json()["candidate"]["id"]
    profile = f"/v1/candidates/{cid}"
    old = await sara.post(route + "/messages", json={"body": "Outdated letter"})
    assert old.status_code == 201
    queued_id = old.json()["items"][0]["id"]
    async with system_session(stack.app.state.sessionmaker) as session:
        person = await session.get(Candidate, cid)
        assert person
        person.field_sources = {
            "phone": {"source": "ocr", "low_confidence": True},
            "email": {"source": "ocr", "low_confidence": True},
        }
    await factory.flush_messages()
    async with system_session(stack.app.state.sessionmaker) as session:
        queued = await session.get(CandidateMessage, queued_id)
        assert queued
        assert queued.status == "cancelled"
        assert queued.error == "contact-review-required"
    count = len(stack.sink.to("old-scan@example.com"))
    blocked = await factory.visitor().post(
        f"/v1/public/applications/{token}/data-request", json={"kind": "export"}
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "KADR_CONTACT_REVIEW_REQUIRED"
    assert "old-scan" not in blocked.text
    assert len(stack.sink.to("old-scan@example.com")) == count
    updated = await sara.patch(profile, json={"city": "Shiraz"})
    assert updated.status_code == 200
    version = updated.json()["version"]
    for language in ("fa", "en"):
        blocked = await sara.post(
            route + "/messages",
            json={"body": "Manual message"},
            headers={"Accept-Language": language},
        )
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "KADR_CONTACT_REVIEW_REQUIRED"
        assert "old-scan" not in blocked.text
        assert ("رزومه" if language == "fa" else "résumé") in blocked.json()["title"]
    review = {
        "review_contact": "email",
        "add_email": "corrected@example.com",
        "review_version": version,
    }
    bad = await sara.patch(profile, json={**review, "add_email": "bad"})
    assert bad.status_code == 422
    reviewed = await sara.patch(profile, json=review)
    assert reviewed.status_code == 200
    assert reviewed.json()["emails"] == ["corrected@example.com"]
    assert reviewed.json()["field_sources"]["email"]["source"] == "manual"
    assert reviewed.json()["field_sources"]["phone"]["low_confidence"]
    assert (await sara.patch(profile, json=review)).status_code == 409
    delivered = await sara.post(
        route + "/messages", json={"body": "Manually retried", "channels": ["email", "sms"]}
    )
    assert delivered.status_code == 201
    assert [item["channel"] for item in delivered.json()["items"]] == ["email"]
    await factory.flush_messages()
    assert any("Manually retried" in m.text for m in stack.sink.to("corrected@example.com"))
    assert len(stack.sink.to("old-scan@example.com")) == count
    assert not any("Outdated letter" in m.text for m in stack.sink.to("old-scan@example.com"))


async def test_layout_phone_can_be_confirmed_but_not_by_an_unrelated_patch(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Planning Assistant")
    sara = await stack.as_user("sara")
    applicant = await factory.apply(
        job["id"], name="Ziba Karimi", phone="09127776178", email="layout@example.com"
    )
    await stack.settle()
    app = await sara.get(f"/v1/applications/{applicant['application_id']}")
    cid = app.json()["candidate"]["id"]
    route = f"/v1/candidates/{cid}"
    async with system_session(stack.app.state.sessionmaker) as session:
        person = await session.get(Candidate, cid)
        assert person
        person.field_sources = {"phone": {"source": "pdf-layout", "low_confidence": True}}
    original = (await sara.get(route)).json()
    assert len(original["phones"]) == 1
    await sara.patch(route, json={"add_phone": "09127776178"})
    async with system_session(stack.app.state.sessionmaker) as session:
        assert await delivery_contacts(session, cid) == (["layout@example.com"], [])
    confirm = {
        "review_contact": "phone",
        "review_version": original["version"],
        "add_phone": original["phones"][0],
    }
    stale = await sara.patch(route, json=confirm)
    assert stale.status_code == 409
    confirm["review_version"] = (await sara.get(route)).json()["version"]
    reviewed = await sara.patch(route, json=confirm)
    assert reviewed.status_code == 200
    async with system_session(stack.app.state.sessionmaker) as session:
        assert await delivery_contacts(session, cid) == (["layout@example.com"], original["phones"])


async def test_enrichment_does_not_replace_or_release_contacts(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Reference Analyst")
    submitted = await factory.apply(job["id"], name="Ava Miri", phone="09127776179")
    await stack.settle()
    service = await stack.as_service("kadr-intake")
    detail = (await sara.get(f"/v1/applications/{submitted['application_id']}")).json()
    cid = detail["candidate"]["id"]
    file_id = detail["resume"]["file_id"]
    parsed = await service.post(
        f"/internal/v1/files/{file_id}/parsed",
        json={
            "status": "parsed",
            "fields": {
                "email": {"value": "guessed@example.com", "confidence": 0.45},
                "phone": {"value": "09127770071", "source": "ocr", "confidence": 0.99},
            },
        },
    )
    assert parsed.status_code == 200
    profile = (await sara.get(f"/v1/candidates/{cid}")).json()
    assert profile["field_sources"]["email"]["low_confidence"]
    assert len(profile["phones"]) == 1
    async with system_session(stack.app.state.sessionmaker) as session:
        assert await delivery_contacts(session, cid) == ([], profile["phones"])


async def test_merging_a_scan_does_not_release_it_or_redirect_review(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Merge Contacts")
    trusted = await factory.apply(
        job["id"], name="Amir Jasbi", phone="09127776182", email="trusted@example.com"
    )
    scan = await factory.apply(
        job["id"], name="Amir Jasby", phone="09127776183", email="scan@example.com"
    )
    await stack.settle()
    keep = (await sara.get(f"/v1/applications/{trusted['application_id']}")).json()["candidate"][
        "id"
    ]
    fold = (await sara.get(f"/v1/applications/{scan['application_id']}")).json()["candidate"]["id"]
    async with system_session(stack.app.state.sessionmaker) as session:
        person = await session.get(Candidate, fold)
        assert person
        person.field_sources = {"email": {"source": "ocr", "low_confidence": True}}
    profile = f"/v1/candidates/{fold}"
    version = (await sara.get(profile)).json()["version"]
    review = {
        "review_contact": "email",
        "review_version": version,
        "add_email": "trusted@example.com",
    }
    conflict = await sara.patch(profile, json=review)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "KADR_CONTACT_CONFLICT"
    merged = await sara.post(f"/v1/candidates/{keep}/merge", json={"other_candidate_id": fold})
    assert merged.status_code == 200
    stale = await sara.patch(profile, json={**review, "add_email": "scan@example.com"})
    assert stale.status_code == 409
    assert stale.json()["code"] == "KADR_CONTACT_REVIEW_STALE"
    detail = (await sara.get(f"/v1/candidates/{keep}")).json()
    assert detail["emails"] == ["trusted@example.com"]
    async with system_session(stack.app.state.sessionmaker) as session:
        assert (await delivery_contacts(session, keep))[0] == ["trusted@example.com"]
    assert (await sara.post(f"/v1/candidates/{keep}/unmerge")).status_code == 200
    async with system_session(stack.app.state.sessionmaker) as session:
        assert (await delivery_contacts(session, fold))[0] == []
