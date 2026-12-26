import asyncio
import os
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select

from kadr_api.db import tenant_session
from kadr_api.models import Application, Candidate
from kadr_api.settings import get_settings
from kadr_common.bus import Consumer, KafkaPublisher, ensure_topics
from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_common.shared_events import SHARED_TOPICS, SUBJECTS, shared_activity
from kadr_intake.settings import IntakeSettings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def milestone(
    kind: str, tenant: str, application: str, subject: str, stamp: datetime, **fields: Any
) -> CloudEvent:
    product = kind.split(".")[0]
    if kind == "vaght.booking.created":
        fields.setdefault("source", "link")
    return CloudEvent(
        specversion="1.0",
        type=kind,
        id=new_id("evt"),
        source=f"https://{product}.resana.ai",
        tenantid=tenant,
        subject=subject,
        time=stamp,
        data={
            "tenant_id": tenant,
            SUBJECTS[product][0]: subject,
            "external_ref": f"kadr:{application}",
            **fields,
        },
    )


async def deliver(stack: Stack, events: list[CloudEvent]) -> None:
    bootstrap = os.environ.get("KADR_TEST_SHARED_KAFKA")
    if not bootstrap:
        for event in events:
            await stack.app.state.bus.publish(
                event.type.rsplit(".", 1)[0], str(event.subject), event.to_bytes()
            )
        await stack.settle()
        return
    await ensure_topics(bootstrap, SHARED_TOPICS)
    publisher = KafkaPublisher(bootstrap, "kadr-shared-test")
    await publisher.start()
    try:
        for event in events:
            await publisher.publish(
                event.type.rsplit(".", 1)[0], str(event.subject), event.to_bytes()
            )
    finally:
        await publisher.stop()
    done = asyncio.Event()
    remaining = [event.id for event in events]

    async def receive(topic: str, event: CloudEvent) -> None:
        if event.id in remaining:
            await stack.workers["intake"](topic, event)
            remaining.remove(event.id)
            if not remaining:
                done.set()

    consumer = Consumer(
        bootstrap=bootstrap, group_id=new_id("evt"), topics=SHARED_TOPICS, handler=receive
    )
    task = asyncio.create_task(consumer.run())
    try:
        async with asyncio.timeout(45):
            await done.wait()
    finally:
        consumer.stop()
        await task


async def test_shared_milestones(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "sohbat_web_url", "https://sohbat.example.test")
    monkeypatch.setattr(get_settings(), "tavan_web_url", "https://tavan.example.test")
    sources = IntakeSettings().shared_sources
    monkeypatch.setattr(stack.workers["intake"], "shared_sources", sources)
    products = {"kadr", *SUBJECTS}

    async def installed(org_id: str) -> set[str]:
        return products

    monkeypatch.setattr(stack.app.state.platform, "installed_products", installed)
    job = await factory.open_job()
    sara = await stack.as_user("sara")

    async def apply(email: str) -> str:
        response = await sara.post(
            f"/v1/jobs/{job['id']}/applications",
            json={"name": "Shared Applicant", "email": email},
        )
        assert response.status_code == 201, response.text
        return str(response.json()["application_id"])

    app = await apply("shared-one@example.org")
    other = await apply("shared-two@example.org")
    await stack.settle()
    path = f"/v1/applications/{app}"
    before = await sara.get(path)
    subject = new_id("ses")
    booking = subject.replace("ses_", "bkg_")
    attempt = subject.replace("ses_", "att_")
    stamp = datetime.now(UTC)
    later = stamp + timedelta(seconds=5)
    events = [
        milestone("vaght.booking.created", stack.org, app, booking, stamp),
        milestone("vaght.booking.no_show", stack.org, app, booking, later, party="guest"),
        milestone(
            "vaght.booking.no_show",
            stack.org,
            app,
            booking,
            later + timedelta(seconds=1),
            party="guest",
            reverted=True,
        ),
        milestone(
            "sohbat.session.completed",
            stack.org,
            app,
            subject,
            later,
            type="ai_interview",
            ended_at=stamp.isoformat(),
        ),
        milestone(
            "sohbat.report.ready",
            stack.org,
            app,
            subject,
            later,
            report_url="https://private.invalid",
        ),
        milestone(
            "tavan.attempt.completed",
            stack.org,
            app,
            attempt,
            later,
            mode="employer",
            completed_at=stamp.isoformat(),
        ),
        milestone(
            "tavan.attempt.scored",
            stack.org,
            app,
            attempt,
            later,
            mode="employer",
            revision=2,
            score=94,
        ),
    ]
    bad = [
        milestone(
            "vaght.booking.created",
            stack.other_org,
            app,
            new_id("ses").replace("ses_", "bkg_"),
            stamp,
        ),
        milestone("vaght.booking.cancelled", stack.org, other, booking, later),
        milestone(
            "sohbat.session.completed",
            stack.org,
            new_id("app"),
            subject,
            later,
            type="live",
            ended_at=stamp.isoformat(),
        ),
        milestone(
            "tavan.attempt.scored",
            stack.org,
            app,
            attempt,
            later + timedelta(seconds=2),
            mode="employer",
            revision=1,
        ),
        milestone("vaght.booking.no_show", stack.org, app, booking, stamp, party="guest"),
        milestone("vaght.booking.cancelled", stack.org, app, booking, stamp - timedelta(days=3)),
        milestone("vaght.booking.cancelled", stack.org, app, booking, stamp + timedelta(days=3)),
    ]
    await deliver(stack, events + events + bad)
    products.remove("vaght")
    disabled = milestone(
        "vaght.booking.completed", stack.org, app, booking, later + timedelta(seconds=5)
    )
    await stack.workers["intake"]("vaght.booking", disabled)
    seen = (await sara.get(f"{path}/activity")).json()["items"]
    rows = [row for row in seen if row["actor"]["id"] in SUBJECTS]
    assert sorted(row["kind"] for row in rows) == sorted(
        [events[0].type, "vaght.booking.guest_absent", "vaght.booking.guest_corrected"]
        + [e.type for e in events[3:]]
    )
    for row in rows:
        if row["kind"].endswith(".completed"):
            assert datetime.fromisoformat(row["at"]) == stamp
        assert row["meta"] == ({"revision": 2} if row["kind"].endswith(".scored") else {})
    assert "private.invalid" not in str(rows)
    current = (await sara.get(f"{path}/activity?limit=1")).json()["shared"]
    latest = {entry["product"]: entry for entry in current}
    assert len(current) == 3
    assert latest["vaght"]["kind"] == "vaght.booking.guest_corrected"
    assert latest["tavan"]["revision"] == 2
    assert "private.invalid" not in str(current)
    for product, external_id, section in (
        ("tavan", attempt, "attempts"),
        ("sohbat", subject, "sessions"),
    ):
        row_id = latest[product]["id"]
        assert latest[product]["review"]
        route = f"{path}/shared/{row_id}/review"
        response = await sara.get(route, headers={"Accept-Language": "en"})
        assert response.status_code == 200, response.text
        assert "no-store" in response.headers["cache-control"]
        assert (
            response.json()["destination"]
            == f"https://{product}.example.test/en/org/{section}/{external_id}?kadr_application={app}"
        )
        assert (await sara.get(route.replace(app, other))).status_code == 404
        products.remove(product)
        assert (await sara.get(route)).status_code == 404
        products.add(product)
    assert (await sara.get(f"{path}/shared/{latest['vaght']['id']}/review")).status_code == 404
    route = f"{path}/shared/{latest['tavan']['id']}/review"
    viewer = await stack.as_user("amir")
    agent = await stack.as_user("sara", actor="agent")
    assert (await viewer.get(route)).status_code in {403, 404}
    assert (await agent.get(route)).status_code in {403, 404}
    for origin in (
        None,
        "http://tavan.example.test",
        "https://user@tavan.example.test",
        "https://tavan.example.test/something",
    ):
        monkeypatch.setattr(get_settings(), "tavan_web_url", origin)
        assert (await sara.get(route)).status_code == 404
    monkeypatch.setattr(get_settings(), "tavan_web_url", "https://tavan.example.test")
    after = await sara.get(path)
    assert after.headers["etag"] == before.headers["etag"]
    assert after.json()["status"] == before.json()["status"]
    other_rows = (await sara.get(f"/v1/applications/{other}/activity")).json()["items"]
    assert not any(row["actor"]["id"] in SUBJECTS for row in other_rows)
    notice = shared_activity("vaght.booking", events[0], sources)
    assert notice is not None
    publisher = await stack.as_service("kadr-publisher")
    denied = await publisher.post(
        "/internal/v1/shared-activity", json=notice.model_dump(mode="json")
    )
    assert denied.status_code == 403
    user_attempt = await sara.post(
        "/internal/v1/shared-activity", json=notice.model_dump(mode="json")
    )
    assert user_attempt.status_code == 403


async def test_guest_identity_and_rescheduled_booking_lineage(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    intake = stack.workers["intake"]
    monkeypatch.setattr(intake, "shared_sources", IntakeSettings().shared_sources)

    async def installed(org_id: str) -> set[str]:
        return {"kadr", "vaght"}

    monkeypatch.setattr(stack.app.state.platform, "installed_products", installed)
    job = await factory.open_job()
    sara = await stack.as_user("sara")
    created = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Guest Candidate", "email": "guest-only@example.org"},
    )
    assert created.status_code == 201
    app = created.json()["application_id"]
    account = new_id("usr")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        candidate = await session.scalar(
            select(Candidate)
            .join(Application, Application.candidate_id == Candidate.id)
            .where(Application.id == app)
        )
        assert candidate
        candidate.resana_user_id = account

    def booking() -> str:
        return new_id("app").replace("app_", "bkg_")

    async def send(action: str, subject: str, **fields: Any) -> None:
        event = milestone(
            f"vaght.booking.{action}", stack.org, app, subject, datetime.now(UTC), **fields
        )
        await intake("vaght.booking", event)

    rejected = booking()
    await send("created", rejected, source="mcp", guest_resana_user_id=new_id("usr"))
    await send("completed", rejected)
    await send("no_show", rejected, party="guest")
    await send("rescheduled", booking(), previous_booking_id=rejected)
    await send("created", booking(), source="mcp")
    await send("created", booking(), source="page")
    first, second = booking(), booking()
    await send("created", first, source="mcp", guest_resana_user_id=account)
    await send("rescheduled", second, previous_booking_id=first)
    await send("completed", second)
    result = await sara.get(f"/v1/applications/{app}/activity")
    seen = [item for item in result.json()["items"] if item["kind"].startswith("vaght.")]
    assert [(item["kind"], item["ref"]) for item in seen] == [
        ("vaght.booking.completed", second),
        ("vaght.booking.rescheduled", second),
        ("vaght.booking.created", first),
    ]
    assert account not in str(seen)


async def test_invitation_history_is_attributed_and_idempotent(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    intake = stack.workers["intake"]
    monkeypatch.setattr(intake, "shared_sources", IntakeSettings().shared_sources)
    products = {"kadr", "sohbat", "tavan"}

    async def installed(org_id: str) -> set[str]:
        return products

    monkeypatch.setattr(stack.app.state.platform, "installed_products", installed)
    job = await factory.open_job()
    sara = await stack.as_user("sara")
    applications: list[str] = []
    for name in ("one", "two"):
        created = await sara.post(
            f"/v1/jobs/{job['id']}/applications",
            json={"name": "Invite Candidate", "email": f"invitation-{name}@example.org"},
        )
        assert created.status_code == 201
        applications.append(created.json()["application_id"])
    app, other = applications
    before = await sara.get(f"/v1/applications/{app}")
    now = datetime.now(UTC)
    expected: list[str] = []
    for product, prefix, parent_key, parent_prefix in (
        ("sohbat", "sinv", "interview_id", "int"),
        ("tavan", "inv", "assessment_id", "asm"),
    ):
        parent = new_id("int").replace("int_", parent_prefix + "_")
        invitation = new_id("inv").replace("inv_", prefix + "_")
        topic = f"{product}.invitation"
        started = now + timedelta(seconds=1)

        def update(
            application: str,
            status: str,
            at: datetime,
            topic: str = topic,
            invitation: str = invitation,
            product: str = product,
            parent_key: str = parent_key,
            parent: str = parent,
        ) -> CloudEvent:
            return CloudEvent(
                specversion="1.0",
                type=f"{topic}.status_changed",
                id=new_id("evt"),
                source=f"https://{product}.resana.ai",
                tenantid=stack.org,
                subject=invitation,
                time=at + timedelta(seconds=1),
                data={
                    "tenant_id": stack.org,
                    "invitation_id": invitation,
                    parent_key: parent,
                    "external_ref": f"kadr:{application}",
                    "status": status,
                    "changed_at": at.isoformat(),
                    "contact": "private@example.org",
                },
            )

        first = update(app, "started", started)
        await asyncio.gather(intake(topic, first), intake(topic, first))
        await intake(topic, update(app, "opened", now))
        await intake(topic, update(app, "started", started + timedelta(seconds=1)))
        await intake(topic, update(other, "withdrawn", started))
        products.remove(product)
        await intake(topic, update(app, "expired", started))
        products.add(product)
        expected.extend([f"{topic}.opened", f"{topic}.started"])

    def shared(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [item for item in items if item["actor"]["id"] in SUBJECTS]

    rows = shared((await sara.get(f"/v1/applications/{app}/activity")).json()["items"])
    assert sorted(row["kind"] for row in rows) == sorted(expected)
    for row in rows:
        assert row["meta"] == {}
        assert datetime.fromisoformat(row["at"]) == (
            now if row["kind"].endswith(".opened") else now + timedelta(seconds=1)
        )
    assert "private@example.org" not in str(rows)
    assert not shared((await sara.get(f"/v1/applications/{other}/activity")).json()["items"])
    after = await sara.get(f"/v1/applications/{app}")
    assert before.headers["etag"] == after.headers["etag"]
    assert before.json()["status"] == after.json()["status"]
