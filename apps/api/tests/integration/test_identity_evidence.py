import pytest
from api_harness import Factory, Stack
from sqlalchemy import select

from kadr_api.context import tenant_ctx
from kadr_api.db import tenant_session
from kadr_api.models import Candidate, CandidateContact, DuplicateSuggestion
from kadr_api.services.candidates import (
    delivery_contacts,
    reindex,
    suggest_probable_duplicates,
    upsert_candidate,
)
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def _contact(person: Candidate, kind: str, value: str) -> CandidateContact:
    return CandidateContact(
        id=new_id("ot"),
        tenant_id=person.tenant_id,
        candidate_id=person.id,
        kind=kind,
        value_normalized=value,
    )


async def test_namesakes_with_two_distinct_contacts_in_the_same_team(stack: Stack) -> None:
    job = {"title": "کارشناس محصول", "company": "سبز کوه", "from": "۱۳۹۵", "to": "۱۳۹۹"}
    people: list[Candidate] = []
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)

        def member(index: int, name: str = "ندا مرادی", *, claimed: bool = False) -> Candidate:
            person = Candidate(
                id=new_id("cand"),
                tenant_id=stack.org,
                name=name,
                city="یزد",
                profile={"experience": [job]},
            )
            reindex(person)
            people.append(person)
            session.add(person)
            email = _contact(person, "email", f"team.{index}@example.test")
            phone = _contact(person, "phone", f"+98919044060{index}")
            phone.claimed = claimed
            session.add_all([email, phone])
            return person

        first = member(0)
        namesake = member(1, "ندا مرادي")
        transliterated = member(2, "Neda Moradi")
        scan = member(3)
        scan.field_sources = {"email": {"source": "ocr", "low_confidence": True}}
        disputed = member(4, claimed=True)
        layout = member(5)
        layout.field_sources = {"phone": {"source": "pdf-layout", "low_confidence": True}}
        await session.flush()
        expected = {person.id for person in (transliterated, scan, disputed, layout)}
        for person in (first, namesake):
            reviews = await suggest_probable_duplicates(ctx, person)
            await session.flush()
            peers = {cid for row in reviews for cid in (row.candidate_a, row.candidate_b)}
            assert peers == {person.id, *expected}
            assert all(row.status == "open" for row in reviews)
        assert all(not person.merged_into for person in people)
        assert (await delivery_contacts(session, scan.id))[0] == []
        assert (await delivery_contacts(session, layout.id))[1] == []


@pytest.mark.parametrize("retired", ["email", "phone"])
async def test_a_retired_secondary_contact_cannot_complete_an_import_match(
    stack: Stack, retired: str
) -> None:
    name = "شادی امیری"
    live = f"current.{retired}@example.test"
    phone = "+989190440612" if retired == "email" else "+989190440613"
    old = "archived@example.test" if retired == "email" else "+989190440614"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        person = Candidate(id=new_id("cand"), tenant_id=stack.org, name=name)
        reindex(person)
        current = {
            "email": _contact(person, "email", live),
            "phone": _contact(person, "phone", phone),
        }
        stale = _contact(person, retired, old)
        stale.is_primary = False
        person.field_sources = {
            retired: {"source": "manual", "reviewed_contact_id": current[retired].id}
        }
        session.add_all([person, *current.values(), stale])
        await session.flush()

        matched, created = await upsert_candidate(
            ctx, name=name, emails=[live], phones=[phone], extracted_contacts=True
        )
        assert not created
        assert matched.id == person.id
        other, created = await upsert_candidate(
            ctx,
            name=name,
            emails=[old if retired == "email" else live],
            phones=[old if retired == "phone" else phone],
            extracted_contacts=True,
        )
        assert created
        assert other.id != person.id
        assert (await delivery_contacts(session, person.id)) == ([live], [phone])
        pair = await session.scalar(
            select(DuplicateSuggestion).where(
                DuplicateSuggestion.candidate_a == min(person.id, other.id),
                DuplicateSuggestion.candidate_b == max(person.id, other.id),
            )
        )
        assert pair is not None
        assert pair.status == "open"
        assert "same_phone" in pair.signals
        assert "same_email" in pair.signals


async def test_pdf_address_is_held_independently_and_cannot_merge_an_applicant(
    stack: Stack,
) -> None:
    name = "بهار وطن"
    email = "sana.pdf@example.test"
    phone = "+989130236748"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        person, created = await upsert_candidate(
            ctx,
            name=name,
            emails=[email],
            phones=[phone],
            extracted_contacts=True,
            email_from_layout=True,
        )
        assert created
        assert person.field_sources["email"]["source"] == "pdf-layout"
        assert await delivery_contacts(session, person.id) == ([], [phone])
        match, created = await upsert_candidate(
            ctx,
            name=name,
            emails=[email],
            phones=[phone],
            extracted_contacts=True,
        )
        assert created
        assert match.id != person.id
        assert await delivery_contacts(session, person.id) == ([], [phone])
        original, created = await upsert_candidate(
            ctx,
            name=name,
            emails=["direct.address@example.test"],
            phones=["+989139876152"],
        )
        assert created
        recovered, created = await upsert_candidate(
            ctx,
            name=name,
            emails=["direct.address@example.test"],
            phones=["+989139876152"],
            extracted_contacts=True,
            email_from_layout=True,
            phone_from_layout=True,
        )
        assert created
        assert recovered.id != original.id
        assert await delivery_contacts(session, recovered.id) == ([], [])
        assert await delivery_contacts(session, original.id) == (
            ["direct.address@example.test"],
            ["+989139876152"],
        )


@pytest.mark.parametrize(
    ("field_source", "same_row", "content_type", "expect_review"),
    [
        ("pdf-layout", True, "application/pdf", False),
        ("pattern", True, "application/pdf", True),
        ("pdf-layout", False, "application/pdf", True),
        ("pdf-layout", True, "image/png", True),
    ],
)
async def test_two_reader_conflicts_only_suppress_an_unrelated_name_suggestion(
    stack: Stack,
    factory: Factory,
    field_source: str,
    same_row: bool,
    content_type: str,
    expect_review: bool,
) -> None:
    job = await factory.open_job(title="Quality planner")
    service = await stack.as_service("kadr-intake")
    name = "ترانه نعمتی"
    work = [{"title": "کارشناس", "company": "سپید رود", "from": "۱۳۹۸", "to": "۱۴۰۱"}]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        first, _ = await upsert_candidate(
            ctx, name=name, emails=["first-reader@example.org"], phones=["+989191430204"]
        )
        first.profile = {"experience": work}
        reindex(first)
        first_id = first.id
    number = "+989191430205"
    response = await service.post(
        "/internal/v1/intake/applications",
        json={
            "tenant_id": stack.org,
            "job_id": job["id"],
            "source_type": "import",
            "source_channel": "zip",
            "external_id": new_id("ref"),
            "name": name,
            "core_file_id": new_id("file"),
            "content_type": content_type,
            "phones": [number],
            "phone_from_layout": True,
            "emails": ["second-reader@example.org"],
        },
    )
    assert response.status_code == 200, response.text
    second_id = response.json()["candidate_id"]
    assert first_id != second_id
    result = await service.post(
        f"/internal/v1/files/{response.json()['file_id']}/parsed",
        json={
            "status": "parsed",
            "fields": {
                "experience": {"value": work, "confidence": 0.6},
                "phone": {
                    "value": number if same_row else "+989191430207",
                    "source": field_source,
                    "confidence": 0.65,
                },
            },
        },
    )
    assert result.status_code == 200, result.text
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        second = await session.get(Candidate, second_id)
        assert second is not None
        assert not second.merged_into
        assert second.field_sources["phone"]["low_confidence"]
        assert (await delivery_contacts(session, second_id))[1] == []
        row = await session.scalar(
            select(DuplicateSuggestion).where(
                DuplicateSuggestion.candidate_a == min(first_id, second_id),
                DuplicateSuggestion.candidate_b == max(first_id, second_id),
            )
        )
        assert (row is not None) == expect_review
        if row is not None:
            assert row.status == "open"


@pytest.mark.parametrize("scan_first", [False, True])
@pytest.mark.parametrize(
    ("sample", "email", "number", "repeat_mobile", "expect_review"),
    [
        (0, "studio@example.org", "+989124802456", True, False),
        (1, "studio@example.org", "+989124802456", False, True),
        (2, "studio@example.org", "+989191430204", True, True),
        (3, "first-reader@example.org", "+989124802456", True, True),
        (4, "first-reader@example.orq", "+989124802456", True, True),
        (5, "studio@example.org", "+989191430240", True, True),
    ],
)
async def test_two_different_scan_contacts_only_disambiguate_namesakes(
    stack: Stack,
    factory: Factory,
    scan_first: bool,
    sample: int,
    email: str,
    number: str,
    repeat_mobile: bool,
    expect_review: bool,
) -> None:
    job = await factory.open_job(title="Editor")
    service = await stack.as_service("kadr-intake")
    work = [{"title": "ویراستار", "company": "نشر سپهر", "from": "۱۳۹۸", "to": "۱۴۰۱"}]

    identifier = f"{sample}{int(scan_first)}"

    async def submit(scan: bool) -> str:
        address = identifier + "." + (email if scan else "first-reader@example.org")
        raw = number if scan else "+989191430204"
        mobile = raw[:6] + identifier + raw[8:]
        response = await service.post(
            "/internal/v1/intake/applications",
            json={
                "tenant_id": stack.org,
                "job_id": job["id"],
                "source_type": "import",
                "source_channel": "zip",
                "external_id": new_id("ref"),
                "name": "سارا میرزایی",
                "core_file_id": new_id("file"),
                "content_type": "image/jpeg" if scan else "application/pdf",
                "phones": [mobile],
                "emails": [address],
                "contacts_from_ocr": scan,
            },
        )
        assert response.status_code == 200, response.text
        info = response.json()
        rating = 0.55 if scan else 0.99
        result = await service.post(
            f"/internal/v1/files/{info['file_id']}/parsed",
            json={
                "status": "parsed",
                "fields": {
                    "experience": {"value": work, "confidence": 0.6},
                    "email": {"value": address, "confidence": rating},
                    "phone": {
                        "value": mobile if not scan or repeat_mobile else "+989367800123",
                        "confidence": rating,
                    },
                },
            },
        )
        assert result.status_code == 200, result.text
        return str(info["candidate_id"])

    first, last = await submit(scan_first), await submit(not scan_first)
    assert first != last
    scan_id = first if scan_first else last
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        scan = await session.get(Candidate, scan_id)
        assert scan is not None
        assert scan.merged_into is None
        assert await delivery_contacts(session, scan_id) == ([], [])
        for kind in ("email", "phone"):
            assert scan.field_sources[kind]["low_confidence"] is True
            if not expect_review:
                assert scan.field_sources[kind].get("scan_contact_id")
            if not repeat_mobile:
                assert "scan_contact_id" not in scan.field_sources[kind]
        row = await session.scalar(
            select(DuplicateSuggestion).where(
                DuplicateSuggestion.candidate_a == min(first, last),
                DuplicateSuggestion.candidate_b == max(first, last),
            )
        )
        if expect_review:
            assert row is not None
            assert row.status == "open"
        else:
            assert row is None


@pytest.mark.parametrize("origin", ["same", "split", "secondary", "manual", "extra", "retired"])
async def test_repeated_import_needs_one_current_owner_for_both_channels(
    stack: Stack, origin: str
) -> None:
    work = [{"title": "بازرس", "company": "مرکز پخش", "from": "۱۳۹۷", "to": "۱۴۰۰"}]
    index = ("same", "split", "secondary", "manual", "extra", "retired").index(origin)
    email = f"original.{origin}@example.org"
    phone = f"+98900308953{index}"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)

        def person() -> Candidate:
            record = Candidate(
                id=new_id("cand"),
                tenant_id=stack.org,
                name="حسن مرندی",
                profile={"experience": work},
                field_sources={"name": {"source": "import"}},
            )
            reindex(record)
            session.add(record)
            return record

        original = person()
        other = person()
        repeat = person()
        owner_phone = _contact(person() if origin == "split" else original, "phone", phone)
        if origin == "secondary":
            owner_phone.is_primary = False
        if origin == "retired":
            original.deleted_at = ctx.now
        if origin == "manual":
            repeat.field_sources = {"name": {"source": "manual"}}
        if origin == "extra":
            extra = _contact(repeat, "phone", "+989350077441")
            extra.is_primary = False
            session.add(extra)
        session.add_all(
            [
                _contact(original, "email", email),
                owner_phone,
                _contact(other, "email", f"desk.{origin}@example.org"),
                _contact(other, "phone", f"+98911048891{index}"),
            ]
        )
        for kind, value in (("email", email), ("phone", phone)):
            claim = _contact(repeat, kind, value)
            claim.claimed = True
            session.add(claim)
        await session.flush()
        for left, right in ((repeat, other), (other, repeat)):
            suggestions = await suggest_probable_duplicates(ctx, left)
            await session.flush()
            peers = {cid for row in suggestions for cid in (row.candidate_a, row.candidate_b)}
            assert (right.id in peers) is (origin != "same")
            if left is repeat and origin == "same":
                assert original.id in peers
                assert await delivery_contacts(session, repeat.id) == ([], [])
        assert repeat.merged_into is None


async def test_import_disagreement_holds_only_the_contested_channel(stack: Stack) -> None:
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        phone = "+989058731646"
        original, _ = await upsert_candidate(
            ctx, name="Roya Javadi", emails=["roya-j@example.test"], phones=[phone]
        )
        claimed, created = await upsert_candidate(
            ctx,
            name="Simin Javadi",
            emails=["simin-j@example.test"],
            phones=[phone],
            source="import",
            extracted_contacts=True,
        )
        assert created
        assert claimed.id != original.id
        assert claimed.field_sources["phone"]["low_confidence"] is True
        assert await delivery_contacts(session, original.id) == (["roya-j@example.test"], [phone])
        assert await delivery_contacts(session, claimed.id) == (["simin-j@example.test"], [])
