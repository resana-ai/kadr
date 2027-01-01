from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack

from kadr_api.db import tenant_session
from kadr_api.models import Application, Candidate, Interview, Job, Scorecard
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def applicant(org: str, job: str, stage: str, at: datetime) -> tuple[Candidate, Application]:
    candidate = Candidate(id=new_id("cand"), tenant_id=org, name="Applicant")
    application = Application(
        id=new_id("app"),
        tenant_id=org,
        candidate_id=candidate.id,
        job_id=job,
        stage_id=stage,
        source_type="careers",
        applied_at=at,
        stage_entered_at=at,
        last_activity_at=at,
    )
    return candidate, application


async def test_hire_date_and_application_cohorts(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Research planner")
    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    stage = {row["category"]: row["id"] for row in stages}
    end = datetime.now(UTC)
    start = end - timedelta(days=7)
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        posting = await session.get(Job, job["id"])
        assert posting is not None
        posting.published_at = start - timedelta(days=450)
        for days, hours, hired in (
            (420, 36, start),
            (30, 48, start - timedelta(seconds=1)),
            (0, 2, None),
        ):
            submitted = start - timedelta(days=days)
            candidate, app = applicant(stack.org, job["id"], stage["applied"], submitted)
            app.first_reviewed_at = submitted + timedelta(hours=hours)
            if hired:
                app.status = "hired"
                app.hired_at = hired
                app.stage_id = stage["hired"]
                app.stage_entered_at = hired
                app.last_activity_at = hired
            session.add_all([candidate, app])

    period = {"from": start.isoformat(), "to": end.isoformat()}
    query = {"job_id": job["id"], **period}
    response = await sara.get("/v1/reports/time-to-hire", params=query)
    assert response.status_code == 200, response.text
    speed = response.json()
    assert speed["hires"] == 1
    assert speed["time_to_hire_median_days"] == 420
    assert speed["time_to_fill_median_days"] == 450
    jobs = (await sara.get("/v1/reports/jobs", params=period)).json()["items"]
    row = next(item for item in jobs if item["job_id"] == job["id"])
    assert row["applications"] == 1
    assert speed["time_to_first_review_median_hours"] == row["first_review_median_hours"] == 2

    funnel = (await sara.get("/v1/reports/funnel", params=query)).json()["funnel"]
    assert funnel[0]["count"] == 1
    assert funnel[1]["conversion"] == 0
    assert funnel[2]["conversion"] is None


async def test_only_due_scorecards_contribute_to_on_time_rate(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Interview coordinator")
    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    stage = next(row["id"] for row in stages if row["category"] == "interview")
    now = datetime.now(UTC)
    reviewer = stack.uid("sara")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        candidate, app = applicant(stack.org, job["id"], stage, now - timedelta(days=14))
        session.add_all([candidate, app])
        for status, days, delay in (
            ("completed", 6, 24),
            ("completed", 4, 25),
            ("cancelled", 2, -1),
            ("scheduled", 0, -1),
        ):
            end = now - timedelta(days=days) + timedelta(minutes=30)
            interview = Interview(
                id=new_id("int"),
                tenant_id=stack.org,
                application_id=app.id,
                job_id=job["id"],
                kind="online",
                starts_at=end - timedelta(hours=1),
                ends_at=end,
                interviewers=[reviewer],
                status=status,
                created_by=reviewer,
            )
            session.add(interview)
            session.add(
                Scorecard(
                    id=new_id("sc"),
                    tenant_id=stack.org,
                    interview_id=interview.id,
                    application_id=app.id,
                    interviewer_id=reviewer,
                    recommendation="yes",
                    submitted_at=end + timedelta(hours=delay),
                )
            )

    response = await sara.get("/v1/reports/team-activity", params={"job_id": job["id"]})
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["scorecards_expected"] == 2
    assert report["scorecards_submitted"] == 4
    assert report["scorecards_on_time_rate"] == 0.5
