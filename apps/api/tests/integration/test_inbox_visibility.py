from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import delete, select
from test_mcp import _agent

from kadr_api.db import tenant_session
from kadr_api.models import (
    Application,
    Candidate,
    CandidateContact,
    CandidateFile,
    DuplicateSuggestion,
    HiringTeamMember,
    Interview,
)
from kadr_api.services.org import search_compact_for
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def seed_inbox(stack: Stack, factory: Factory) -> tuple[str, list[str]]:
    job = await factory.open_job(title="Inbox search")
    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    visible = next(s for s in stages if s["category"] == "interview" and not s["anonymous"])
    hidden = next(s for s in stages if s["category"] == "screen" and s["anonymous"])
    now = datetime.now(UTC)
    ids: list[str] = []
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        for i in range(139):
            stamp = now - timedelta(minutes=i)
            name = ("Quiet review" if i == 0 else "آرش میرزایی" if i > 113 else "Public") + f" {i}"
            candidate = Candidate(
                id=new_id("cand"),
                tenant_id=stack.org,
                name=name,
                search_compact=search_compact_for(name),
                tags=[job["id"]],
            )
            ids.append(new_id("app"))
            session.add(candidate)
            session.add(
                Application(
                    id=ids[-1],
                    job_id=job["id"],
                    candidate_id=candidate.id,
                    tenant_id=stack.org,
                    stage_id=(visible if i else hidden)["id"],
                    anon_number=i + 1,
                    applied_at=stamp,
                    stage_entered_at=stamp,
                    source_type="transfer",
                    last_activity_at=stamp,
                    tags=["Zebra", job["id"]],
                    band="A",
                )
            )
            if i in (1, 2):
                session.add(
                    Interview(
                        id=new_id("int"),
                        application_id=ids[-1],
                        tenant_id=stack.org,
                        job_id=job["id"],
                        interviewers=[stack.uid("maryam")],
                        kind="phone",
                        status="proposed" if i == 1 else "cancelled",
                        created_by=stack.uid("sara"),
                    )
                )
    return job["id"], ids


async def test_inbox_visibility_follows_interview_assignment(
    stack: Stack, factory: Factory
) -> None:
    job, ids = await seed_inbox(stack, factory)
    member = await stack.as_user("maryam")
    page = (
        await member.get("/v1/applications", params={"source": "transfer", "tag": job, "limit": 1})
    ).json()
    assert page["total"] == 1
    assert page["next_cursor"] is None
    assert [a["id"] for a in page["items"]] == [ids[1]]
    for url in ["/v1/applications", f"/v1/jobs/{job}/applications"]:
        assert not (await member.get(url, params={"q": "میرزایی"})).json()["items"]
    other = await stack.as_user("reza")
    assert (await other.get("/v1/applications", params={"tag": job})).json()["total"] == 0


async def test_name_search_respects_personal_reveal(stack: Stack, factory: Factory) -> None:
    job, ids = await seed_inbox(stack, factory)
    sara = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    pages = ["/v1/applications", f"/v1/jobs/{job}/applications"]
    for path in pages:
        assert not (await sara.get(path, params={"q": "Quiet review"})).json()["items"]
    result = await sara.post(
        f"/v1/applications/{ids[0]}/reveal-identity",
        json={"reason": "Required to arrange their interview"},
    )
    assert result.status_code == 200
    for path in pages:
        assert (await sara.get(path, params={"q": "Quiet review"})).json()["items"][0]["id"] == ids[
            0
        ]
        assert not (await owner.get(path, params={"q": "Quiet review"})).json()["items"]


async def test_inbox_search_beyond_first_page(stack: Stack, factory: Factory) -> None:
    job, ids = await seed_inbox(stack, factory)
    sara = await stack.as_user("sara")
    filters = {
        "q": "ارش ميرزايي",
        "stage_category": "interview",
        "band": "A",
        "status": "active",
        "tag": job,
        "source": "transfer",
        "limit": 20,
    }
    page = (await sara.get("/v1/applications", params=filters)).json()
    assert page["total"] == 25
    assert [a["id"] for a in page["items"]] == ids[114:134]
    more = (
        await sara.get("/v1/applications", params={**filters, "cursor": page["next_cursor"]})
    ).json()
    assert more["next_cursor"] is None
    assert [a["id"] for a in more["items"]] == ids[134:]
    assert (await sara.get("/v1/applications", params={**filters, "band": "B"})).json()[
        "total"
    ] == 0


async def test_directory_requires_authorized_identity(stack: Stack, factory: Factory) -> None:
    job, ids = await seed_inbox(stack, factory)
    sara = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    email = f"{ids[0].lower()}@resana.test"
    pair = new_id("dup")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        hidden = await session.scalar(
            select(Application.candidate_id).where(Application.id == ids[0])
        )
        visible = await session.scalar(
            select(Application.candidate_id).where(Application.id == ids[1])
        )
        assert visible is not None
        assert hidden is not None
        session.add(
            CandidateContact(
                id=new_id("ot"),
                tenant_id=stack.org,
                candidate_id=hidden,
                kind="email",
                value_normalized=email,
            )
        )
        session.add(
            DuplicateSuggestion(
                id=pair,
                tenant_id=stack.org,
                candidate_a=visible,
                candidate_b=hidden,
                confidence=0.6,
            )
        )
    route = f"/v1/candidates/{hidden}"
    assert (await sara.get(route)).status_code == 403
    assert (await sara.get("/v1/candidates", params={"q": email})).json()["total"] == 0
    assert (await sara.post("/v1/candidates/lookup", json={"email": email})).json() == {
        "candidate_id": None,
        "applications": [],
    }
    assert (await sara.patch(route, json={"name": "Blocked"})).status_code == 403
    file = {"name": "resume.pdf", "content_type": "application/pdf", "size": 100}
    assert (await sara.post(route + "/files", json=file)).status_code == 403
    assert (await sara.post(route + "/reparse")).status_code == 403
    duplicates = (await sara.get("/v1/duplicates")).json()["items"]
    assert pair not in {p["id"] for p in duplicates}
    assert (await sara.post(f"/v1/duplicates/{pair}/dismiss")).status_code == 403
    assert (
        await sara.post(f"/v1/candidates/{visible}/merge", json={"other_candidate_id": hidden})
    ).status_code == 403
    assert (
        await sara.post(f"/v1/candidates/{visible}/files", json={**file, "application_id": ids[2]})
    ).status_code == 404

    assert (
        await sara.post(
            f"/v1/applications/{ids[0]}/reveal-identity",
            json={"reason": "Confirm the candidate before scheduling"},
        )
    ).status_code == 200
    assert (await sara.get(route)).json()["name"] == "Quiet review 0"
    assert (await owner.get(route)).status_code == 403
    query = {"tag": job, "q": email}
    directory = (await sara.get("/v1/candidates", params=query)).json()
    assert directory["total"] == 1
    assert [row["id"] for row in directory["items"]] == [hidden]
    assert (await owner.get("/v1/candidates", params=query)).json()["total"] == 0
    assert (await owner.post(route + "/data-export")).status_code == 200
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        await session.execute(
            delete(HiringTeamMember).where(
                HiringTeamMember.user_id == stack.uid("sara"), HiringTeamMember.job_id == job
            )
        )
    assert (await sara.get(route)).status_code == 403
    assert (await sara.patch(route, json={"name": "Blocked"})).status_code == 403
    assert (await sara.post(route + "/reparse")).status_code == 403
    assert (await sara.get("/v1/candidates", params={"q": email})).json()["total"] == 0
    assert (await sara.get("/v1/candidates", params=query)).json()["total"] == 0


async def test_directory_hides_other_jobs_and_their_files(stack: Stack, factory: Factory) -> None:
    job, ids = await seed_inbox(stack, factory)
    second = await factory.open_job(title="Separate team")
    sara = await stack.as_user("sara")
    app = new_id("app")
    now = datetime.now(UTC)
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        await session.execute(
            delete(HiringTeamMember).where(
                HiringTeamMember.user_id == stack.uid("sara"),
                HiringTeamMember.job_id == second["id"],
            )
        )
        current = await session.get(Application, ids[1])
        assert current is not None
        cand_id = current.candidate_id
        session.add(
            Application(
                id=app,
                job_id=second["id"],
                candidate_id=cand_id,
                tenant_id=stack.org,
                stage_id=current.stage_id,
                applied_at=now,
                stage_entered_at=now,
                source_type="transfer",
                last_activity_at=now,
            )
        )
        session.add(
            CandidateFile(
                id=new_id("file"),
                tenant_id=stack.org,
                candidate_id=cand_id,
                application_id=app,
                name="Restricted file.pdf",
                content_type="application/pdf",
                size=120,
            )
        )
        candidate = await session.get(Candidate, cand_id)
        assert candidate is not None
        candidate.tags = [job, cand_id]
        unattached = new_id("cand")
        session.add(
            Candidate(
                id=unattached,
                tenant_id=stack.org,
                name="Unassigned import",
                tags=[cand_id],
            )
        )
        candidate.profile = {
            "skills": ["PostgreSQL"],
            "experience": [
                {"title": "Engineer", "company": "Private employer", "from": "2020", "to": "2023"}
            ],
        }
        candidate.field_sources = {"profile.experience": {"low_confidence": True}}
    detail = (await sara.get(f"/v1/candidates/{cand_id}")).json()
    assert [a["id"] for a in detail["applications"]] == [ids[1]]
    assert detail["files"] == []
    application = (await sara.get(f"/v1/applications/{ids[1]}")).json()
    for profile in (detail, application["candidate"]):
        assert profile["profile"] == {"skills": ["PostgreSQL"]}
        assert "profile.experience" not in profile["field_sources"]
    response = await sara.patch(f"/v1/candidates/{cand_id}", json={"profile": {"experience": []}})
    assert response.status_code == 403
    owner = await stack.as_user("negar")
    complete = (await owner.get(f"/v1/candidates/{cand_id}")).json()
    assert complete["profile"]["experience"][0]["company"] == "Private employer"
    assert complete["field_sources"]["profile.experience"]["low_confidence"]
    page = (await sara.get("/v1/candidates", params={"tag": cand_id})).json()
    assert page["total"] == 1
    assert [(row["id"], row["applications"]) for row in page["items"]] == [(cand_id, 1)]
    page = (await owner.get("/v1/candidates", params={"tag": cand_id})).json()
    assert page["total"] == 2
    assert {row["id"]: row["applications"] for row in page["items"]} == {
        cand_id: 2,
        unattached: 0,
    }
    assert (await sara.post(f"/v1/candidates/{cand_id}/reparse")).status_code == 404


async def test_history_stays_anonymous_until_personal_reveal(
    stack: Stack, factory: Factory
) -> None:
    _, ids = await seed_inbox(stack, factory)
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        application = await session.get(Application, ids[0])
        assert application is not None
        candidate = await session.get(Candidate, application.candidate_id)
        assert candidate is not None
        candidate.profile = {"experience": [{"company": "Private employer"}]}
        candidate.field_sources = {"profile.experience": {"source": "parsed"}}
    sara = await stack.as_user("sara")
    path = f"/v1/applications/{ids[0]}"
    hidden = (await sara.get(path)).json()["candidate"]
    assert hidden["anonymized"]
    assert "experience" not in hidden["profile"]
    assert "profile.experience" not in hidden["field_sources"]
    result = await sara.post(path + "/reveal-identity", json={"reason": "Schedule an interview"})
    assert result.status_code == 200
    revealed = (await sara.get(path)).json()["candidate"]
    assert not revealed["anonymized"]
    assert revealed["profile"]["experience"][0]["company"] == "Private employer"
    assert revealed["field_sources"]["profile.experience"]["source"] == "parsed"
    owner = await stack.as_user("negar")
    assert "experience" not in (await owner.get(path)).json()["candidate"]["profile"]


async def test_agent_directory_and_inbox_match_visible_pages(
    stack: Stack, factory: Factory
) -> None:
    job, _ = await seed_inbox(stack, factory)
    person = await stack.as_user("sara")
    agent = await _agent(stack)
    colleague = await _agent(stack, "reza")
    for tool, path in (
        ("search_applications", "/v1/applications"),
        ("search_candidates", "/v1/candidates"),
    ):
        for query, expected in (("ارش ميرزايي", 25), ("Public", 113)):
            filters = {"q": query, "tag": job}
            ids: set[str] = set()
            while True:
                user_page = (await person.get(path, params={**filters, "limit": 20})).json()
                page = await agent.call(tool, **filters)
                assert page["total"] == user_page["total"] == expected
                rows = [row["id"] for row in page["items"]]
                assert rows == [row["id"] for row in user_page["items"]]
                assert rows
                assert not ids.intersection(rows)
                ids.update(rows)
                if not page.get("next_cursor"):
                    break
                assert page["next_cursor"] == user_page["next_cursor"]
                filters["cursor"] = page["next_cursor"]
            assert len(ids) == expected
        assert (await agent.call(tool, q="Quiet review", tag=job))["total"] == 0
        excluded = await colleague.call(tool, q="Public", tag=job)
        if tool == "search_candidates":
            assert excluded["error"]["status"] == 403
            assert "items" not in excluded
        else:
            assert excluded["total"] == 0
