from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Stack
from sqlalchemy import func, select

from kadr_api.context import tenant_ctx
from kadr_api.db import tenant_session
from kadr_api.models import Candidate, DuplicateSuggestion
from kadr_api.services.candidates import reindex, suggest_probable_duplicates
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_oldest_matching_record_is_not_hidden_by_newer_namesakes(stack: Stack) -> None:
    date = datetime.now(UTC) - timedelta(days=60)
    common = {"title": "مهندس شبکه", "company": "داده گستر"}
    old = {**common, "from": "1395", "to": "1397"}
    later = {**common, "from": "1400", "to": "1403"}
    people = []
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        for i in range(45):
            job = old if i in (0, 44) else later if i < 23 else {**old, "company": f"سپهر {i}"}
            person = Candidate(
                id=new_id("cand"),
                tenant_id=stack.org,
                name="ندا زمانی",
                profile={"experience": [job]},
                updated_at=date + timedelta(days=i),
            )
            reindex(person)
            people.append(person)
            session.add(person)
        await session.flush()
        for _ in range(2):
            matches = await suggest_probable_duplicates(ctx, people[-1])
            assert len(matches) == 1
            pair = matches[0]
            assert {pair.candidate_a, pair.candidate_b} == {people[0].id, people[-1].id}
            await session.flush()
            assert pair.status == "open"
        count = await session.scalar(
            select(func.count())
            .select_from(DuplicateSuggestion)
            .where(
                (DuplicateSuggestion.candidate_a == people[-1].id)
                | (DuplicateSuggestion.candidate_b == people[-1].id)
            )
        )
        assert count == 1
        assert all(not person.merged_into for person in people)


@pytest.mark.parametrize(
    ("name", "evidence"),
    [
        ("ساناز نوروزی", "۱۳۹۳ تا ۱۳۹۸ | سیمرغ | طراح ارشد"),
        ("پریا رضوی", "شرکت: سیمرغ | زمان: ۱۳۹۳ تا ۱۳۹۸ | عنوان شغلی: طراح ارشد"),
        ("سحر نیازی", "مدت همکاری: ۱۳۹۳ تا ۱۳۹۸ • نقش: طراح ارشد • محل کار: سیمرغ"),
    ],
)
async def test_scan_opens_a_single_review_without_linking_or_reopening(
    stack: Stack,
    name: str,
    evidence: str,
) -> None:
    from kadr_api.services.candidates import dismiss_duplicate

    role = {"title": "طراح ارشد", "company": "سیمرغ", "from": "1393", "to": "1398"}
    scan = Candidate(
        id=new_id("cand"),
        tenant_id=stack.org,
        name=name,
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    reindex(
        scan,
        [f"نام کامل: {name}\nسوابق کاری\n{evidence}\nمهارت‌ها: فروش"],
    )
    records = [scan]
    for item in (role, {**role, "company": "گسترش نو"}, {**role, "from": "1400", "to": "1402"}):
        person = Candidate(
            id=new_id("cand"), tenant_id=stack.org, name=name, profile={"experience": [item]}
        )
        reindex(person)
        records.append(person)
    expected = {scan.id, records[1].id}
    maker = stack.app.state.sessionmaker
    async with tenant_session(maker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        session.add_all(records)
        await session.flush()
        results = await suggest_probable_duplicates(ctx, scan)
        assert len(results) == 1
        pair = results[0]
        await session.flush()
        assert pair.status == "open"
        assert {pair.candidate_a, pair.candidate_b} == expected
        assert set(pair.signals) == {"name_transliteration", "resume_similarity"}
        assert 0.6 <= pair.confidence < 0.8
        review_id = pair.id
        source_id = scan.id
        other_id = records[1].id

    async with tenant_session(maker, stack.org) as session:
        ctx = await tenant_ctx(None, session, stack.org, stack.app.state.platform)
        other = await session.get(Candidate, other_id)
        assert other
        repeated = await suggest_probable_duplicates(ctx, other)
        assert [row.id for row in repeated] == [review_id]
        assert repeated[0].status == "open"
        await dismiss_duplicate(ctx, review_id)
        await session.flush()
        original = await session.get(Candidate, source_id)
        assert original
        await suggest_probable_duplicates(ctx, original)
        await session.flush()
        assert original.field_sources["email"]["low_confidence"]
        candidates = (await session.scalars(select(Candidate).where(Candidate.name == name))).all()
        assert len(candidates) == 4
        assert all(not row.merged_into for row in candidates)
        suggestions = (
            await session.scalars(
                select(DuplicateSuggestion).where(
                    (DuplicateSuggestion.candidate_a.in_(expected))
                    | (DuplicateSuggestion.candidate_b.in_(expected))
                )
            )
        ).all()
        assert [(row.id, row.status) for row in suggestions] == [(review_id, "dismissed")]
