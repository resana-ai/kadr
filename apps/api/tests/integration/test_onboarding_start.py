import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select

from kadr_api.db import tenant_session
from kadr_api.models import Activity, Application, Offer
from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_intake.settings import IntakeSettings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
TOPIC = "pazira.new_hire"


async def hired(stack: Stack, factory: Factory, start: str, *, consent: bool = True) -> str:
    job = await factory.open_job()
    sara = await stack.as_user("sara")
    response = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "New teammate", "email": "joined@example.org"},
    )
    assert response.status_code == 201, response.text
    app_id = str(response.json()["application_id"])
    await stack.settle()
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        app = await session.get_one(Application, app_id)
        app.status = "hired"
        app.start_date = start
        app.hired_at = datetime.now(UTC)
        session.add(
            Offer(
                id=new_id("ofr"),
                tenant_id=stack.org,
                application_id=app.id,
                job_id=app.job_id,
                status="accepted",
                compensation_enc=b"",
                start_date=start,
                employment_type="permanent",
                expires_at=datetime.now(UTC) + timedelta(days=3),
                created_by=stack.uid("sara"),
                doc_hash="a" * 64,
                acceptance={"onboarding_consent": consent},
            )
        )
    return app_id


def revision(org: str, app_id: str, subject: str, version: int = 3) -> CloudEvent:
    return CloudEvent(
        id=new_id("evt"),
        specversion="1.0",
        source="https://pazira.resana.ai",
        type="pazira.new_hire.rescheduled",
        subject=subject,
        tenantid=org,
        time=datetime.now(UTC),
        data={
            "tenant_id": org,
            "new_hire_id": subject,
            "source_ref": {"product": "kadr", "ref_id": app_id},
            "version": version,
            "previous_start_date": "2027-02-01",
            "start_date": "2027-02-08",
        },
    )


async def assert_dates(stack: Stack, app_id: str, original: str, expected: str, count: int) -> None:
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        app = await session.get_one(Application, app_id)
        offer = await session.scalar(select(Offer).where(Offer.application_id == app_id))
        assert app.start_date == expected
        assert offer
        assert offer.start_date == original
        assert offer.doc_hash == "a" * 64
        changes = (
            await session.scalars(
                select(Activity).where(
                    Activity.application_id == app.id,
                    Activity.kind == "pazira.new_hire.rescheduled",
                )
            )
        ).all()
        assert len(changes) == count


async def test_date_requires_trusted_source_consent_and_version(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial = "2027-02-01"
    app_id = await hired(stack, factory, initial)
    intake = stack.workers["intake"]
    monkeypatch.setattr(intake, "shared_sources", IntakeSettings().shared_sources)
    hire = new_id("evt").replace("evt_", "nh_")
    event = revision(stack.org, app_id, hire)
    invalid = [
        {"source": "https://somewhere.invalid"},
        {"subject": new_id("evt")},
        {"tenantid": "org_elsewhere"},
        {"tenantid": "org_elsewhere", "data": {**event.data, "tenant_id": "org_elsewhere"}},
        {"data": {**event.data, "start_date": "not-a-date"}},
        {"data": {**event.data, "source_ref": {"product": "other", "ref_id": app_id}}},
        {"data": {**event.data, "previous_start_date": "2027-01-01"}},
    ]
    for update in invalid:
        await intake(TOPIC, event.model_copy(update=update))
    await assert_dates(stack, app_id, initial, initial, 0)
    await asyncio.gather(intake(TOPIC, event), intake(TOPIC, event))
    await assert_dates(stack, app_id, initial, "2027-02-08", 1)
    for subject, version in ((hire, 2), (hire, 3), (new_id("evt").replace("evt_", "nh_"), 4)):
        replay = revision(stack.org, app_id, subject, version)
        replay.data.update(previous_start_date="2027-02-08", start_date="2027-02-15")
        await intake(TOPIC, replay)
    await assert_dates(stack, app_id, initial, "2027-02-08", 1)
    update = revision(stack.org, app_id, hire, 4)
    update.data.update(previous_start_date="2027-02-08", start_date="2027-02-15")
    await intake(TOPIC, update)
    await assert_dates(stack, app_id, initial, "2027-02-15", 2)
    sara = await stack.as_user("sara")
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["start_date"] == "2027-02-15"


async def test_no_consent_no_replan(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial = "2027-02-01"
    app_id = await hired(stack, factory, initial, consent=False)
    intake = stack.workers["intake"]
    monkeypatch.setattr(intake, "shared_sources", IntakeSettings().shared_sources)
    await intake(TOPIC, revision(stack.org, app_id, new_id("evt").replace("evt_", "nh_")))
    await assert_dates(stack, app_id, initial, initial, 0)
