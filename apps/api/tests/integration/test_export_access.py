import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import delete

from kadr_api.db import tenant_session
from kadr_api.models import (
    Application,
    Candidate,
    CandidateContact,
    ExportJob,
    HiringTeamMember,
    Interview,
)
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def export_fixture(stack: Stack, factory: Factory) -> tuple[str, str, str]:
    job = await factory.open_job(title="Export permissions")
    user = await stack.as_user("sara")
    stages = (await user.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    hidden = next(s for s in stages if s["category"] == "screen" and s["anonymous"])
    visible = next(s for s in stages if s["category"] == "interview" and not s["anonymous"])
    now = datetime.now(UTC)
    app, candidate = new_id("app"), new_id("cand")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        session.add(Candidate(id=candidate, tenant_id=stack.org, name="Private applicant"))
        session.add(
            CandidateContact(
                id=new_id("ot"),
                tenant_id=stack.org,
                candidate_id=candidate,
                kind="email",
                value_normalized=app + "@example.test",
            )
        )
        session.add(
            Application(
                id=app,
                job_id=job["id"],
                candidate_id=candidate,
                tenant_id=stack.org,
                stage_id=hidden["id"],
                anon_number=14,
                applied_at=now,
                stage_entered_at=now,
                source_type="transfer",
                last_activity_at=now,
            )
        )
    return job["id"], app, visible["id"]


async def test_csv_honors_personal_reveal_and_revocation(stack: Stack, factory: Factory) -> None:
    job, app, _ = await export_fixture(stack, factory)
    recruiter = await stack.as_user("sara")
    body = {"filters": {"job_id": job, "application_ids": [app]}}

    async def read(user: str) -> tuple[str, dict[str, str]]:
        client = await stack.as_user(user)
        made = await client.post("/v1/exports", json=body)
        assert made.status_code == 201
        url = made.json()["download_url"]
        response = await client.get(url)
        assert response.status_code == 200
        (row,) = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        assert row["application_id"] == app
        return url, row

    _, hidden = await read("sara")
    assert hidden["candidate"]
    assert hidden["candidate"] != "Private applicant"
    assert not hidden["email"]
    assert not hidden["phone"]
    revealed = await recruiter.post(
        f"/v1/applications/{app}/reveal-identity",
        json={"reason": "Schedule an interview with this person"},
    )
    assert revealed.status_code == 200
    url, known = await read("sara")
    assert known["candidate"] == "Private applicant"
    assert known["email"] == app + "@example.test"
    _, other = await read("negar")
    assert not other["email"]
    assert other["candidate"] != "Private applicant"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        row = await session.get(Application, app)
        assert row is not None
        row.revealed_to = []
    assert (await recruiter.get(url)).status_code == 404
    assert (await recruiter.get(url.removesuffix("/download"))).status_code == 404


async def test_csv_removal_cannot_be_bypassed_with_an_interview(
    stack: Stack, factory: Factory
) -> None:
    job, app, visible = await export_fixture(stack, factory)
    recruiter = await stack.as_user("sara")
    body = {"filters": {"application_ids": [app]}}
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        row = await session.get(Application, app)
        assert row is not None
        row.stage_id = visible
    made = await recruiter.post("/v1/exports", json=body)
    assert made.status_code == 201
    assert made.json()["row_count"] == 1
    url = made.json()["download_url"]
    assert (await recruiter.get(url)).status_code == 200
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        await session.execute(
            delete(HiringTeamMember).where(
                HiringTeamMember.user_id == stack.uid("sara"),
                HiringTeamMember.job_id == job,
            )
        )
        session.add(
            Interview(
                id=new_id("int"),
                application_id=app,
                tenant_id=stack.org,
                job_id=job,
                interviewers=[stack.uid("sara")],
                kind="phone",
                status="proposed",
                created_by=stack.uid("negar"),
            )
        )
    assert (await recruiter.get(url)).status_code == 404
    filtered = await recruiter.post("/v1/exports", json=body)
    assert filtered.status_code == 201
    assert filtered.json()["row_count"] == 0


async def test_export_access_requires_current_authority(stack: Stack, factory: Factory) -> None:
    job, _, _ = await export_fixture(stack, factory)
    reporter = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    agent = await stack.as_user("sara", actor="agent")
    dsr, archive = new_id("exp"), new_id("exp")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        for key, kind, by in (
            (dsr, "candidate_data", "dsr"),
            (archive, "org_archive", stack.uid("sara")),
        ):
            session.add(
                ExportJob(
                    id=key,
                    tenant_id=stack.org,
                    kind=kind,
                    filters={},
                    requested_by=by,
                    status="completed",
                    row_count=1,
                    content=b"[]",
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                )
            )
    for suffix in ("", "/download"):
        assert (await reporter.get(f"/v1/exports/{dsr}{suffix}")).status_code == 404
        assert (await reporter.get(f"/v1/exports/{archive}{suffix}")).status_code == 404
        assert (await owner.get(f"/v1/exports/{dsr}{suffix}")).status_code == 200
    assert (await agent.post("/v1/exports", json={"filters": {"job_id": job}})).status_code == 403
    owner_agent = await stack.as_user("negar", actor="agent")
    assert (await owner_agent.post("/v1/privacy/org-export")).status_code == 403
    assert (await owner_agent.get(f"/v1/exports/{dsr}/download")).status_code == 404


async def test_export_filters_do_not_expand_empty_selections(
    stack: Stack, factory: Factory
) -> None:
    job, _, _ = await export_fixture(stack, factory)
    user = await stack.as_user("sara")
    for filters in (
        {"application_ids": []},
        {"application_ids": "invalid"},
        {"application_ids": [None]},
        {"job_id": ""},
        {"job_id": job, "unsupported": True},
    ):
        assert (await user.post("/v1/exports", json={"filters": filters})).status_code == 422


async def test_bulk_export_returns_only_requested_authorized_csv(
    stack: Stack, factory: Factory
) -> None:
    _, app, _ = await export_fixture(stack, factory)
    user = await stack.as_user("sara")
    agent = await stack.as_user("sara", actor="agent")
    missing = new_id("app")
    body = {"action": "export", "application_ids": [app, missing]}
    assert (await agent.post("/v1/applications/bulk", json=body)).status_code == 403
    made = await user.post("/v1/applications/bulk", json=body)
    assert made.status_code == 200
    result = made.json()
    assert result["succeeded"] == 1
    assert result["failed"] == 1
    assert result["results"][1]["application_id"] == missing
    assert result["results"][1]["ok"] is False
    url = result["download_url"]
    repeat = await user.get("/v1/bulk-operations/" + result["id"])
    assert repeat.status_code == 200
    assert repeat.json()["download_url"] == url
    response = await user.get(url)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    (record,) = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert record["application_id"] == app
    assert not record["email"]
    assert record["candidate"] != "Private applicant"
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        await session.execute(delete(Application).where(Application.id == app))
    assert (await user.get(url)).status_code == 404
    assert (await user.get("/v1/bulk-operations/" + result["id"])).status_code == 404
