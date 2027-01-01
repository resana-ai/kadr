import secrets
import time
from typing import Any

import pytest
from api_harness import Stack
from test_mcp import _agent

from kadr_api.db import tenant_session
from kadr_api.models import Candidate, CandidateContact, Job
from kadr_api.services.candidates import reindex
from kadr_api.services.org import search_compact_for
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_every_job_and_candidate_is_searched(stack: Stack) -> None:
    api = await stack.as_user("negar")
    assert (await api.get("/v1/jobs")).status_code == 200
    mark = f"a2{secrets.token_hex(4)}"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        for n in range(10_000):
            title = f"آشپز نیمه‌وقت ۲ {mark}" if n == 0 else f"Seller {n} {mark}"
            session.add(
                Job(
                    id=new_id("job"),
                    tenant_id=stack.org,
                    slug=f"{mark}-{n}",
                    title=title,
                    status="open" if n < 5_000 else "draft",
                    owner_id="usr_search",
                    created_by="usr_search",
                    search_compact=search_compact_for(title, None),
                )
            )
        for n in range(130):
            name = f"آرش میرزایی {mark}" if n == 0 else f"Person {n} {mark}"
            session.add(
                Candidate(
                    id=new_id("cand"),
                    tenant_id=stack.org,
                    name=name,
                    search_compact=search_compact_for(name),
                )
            )

    async def ask(path: str, **query: Any) -> dict[str, Any]:
        started = time.monotonic()
        answer = await api.get(path, params=query)
        assert answer.status_code == 200, answer.text
        assert time.monotonic() - started < 1, (path, query)
        return dict(answer.json())

    for words in ("اشپز", "نيمه وقت", "وقت آشپز 2"):
        found = await ask("/v1/jobs", q=f"{words} {mark}")
        assert (found["total"], len(found["items"])) == (1, 1), words
    several = await ask("/v1/jobs", q=mark, status="open", limit=60)
    assert (several["total"], len(several["items"])) == (5_000, 60)
    follow = await ask("/v1/jobs", q=mark, status="open", limit=60, cursor=several["next_cursor"])
    assert not {j["id"] for j in several["items"]} & {j["id"] for j in follow["items"]}
    for words in ("ارش", "ميرزايي"):
        found = await ask("/v1/candidates", q=f"{words} {mark}")
        assert (found["total"], found["items"][0]["name"]) == (1, f"آرش میرزایی {mark}"), words
    assert (await ask("/v1/candidates", q=mark, limit=30))["total"] == 130
    for strange in ("%zz%", "'; --zz", "_zz_"):
        for path in ("/v1/jobs", "/v1/candidates"):
            assert (await ask(path, q=f"{strange}{mark}"))["total"] == 0, strange

    owner = await _agent(stack, "negar")
    first = await owner.call("list_jobs", q=mark, status="open", limit=50)
    assert first["total"] == 5000
    second = await owner.call(
        "list_jobs", q=mark, status="open", limit=50, cursor=first["next_cursor"]
    )
    assert second["total"] == 5000
    assert len({x["job_id"] for p in (first, second) for x in p["items"]}) == 100
    result = await owner.call("list_jobs", q=f"نيمه وقت {mark}", status="open")
    assert result["total"] == 1
    other = await _agent(stack, "sara")
    assert (await other.call("list_jobs", q=mark, status="open"))["total"] == 0


async def test_candidate_codes_keep_digits_alongside_transliterated_names(stack: Stack) -> None:
    api = await stack.as_user("negar")
    assert (await api.get("/v1/candidates")).status_code == 200
    tag = new_id("tag")
    match = Candidate(
        id=new_id("cand"),
        tenant_id=stack.org,
        name="رضا امیری",
        headline="F0AD7123",
        tags=[tag],
    )
    other = Candidate(id=new_id("cand"), tenant_id=stack.org, name="Foad Reza", tags=[tag])
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        for candidate in (match, other):
            reindex(candidate)
            session.add(candidate)

    agent = await _agent(stack, "negar")
    for query, expected in (
        ("f0ad7123", [match.id]),
        ("F۰AD۷۱۲۳", [match.id]),
        ("Reza f0ad7123", [match.id]),
        ("f0ad7124", []),
        ("Foad", [other.id]),
    ):
        filters = {"q": query, "tag": tag}
        response = await api.get("/v1/candidates", params=filters)
        assert response.status_code == 200, response.text
        for page in (response.json(), await agent.call("search_candidates", **filters)):
            assert page["total"] == len(expected), query
            assert [row["id"] for row in page["items"]] == expected, query


async def test_candidate_codes_are_not_redirected_to_phone_lookup(stack: Stack) -> None:
    api = await stack.as_user("negar")
    assert (await api.get("/v1/candidates")).status_code == 200
    tag = new_id("tag")
    code = Candidate(
        id=new_id("cand"),
        tenant_id=stack.org,
        name="Mina Ahmadi",
        headline="KIT09127776022",
        tags=[tag],
    )
    contact = Candidate(id=new_id("cand"), tenant_id=stack.org, name="Sara Azadi", tags=[tag])
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        reindex(code)
        reindex(contact)
        session.add_all([code, contact])
        await session.flush()
        session.add(
            CandidateContact(
                id=new_id("ot"),
                tenant_id=stack.org,
                candidate_id=contact.id,
                kind="phone",
                value_normalized="+989127776022",
            )
        )

    for query, expected in (
        ("kit09127776022", code.id),
        ("KIT۰۹۱۲۷۷۷۶۰۲۲", code.id),
        ("۰۹۱۲ ۷۷۷ ۶۰۲۲", contact.id),
        ("+98 (912) 777-6022", contact.id),
    ):
        response = await api.get("/v1/candidates", params={"q": query, "tag": tag})
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 1, query
        assert response.json()["items"][0]["id"] == expected, query
