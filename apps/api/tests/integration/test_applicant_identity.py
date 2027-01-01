import secrets
from typing import Any

import pytest
from api_harness import Factory, Stack, User, make_resume

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def candidate_of(api: User, application_id: str) -> dict[str, Any]:
    res = await api.get(f"/v1/applications/{application_id}")
    assert res.status_code == 200, res.text
    return dict(res.json()["candidate"])


async def add_by_staff(api: User, job_id: str, **person: str) -> str:
    res = await api.post(f"/v1/jobs/{job_id}/applications", json=person)
    assert res.status_code == 201, res.text
    return str(res.json()["application_id"])


async def test_a_known_phone_with_a_new_email_stays_a_separate_person(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    first = await factory.open_job(title="Shared Phone Role")
    second = await factory.open_job(title="Shared Phone Role Two")
    a = await factory.apply(
        first["id"], name="Mina Sohrabi", phone="09351110001", email="mina.s@example.com"
    )
    b = await factory.apply(
        second["id"], name="Tara Sohrabi", phone="09351110001", email="tara.s@example.com"
    )
    await stack.settle()
    mina = await candidate_of(sara, a["application_id"])
    tara = await candidate_of(sara, b["application_id"])
    assert mina["id"] != tara["id"]
    assert tara["name"] == "Tara Sohrabi"
    assert await factory.portal_token("tara.s@example.com")
    assert all(
        "Shared Phone Role Two" not in f"{m['subject']} {m['body']}"
        for m in await factory.inbox("mina.s@example.com")
    )

    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(p for p in pairs if {p["a"]["id"], p["b"]["id"]} == {mina["id"], tara["id"]})
    assert "same_phone" in pair["signals"]

    third = await factory.open_job(title="Shared Phone Role Three")
    again = await factory.apply(
        third["id"], name="Tara Sohrabi", phone="09351110001", email="tara.s@example.com"
    )
    await stack.settle()
    apart = await candidate_of(sara, again["application_id"])
    why = "nobody proved the contacts are theirs, so only a recruiter joins the records"
    assert apart["id"] not in {mina["id"], tara["id"]}, why
    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    assert any({p["a"]["id"], p["b"]["id"]} == {tara["id"], apart["id"]} for p in pairs)


async def test_applying_again_makes_a_record_of_its_own_because_a_typed_number_proves_nothing(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Repeat Applicant Role")
    phone = "09351110011"
    email = "mahsa.k@example.com"
    first = await factory.apply(
        job["id"], name="Mahsa Kazemi", phone=phone, email=email, cover_letter="My own words"
    )
    await stack.settle()
    before = (await sara.get(f"/v1/applications/{first['application_id']}")).json()
    fresh = await factory.apply(
        job["id"], name="Reza Ahmadi", phone="09351110012", email="reza.a@example.com"
    )
    again = await factory.apply(
        job["id"],
        name="Omid Tavakoli",
        phone=phone,
        email=email,
        cover_letter="Someone else's words",
    )
    await stack.settle()
    assert again["application_id"] != first["application_id"]
    same = {k: v for k, v in again.items() if k != "application_id"}
    assert same == {k: v for k, v in fresh.items() if k != "application_id"}
    after = (await sara.get(f"/v1/applications/{first['application_id']}")).json()
    assert after == before

    owner = before["candidate"]["id"]
    second = (await candidate_of(sara, again["application_id"]))["id"]
    assert second != owner
    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(p for p in pairs if {p["a"]["id"], p["b"]["id"]} == {owner, second})
    assert {"same_phone", "same_email"} <= set(pair["signals"])
    notes = [m for m in await factory.inbox("mahsa.k@example.com") if "/p/" in str(m["body"])]
    assert len(notes) == 2
    assert all("If this wasn't you" in str(m["body"]) for m in notes)
    assert all("words" not in str(m["body"]) for m in notes)

    res = await sara.post(f"/v1/candidates/{owner}/merge", json={"other_candidate_id": second})
    assert res.status_code == 200, res.text
    res = await sara.post(f"/v1/candidates/{owner}/unmerge")
    assert res.status_code == 200, res.text


async def test_the_daily_limit_of_a_number_is_kept_without_telling_the_applicant(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Daily Limit Role")
    answers = [
        await factory.apply(
            job["id"],
            name=f"Applicant {word}",
            phone="09351110013",
            email=f"{word}.limit@example.com",
        )
        for word in ("one", "two", "three", "four")
    ]
    told = [{k: v for k, v in a.items() if k != "application_id"} for a in answers]
    assert all(t == told[0] for t in told)
    await stack.settle()
    held = (await sara.get(f"/v1/applications/{answers[3]['application_id']}")).json()
    assert held["needs_review"] is True
    assert await factory.inbox("three.limit@example.com")
    assert await factory.inbox("four.limit@example.com") == []


async def test_a_stranger_who_knows_a_phone_gets_no_link_to_that_persons_application(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Quiet Search Role")
    other = await factory.open_job(title="Open Counter Role")
    known = await add_by_staff(sara, job["id"], name="Navid Karami", phone="09351110002")
    stranger = "stranger.one@example.com"
    applied = await factory.apply(
        other["id"], name="Someone Else", phone="09351110002", email=stranger
    )
    await stack.settle()
    res = await stack.client.post("/v1/public/portal-links", json={"contact": stranger})
    assert res.status_code == 202
    received = await factory.inbox(stranger)
    assert received
    assert all("Quiet Search Role" not in f"{m['subject']} {m['body']}" for m in received)
    owner = await candidate_of(sara, known)
    assert owner["id"] != (await candidate_of(sara, applied["application_id"]))["id"]
    detail = (await sara.get(f"/v1/candidates/{owner['id']}")).json()
    assert stranger not in str(detail)


async def test_a_resume_adds_no_address_to_a_person_who_was_already_known(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Known Person Role")
    other = await factory.open_job(title="Known Person Role Two")
    known = await add_by_staff(sara, job["id"], name="Navid Rahimi", phone="09351110003")
    stranger = "stranger.two@example.com"
    applied = await factory.apply(
        other["id"],
        name="Navid Rahimi",
        phone="09351110003",
        resume=make_resume("Navid Rahimi", stranger, "09351110003"),
    )
    await stack.settle()
    service = await stack.as_service("kadr-intake")
    detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    file_id = detail["resume"]["file_id"]
    parsed = await service.post(
        f"/internal/v1/files/{file_id}/parsed",
        json={"status": "parsed", "fields": {"email": {"value": stranger, "confidence": 0.99}}},
    )
    assert parsed.status_code == 200, parsed.text
    owner = await candidate_of(sara, known)
    assert owner["id"] != detail["candidate"]["id"]
    assert stranger not in str((await sara.get(f"/v1/candidates/{owner['id']}")).json())


async def test_a_resume_adds_the_address_of_a_new_applicant(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="New Person Role")
    applied = await factory.apply(job["id"], name="Hoda Zamani", phone="09351110004")
    await stack.settle()
    service = await stack.as_service("kadr-intake")
    detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    file_id = detail["resume"]["file_id"]
    parsed = await service.post(
        f"/internal/v1/files/{file_id}/parsed",
        json={
            "status": "parsed",
            "fields": {"email": {"value": "hoda.z@example.com", "confidence": 0.99}},
        },
    )
    assert parsed.status_code == 200, parsed.text
    person = (await sara.get(f"/v1/candidates/{detail['candidate']['id']}")).json()
    assert "hoda.z@example.com" in str(person)


async def test_staff_cannot_put_two_people_with_one_phone_in_a_job_until_they_decide(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="One Seat Role")
    other = await factory.open_job(title="One Seat Role Two")
    a = await factory.apply(other["id"], name="Parisa Jalali", phone="09351110021")
    b = await factory.apply(job["id"], name="Parisa Jalali", phone="09351110021")
    await stack.settle()
    known = await candidate_of(sara, a["application_id"])
    second = await candidate_of(sara, b["application_id"])
    assert known["id"] != second["id"]
    person = {"name": "Parisa Jalali", "phone": "09351110021"}
    res = await sara.post(f"/v1/jobs/{job['id']}/applications", json=person)
    assert res.status_code == 409, res.text
    assert res.json()["existing_application_id"] == b["application_id"]
    assert res.json()["same_contact"] is True

    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(p for p in pairs if {p["a"]["id"], p["b"]["id"]} == {known["id"], second["id"]})
    res = await sara.post(f"/v1/duplicates/{pair['id']}/dismiss")
    assert res.status_code == 200, res.text
    added = await add_by_staff(sara, job["id"], **person)
    assert added != b["application_id"]


async def test_a_resana_account_updates_its_own_application(stack: Stack, factory: Factory) -> None:
    service = await stack.as_service("kadr-intake")
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Account Role")

    async def intake(user: str, letter: str) -> dict[str, Any]:
        ref = secrets.token_hex(4)
        res = await service.post(
            "/internal/v1/intake/applications",
            json={
                "tenant_id": stack.org,
                "job_id": job["id"],
                "source_type": "resana",
                "external_id": f"ra_{ref}",
                "resana_application_id": f"ra_{ref}",
                "resana_user_id": user,
                "name": "Elham Sadeghi",
                "phones": ["09351110022"],
                "core_file_id": f"file_{ref}",
                "cover_letter": letter,
            },
        )
        assert res.status_code == 200, res.text
        return dict(res.json())

    account = f"usr_{secrets.token_hex(4)}"
    first = await intake(account, "First words")
    again = await intake(account, "Better words")
    assert again["application_id"] == first["application_id"]
    assert again["created"] is False
    detail = (await sara.get(f"/v1/applications/{first['application_id']}")).json()
    assert detail["cover_letter"] == "Better words"
    assert again["file_id"] not in {None, first["file_id"]}
    assert detail["resume"]["file_id"] == again["file_id"]

    stranger = await intake(f"usr_{secrets.token_hex(4)}", "Someone else's words")
    assert stranger["application_id"] != first["application_id"]
    assert (await sara.get(f"/v1/applications/{first['application_id']}")).json()[
        "cover_letter"
    ] == "Better words"
