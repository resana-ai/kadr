import json
from typing import Any

import httpx
import pytest
from aiokafka.errors import (
    KafkaConnectionError,
    KafkaTimeoutError,
    MessageSizeTooLargeError,
    PolicyViolationError,
)
from api_harness import Stack
from sqlalchemy import select, update

from kadr_api.context import NOTIFICATIONS_TOPIC
from kadr_api.db import system_session
from kadr_api.main import NotificationRouter
from kadr_api.models import AuditEvent, Outbox
from kadr_api.relay import forward_audit_once, record_hires_once, relay_once, report_usage_once
from kadr_api.services import usage
from kadr_api.services.hire_records import HIRES_TOPIC
from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_common.platform import PlatformClient

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


class Bus:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.wrong: dict[str, Exception] = {}

    async def publish(self, topic: str, key: str, payload: bytes) -> None:
        wrong = self.wrong.get(payload.decode()) or self.wrong.get("all")
        if wrong is not None:
            raise wrong
        self.sent.append(payload.decode())


class Core:
    def __init__(self) -> None:
        self.down: int | Exception | None = None
        self.sign_in = 200
        self.org_status: dict[str, int] = {}
        self.taken: list[tuple[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(self.sign_in, json={"access_token": "t", "expires_in": 300})
        if isinstance(self.down, Exception):
            raise self.down
        org = request.headers["X-Resana-Org"]
        status = self.down or self.org_status.get(org, 202)
        if status == 202:
            self.taken.append((org, request.headers["Idempotency-Key"]))
        code = {403: "CORE_ORG_NOT_INSTALLED"}.get(status, "")
        return httpx.Response(status, json={"code": code})

    def client(self) -> PlatformClient:
        return PlatformClient(
            "http://core/platform/v1",
            client_id="kadr",
            client_secret="test",
            token_url="http://core/oauth/token",
            transport=httpx.MockTransport(self),
        )


async def store(stack: Stack, *rows: Any) -> None:
    await stack.settle()
    async with system_session(stack.app.state.sessionmaker) as session:
        session.add_all(rows)


async def waiting(stack: Stack, model: Any) -> list[str]:
    mark = model.forwarded_at if model is AuditEvent else model.published_at
    async with system_session(stack.app.state.sessionmaker) as session:
        return list((await session.scalars(select(model.id).where(mark.is_(None)))).all())


def event(topic: str, key: str, payload: bytes, org: str = "org_here") -> Outbox:
    return Outbox(id=new_id("evt"), tenant_id=org, topic=topic, key=key, payload=payload)


async def test_an_event_that_fails_alone_holds_up_only_its_own_record(stack: Stack) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    names = [("a1", "a"), ("huge", "b"), ("b2", "b"), ("c1", "c"), ("c2", "c"), ("d1", "d")]
    await store(stack, *(event("kadr.thing", key, name.encode()) for name, key in names))
    bus.wrong = {"huge": MessageSizeTooLargeError("over"), "c1": PolicyViolationError()}
    while await relay_once(db, bus, batch=2):
        pass
    assert bus.sent == ["a1", "b2", "d1"]
    bus.wrong = {}
    assert await relay_once(db, bus) == 2
    assert bus.sent == ["a1", "b2", "d1", "c1", "c2"]


async def test_nothing_is_lost_or_sent_twice_while_kafka_is_away(stack: Stack) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    await store(stack, *(event("kadr.thing", n[0], n.encode()) for n in ("a1", "a2", "b1")))
    bus.wrong = {"a2": KafkaTimeoutError()}
    assert await relay_once(db, bus) == 1
    bus.wrong = {"all": KafkaConnectionError()}
    assert await relay_once(db, bus) == 0
    assert len(await waiting(stack, Outbox)) == 2
    bus.wrong = {}
    assert await relay_once(db, bus) == 2
    assert bus.sent == ["a1", "a2", "b1"]


async def test_audit_entries_wait_for_core_and_a_refused_one_blocks_nobody(stack: Stack) -> None:
    db, core = stack.app.state.sessionmaker, Core()
    orgs = ["org_gone", "org_none", "org_odd", "org_failing", "org_here", "org_failing"]
    entries = [
        AuditEvent(
            id=new_id("evt"),
            tenant_id=org,
            actor_type="user",
            actor_id="usr_1",
            action="job.closed",
            subject="job_1",
            meta={},
        )
        for org in orgs
    ]
    ids = [entry.id for entry in entries]
    await store(stack, *entries)
    async with core.client() as platform:
        for outage in (httpx.ReadTimeout("slow"), 502, 503):
            core.down = outage
            assert await forward_audit_once(db, platform) == 0
        assert sorted(await waiting(stack, AuditEvent)) == sorted(ids)
        core.down = None
    async with core.client() as platform:
        core.sign_in = 400
        assert await forward_audit_once(db, platform) == 0
        core.sign_in = 200
        core.org_status = {"org_gone": 403, "org_none": 404, "org_odd": 422, "org_failing": 500}
        while await forward_audit_once(db, platform, batch=1):
            pass
        assert len(await waiting(stack, AuditEvent)) == 2
        assert core.taken == [("org_here", ids[4])]
        core.org_status = {}
        assert await forward_audit_once(db, platform) == 2
        assert [key for _, key in core.taken] == [ids[4], ids[3], ids[5]]


async def test_a_notification_core_refuses_blocks_nobody(stack: Stack) -> None:
    db, core = stack.app.state.sessionmaker, Core()

    def told(org: str) -> Outbox:
        data = {"user_ids": ["usr_1"], "kind": "hired", "title": "Hired"}
        made = CloudEvent(
            source="kadr", type=f"{NOTIFICATIONS_TOPIC}.hired", tenantid=org, data=data
        )
        return Outbox(
            id=made.id,
            tenant_id=org,
            topic=NOTIFICATIONS_TOPIC,
            key="hired",
            payload=made.to_bytes(),
        )

    broken = event(NOTIFICATIONS_TOPIC, "hired", json.dumps({"no": "event"}).encode())
    await store(stack, told("org_gone"), broken, told("org_here"))
    async with core.client() as platform:
        router = NotificationRouter(Bus(), platform, "http://kadr")
        core.down = 503
        assert await relay_once(db, router) == 0
        core.down, core.org_status = None, {"org_gone": 403}
        assert await relay_once(db, router) == 2
        assert [org for org, _ in core.taken] == ["org_here"]
        assert await waiting(stack, Outbox) == [broken.id]
    async with system_session(db) as session:
        await session.execute(
            update(Outbox).where(Outbox.id == broken.id).values(published_at=broken.created_at)
        )


async def test_one_company_without_kadr_does_not_hold_up_the_hires_of_others(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    db, core = stack.app.state.sessionmaker, Core()

    async def send(session: Any, platform: PlatformClient, made: CloudEvent) -> bool:
        await platform.audit(
            made.tenantid or "", actor={}, action="hire", subject="x", idempotency_key=made.id
        )
        return True

    monkeypatch.setattr("kadr_api.services.hire_records.send", send)
    rows = []
    for org in ("org_gone", "org_here"):
        made = CloudEvent(source="kadr", type=f"{HIRES_TOPIC}.record", tenantid=org, data={})
        rows.append(event(HIRES_TOPIC, f"app_{org}", made.to_bytes(), org))
    await store(stack, *rows)
    async with core.client() as platform:
        core.down = 503
        assert not await record_hires_once(db, platform)
        assert len(await waiting(stack, Outbox)) == 2
        core.down, core.org_status = None, {"org_gone": 403}
        assert await record_hires_once(db, platform)
        assert [org for org, _ in core.taken] == ["org_here"]
        assert await waiting(stack, Outbox) == []


async def test_a_screening_is_counted_once_even_when_core_was_away(stack: Stack) -> None:
    core, db = Core(), stack.app.state.sessionmaker
    await store(stack)
    async with core.client() as platform:
        await report_usage_once(db, platform)
        core.taken.clear()
        for _ in range(2):
            async with system_session(db) as session:
                await usage.queue(
                    session, "org_use", unit="ai_screening", quantity=1, key="screen:a:1"
                )
        core.down = 503
        assert await report_usage_once(db, platform) == 0
        assert len(await waiting(stack, Outbox)) == 1
        core.down = None
        assert await report_usage_once(db, platform) == 1
        assert await report_usage_once(db, platform) == 0
    assert core.taken == [("org_use", "screen:a:1")]


async def test_duplicate_attempt_returns_only_the_extra_reservation(stack: Stack) -> None:
    db = stack.app.state.sessionmaker
    await store(stack)
    core = Core()
    async with core.client() as platform:
        await report_usage_once(db, platform)
    for hold in ("hold_first", "hold_first", "hold_duplicate", "hold_duplicate"):
        async with system_session(db) as session:
            await usage.queue(
                session,
                "org_use",
                unit="ai_screening",
                quantity=1,
                key="screen:person:3",
                reservation_id=hold,
            )
    calls: list[str] = []

    def accept(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t"})
        assert request.headers["X-Resana-Org"] == "org_use"
        if request.method == "DELETE":
            assert request.url.path.endswith("/usage/reservations/hold_duplicate")
            calls.append("released")
        else:
            assert request.headers["Idempotency-Key"] == "screen:person:3"
            assert json.loads(request.content)["reservation_id"] == "hold_first"
            calls.append("counted")
        return httpx.Response(200, json={})

    async with PlatformClient(
        "http://core/platform/v1",
        client_id="kadr",
        client_secret="test",
        token_url="http://core/oauth/token",
        transport=httpx.MockTransport(accept),
    ) as platform:
        assert await report_usage_once(db, platform) == 2
        assert await report_usage_once(db, platform) == 0
    assert sorted(calls) == ["counted", "released"]


async def test_expired_screening_hold_needs_review_and_does_not_block_later_usage(
    stack: Stack,
) -> None:
    db, core = stack.app.state.sessionmaker, Core()
    await store(stack)
    async with core.client() as platform:
        await report_usage_once(db, platform)
        core.taken.clear()
        for number in (1, 2):
            async with system_session(db) as session:
                await usage.queue(
                    session,
                    "org_expired",
                    unit="ai_screening",
                    quantity=1,
                    key=f"screen:person:{number}",
                    reservation_id=f"hold_{number}",
                )
            core.down = 409 if number == 1 else None
            await report_usage_once(db, platform, batch=1)
    assert core.taken == [("org_expired", "screen:person:2")]
    async with system_session(db) as session:
        refused = await session.scalar(
            select(Outbox).where(Outbox.tenant_id == "org_expired", Outbox.refused == "entry")
        )
        assert refused is not None
        assert json.loads(refused.payload)["reservation_id"] == "hold_1"
