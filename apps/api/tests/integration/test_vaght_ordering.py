import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack, User
from sqlalchemy import select, update

from kadr_api.context import tenant_ctx
from kadr_api.db import tenant_session
from kadr_api.models import Application, Candidate
from kadr_api.models.system import PendingVaghtUpdate
from kadr_api.services import shared_activity
from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_common.shared_events import shared_activity as project
from kadr_intake.settings import IntakeSettings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

TOPIC = "vaght.booking"


def booking() -> str:
    return new_id("app").replace("app_", "bkg_")


@dataclass
class Journey:
    stack: Stack
    recruiter: User
    application: str
    other: str
    candidate: str
    account: str
    enabled: set[str]
    start: datetime

    def event(
        self,
        kind: str,
        ref: str,
        second: int,
        *,
        app: str | None = None,
        tenant: str | None = None,
        **fields: Any,
    ) -> CloudEvent:
        if kind == "created":
            fields.setdefault("source", "link")
        org = tenant or self.stack.org
        return CloudEvent(
            specversion="1.0",
            type=f"{TOPIC}.{kind}",
            id=new_id("evt"),
            source=IntakeSettings().shared_sources["vaght"],
            tenantid=org,
            subject=ref,
            time=self.start + timedelta(seconds=second),
            data={
                "tenant_id": org,
                "booking_id": ref,
                "external_ref": f"kadr:{app or self.application}",
                **fields,
            },
        )

    async def deliver(self, *events: CloudEvent) -> None:
        for event in events:
            await replace(self.stack.workers["intake"])(TOPIC, event)

    async def waiting(self, org: str | None = None) -> list[PendingVaghtUpdate]:
        async with tenant_session(self.stack.app.state.sessionmaker, org or self.stack.org) as db:
            return list(
                await db.scalars(
                    select(PendingVaghtUpdate).where(
                        PendingVaghtUpdate.application_id.in_([self.application, self.other])
                    )
                )
            )

    async def seen(self, app: str | None = None) -> list[tuple[str, str, int]]:
        result = await self.recruiter.get(f"/v1/applications/{app or self.application}/activity")
        return sorted(
            (
                item["kind"].removeprefix(TOPIC + "."),
                item["ref"],
                int((datetime.fromisoformat(item["at"]) - self.start).total_seconds()),
            )
            for item in result.json()["items"]
            if item["actor"]["id"] == "vaght"
        )


@pytest.fixture
async def journey(stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch) -> Journey:
    enabled = {"kadr", "vaght"}

    async def installed(org: str) -> set[str]:
        return enabled

    monkeypatch.setattr(stack.app.state.platform, "installed_products", installed)
    monkeypatch.setattr(stack.workers["intake"], "shared_sources", IntakeSettings().shared_sources)
    job = await factory.open_job()
    recruiter = await stack.as_user("sara")

    async def apply(name: str) -> str:
        res = await recruiter.post(
            f"/v1/jobs/{job['id']}/applications",
            json={"name": name, "email": f"order-{name}-{job['id'][-10:]}@example.org"},
        )
        assert res.status_code == 201
        return str(res.json()["application_id"])

    app, other = await apply("Alpha"), await apply("Bravo")
    await stack.settle()
    account = new_id("usr")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        application = await db.get(Application, app)
        assert application
        candidate = await db.get(Candidate, application.candidate_id)
        assert candidate
        candidate.resana_user_id = account
    return Journey(stack, recruiter, app, other, candidate.id, account, enabled, datetime.now(UTC))


async def test_reverse_chain_duplicate_and_guest_confirmation(journey: Journey) -> None:
    j = journey
    a, b, c = booking(), booking(), booking()
    first = j.event("created", a, 0, source="mcp", guest_resana_user_id=j.account)
    move = j.event("rescheduled", b, 1, previous_booking_id=a)
    again = j.event("rescheduled", c, 2, previous_booking_id=b)
    cancel = j.event("cancelled", c, 3, note="private input must not be stored")
    await asyncio.gather(j.deliver(cancel), j.deliver(cancel))
    await j.deliver(again, move, again)
    pending = await j.waiting()
    assert len(pending) == 3
    assert "private input" not in str([vars(row) for row in pending])
    assert not await j.waiting(j.stack.other_org)
    assert not await j.seen()
    await j.deliver(first)
    expected = sorted(
        [("created", a, 0), ("rescheduled", b, 1), ("rescheduled", c, 2), ("cancelled", c, 3)]
    )
    assert await j.seen() == expected
    assert not await j.waiting()
    await j.deliver(move, first, cancel, again, j.event("cancelled", c, 7))
    assert await j.seen() == expected
    assert not await j.seen(j.other)


async def test_correction_waits_for_its_own_party_and_booking(journey: Journey) -> None:
    j = journey
    a = booking()
    host = j.event("no_show", a, 9, party="host", reverted=True)
    correction = j.event("no_show", a, 4, party="guest", reverted=True)
    absence = j.event("no_show", a, 3, party="guest")
    await j.deliver(host, correction, absence, correction)
    assert not await j.seen()
    await j.deliver(j.event("created", a, 1))
    assert await j.seen() == [("created", a, 1), ("guest_absent", a, 3), ("guest_corrected", a, 4)]
    assert [row.event_id for row in await j.waiting()] == [host.id]
    await j.deliver(j.event("no_show", a, 8, party="host"), host)
    assert ("host_corrected", a, 9) in await j.seen()
    assert ("host_absent", a, 8) in await j.seen()
    assert not await j.waiting()
    await j.deliver(j.event("no_show", a, 12, party="host", reverted=True))
    assert ("host_corrected", a, 12) not in await j.seen()
    await j.deliver(j.event("no_show", a, 11, party="host"))
    assert ("host_corrected", a, 12) in await j.seen()
    assert not await j.waiting()


async def test_no_binding_for_wrong_tenant_guest_or_application(journey: Journey) -> None:
    j = journey
    a, b = booking(), booking()
    await j.deliver(j.event("cancelled", a, 6, tenant=j.stack.other_org))
    assert not await j.waiting(j.stack.other_org)
    assert not await j.waiting()
    await j.deliver(j.event("completed", b, 4), j.event("rescheduled", b, 3, previous_booking_id=a))
    await j.deliver(
        j.event("created", a, 1, source="mcp", guest_resana_user_id=new_id("usr")),
        j.event("created", a, 1, source="mcp"),
        j.event("created", a, 1, tenant=j.stack.other_org),
    )
    assert len(await j.waiting()) == 2
    assert not await j.seen()
    await j.deliver(j.event("created", a, 1, app=j.other))
    await j.deliver(j.event("created", a, 1), j.event("rescheduled", b, 5, previous_booking_id=a))
    assert not await j.seen()
    assert await j.seen(j.other) == [("created", a, 1)]


async def test_installed_access_and_chronology_rechecked(journey: Journey) -> None:
    j = journey
    a, b = booking(), booking()
    await j.deliver(j.event("cancelled", a, 1))
    first = j.event("created", a, 4)
    j.enabled.remove("vaght")
    await j.deliver(first, j.event("completed", b, 5))
    assert not await j.seen()
    assert len(await j.waiting()) == 1
    j.enabled.add("vaght")
    await j.deliver(first, j.event("created", b, 4))
    assert not await j.waiting()
    assert await j.seen() == sorted([("created", a, 4), ("created", b, 4)])
    await j.deliver(j.event("rescheduled", b, 6, previous_booking_id=a))
    assert len(await j.seen()) == 2


async def test_rollback_preserves_waiting_rows_and_releases_receipt(journey: Journey) -> None:
    j = journey
    a = booking()
    first = j.event("created", a, 1)
    await j.deliver(j.event("cancelled", a, 2))
    notice = project(TOPIC, first, IntakeSettings().shared_sources)
    assert notice

    async def fail_after_drain() -> None:
        async with tenant_session(j.stack.app.state.sessionmaker, j.stack.org) as db:
            ctx = await tenant_ctx(None, db, j.stack.org, j.stack.app.state.platform)
            assert await shared_activity.record(ctx, notice)
            await db.flush()
            raise RuntimeError("injected failure")

    with pytest.raises(RuntimeError, match="injected failure"):
        await fail_after_drain()
    assert not await j.seen()
    assert len(await j.waiting()) == 1
    await j.deliver(first)
    assert await j.seen() == [("cancelled", a, 2), ("created", a, 1)]
    assert not await j.waiting()


async def test_expiry_purge_and_erasure(journey: Journey) -> None:
    j = journey
    a = booking()
    await j.deliver(j.event("completed", a, 2))
    async with tenant_session(j.stack.app.state.sessionmaker, j.stack.org) as db:
        await db.execute(
            update(PendingVaghtUpdate)
            .where(PendingVaghtUpdate.application_id == j.application)
            .values(expires_at=j.start)
        )
    await j.deliver(j.event("created", a, 1))
    assert await j.seen() == [("created", a, 1)]
    assert not await j.waiting()
    await j.deliver(j.event("cancelled", booking(), 5))
    assert len(await j.waiting()) == 1
    assert await j.stack.run_job("purge", j.start + timedelta(days=8)) >= 1
    assert not await j.waiting()
    await j.deliver(j.event("completed", booking(), 6))
    assert len(await j.waiting()) == 1
    owner = await j.stack.as_user("negar")
    assert (await owner.delete(f"/v1/candidates/{j.candidate}")).status_code == 200
    assert not await j.waiting()


async def test_concurrent_reordering_cannot_strand_a_child(journey: Journey) -> None:
    j = journey
    a, b = booking(), booking()
    events = [
        j.event("completed", b, 3),
        j.event("rescheduled", b, 2, previous_booking_id=a),
        j.event("created", a, 1),
    ]
    await asyncio.gather(*(j.deliver(event) for event in events + events))
    assert await j.seen() == [("completed", b, 3), ("created", a, 1), ("rescheduled", b, 2)]
    assert not await j.waiting()


async def test_old_updates_cannot_follow_an_application_to_a_different_candidate(
    journey: Journey,
) -> None:
    j = journey
    subject = booking()
    cancelled = j.event("cancelled", subject, 3)
    await j.deliver(cancelled)
    assert len(await j.waiting()) == 1
    async with tenant_session(j.stack.app.state.sessionmaker, j.stack.org) as db:
        app = await db.get(Application, j.application)
        assert app
        replacement = Candidate(id=new_id("cand"), tenant_id=j.stack.org, name="Replacement")
        db.add(replacement)
        app.candidate_id = replacement.id
    await j.deliver(j.event("created", subject, 1), cancelled)
    assert await j.seen() == [("created", subject, 1)]
    assert not await j.waiting()


async def test_inactive_application_suppresses_recovery(journey: Journey) -> None:
    j = journey
    subject = booking()
    await j.deliver(j.event("completed", subject, 4))
    async with tenant_session(j.stack.app.state.sessionmaker, j.stack.org) as db:
        app = await db.get(Application, j.application)
        assert app
        app.status = "withdrawn"
    await j.deliver(j.event("created", subject, 1), j.event("cancelled", subject, 6))
    assert not await j.seen()
    assert len(await j.waiting()) == 1


async def test_waiting_move_never_claims_another_applications_subject(journey: Journey) -> None:
    j = journey
    original, moved = booking(), booking()
    await j.deliver(j.event("rescheduled", moved, 4, previous_booking_id=original))
    await j.deliver(j.event("created", moved, 2, app=j.other))
    await j.deliver(j.event("created", original, 1), j.event("completed", moved, 5))
    assert await j.seen() == [("created", original, 1)]
    assert await j.seen(j.other) == [("created", moved, 2)]
    assert not await j.waiting()
