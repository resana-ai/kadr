import asyncio
import json
from typing import Any

import asyncpg
import httpx
import pytest
from aiokafka.errors import MessageSizeTooLargeError
from alembic import command
from alembic.config import Config
from api_harness import API_ROOT, Stack
from sqlalchemy import select, text
from test_relay import Bus, Core, event, store

from kadr_api.db import system_session
from kadr_api.metrics import refresh_backlog
from kadr_api.models import AuditEvent, Outbox
from kadr_api.relay import ANSWERS, answers_once, forward_audit_once, keep, relay_once
from kadr_common.bus import AGAIN, DEAD, Consumer
from kadr_common.delivery import core_says
from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_common.internal import InternalApiError
from kadr_common.platform import PlatformClient

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
SEND_AGAIN = "UPDATE kadr_api.outbox SET refused = NULL, published_at = NULL WHERE id = :id"


async def mark(stack: Stack, row_id: str) -> tuple[str | None, bool]:
    async with system_session(stack.app.state.sessionmaker) as session:
        row = await session.get_one(Outbox, row_id)
        return row.refused, row.published_at is None


async def run(stack: Stack, statement: str, **values: Any) -> None:
    async with system_session(stack.app.state.sessionmaker) as session:
        await session.execute(text(statement), values)


async def number(stack: Stack, name: str) -> float:
    await refresh_backlog(stack.app.state.sessionmaker)
    page = (await stack.client.get("/metrics")).text
    return float(page.split(f"\n{name} ")[1].split()[0])


async def clean(stack: Stack) -> None:
    await run(stack, "UPDATE kadr_api.outbox SET refused = NULL, published_at = now()")
    await run(stack, "UPDATE kadr_api.audit_events SET refused = NULL, forwarded_at = now()")


async def test_what_is_set_aside_is_found_counted_and_sent_again(stack: Stack) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    row = event("kadr.thing", "b", b"huge")
    row_id = row.id
    await store(stack)
    await clean(stack)
    await store(stack, row)
    bus.wrong = {"huge": MessageSizeTooLargeError("over")}
    await relay_once(db, bus)
    assert await mark(stack, row_id) == ("entry", False)
    assert await number(stack, 'kadr_outbox_refused{kind="entry"}') == 1
    bus.wrong = {}
    await run(stack, SEND_AGAIN, id=row_id)
    await relay_once(db, bus)
    assert "huge" in bus.sent
    assert await mark(stack, row_id) == (None, False)
    assert await number(stack, 'kadr_outbox_refused{kind="entry"}') == 0


async def test_a_refused_entry_about_a_deletion_rings_as_one(stack: Stack) -> None:
    db, core = stack.app.state.sessionmaker, Core()
    core.org_status = {"org_gone": 403}
    entry = AuditEvent(
        id=new_id("evt"),
        tenant_id="org_gone",
        actor_type="user",
        actor_id="usr_1",
        action="candidate.deleted",
        subject="cand_1",
        meta={},
    )
    await store(stack)
    await clean(stack)
    await store(stack, entry)
    async with core.client() as platform:
        await forward_audit_once(db, platform)
    async with system_session(db) as session:
        marks = await session.scalars(
            select(AuditEvent.refused).where(AuditEvent.tenant_id == "org_gone")
        )
        assert "deletion" in marks.all()
    assert await number(stack, 'kadr_outbox_refused{kind="deletion"}') == 1
    await clean(stack)


async def test_an_answer_about_a_persons_data_stays_open_until_core_takes_it(stack: Stack) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    status = 403
    taken: list[str] = []

    def core(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        if status < 300:
            taken.append(request.url.path.split("/")[-2])
        return httpx.Response(status, json={"code": "CORE_ORG_NOT_INSTALLED"})

    row = event(ANSWERS, "dsr_1", json.dumps({"status": "completed", "summary": {}}).encode(), "")
    row_id = row.id
    await store(stack, row)
    client = PlatformClient(
        "http://core/platform/v1",
        client_id="kadr",
        client_secret="test",
        token_url="http://core/oauth/token",
        transport=httpx.MockTransport(core),
    )
    async with client as platform:
        for _ in range(2):
            await answers_once(db, platform, bus)
            assert await mark(stack, row_id) == ("deletion", True)
        status = 202
        await answers_once(db, platform, bus)
    assert taken == ["dsr_1"]
    assert await mark(stack, row_id) == (None, False)


async def test_what_a_worker_could_not_handle_is_kept_and_goes_back_to_that_worker(
    stack: Stack,
) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    await store(stack)
    await clean(stack)
    letters: list[tuple[str, str, bytes]] = []
    done: list[tuple[str, str]] = []
    broken = True

    class Letters:
        async def publish(self, topic: str, key: str, payload: bytes) -> None:
            letters.append((topic, key, payload))

    async def handler(topic: str, got: CloudEvent) -> None:
        if broken:
            raise RuntimeError("a fault of our own")
        done.append((topic, str(got.subject)))

    def worker(*topics: str) -> Consumer:
        made = Consumer.__new__(Consumer)
        made._topics = frozenset(topics)
        made._handler = handler
        made._dlq = Letters()
        made._max_attempts = 1
        made._stopping = asyncio.Event()
        return made

    async with Core().client() as platform:
        for topic, kind, subject in (
            ("core.dsr", "core.dsr.requested", "dsr_9"),
            ("core.job", "core.job.closed", "job_9"),
        ):
            made = CloudEvent(source="core", type=kind, subject=subject, data={})
            assert await worker(topic)._dispatch(topic, made.to_bytes(), b"k")
            sent_to, origin, payload = letters.pop()
            assert (sent_to, origin) == (DEAD, topic)
            first = await keep(db, origin, payload)
            assert first == ("deletion" if topic == "core.dsr" else "entry")
            assert await keep(db, origin, payload) == first
        async with system_session(db) as session:
            rows = {
                row.key: (row.id, row.refused, row.published_at is None)
                for row in (await session.scalars(select(Outbox).where(Outbox.topic == AGAIN)))
            }
        assert rows["core.dsr"][1:] == ("deletion", True)
        assert rows["core.job"][1:] == ("entry", False)
        await relay_once(db, bus)
        assert bus.sent == []
        await answers_once(db, platform, bus)
        assert len(bus.sent) == 1
        assert await mark(stack, rows["core.dsr"][0]) == ("deletion", False)
        await run(stack, SEND_AGAIN, id=rows["core.job"][0])
        await relay_once(db, bus)
        assert len(bus.sent) == 2
    broken = False
    for payload, key in zip(bus.sent, (b"core.dsr", b"core.job"), strict=True):
        assert await worker("kadr.application")._dispatch(AGAIN, payload.encode(), key)
        assert await worker("core.dsr", "core.job")._dispatch(AGAIN, payload.encode(), key)
    assert done == [("core.dsr", "dsr_9"), ("core.job", "job_9")]
    await clean(stack)


def test_an_api_that_is_away_is_not_a_fault_of_the_event() -> None:
    assert core_says(httpx.ConnectError("refused")) == "away"
    assert core_says(InternalApiError(503, {})) == "away"
    assert core_says(InternalApiError(500, {})) == "record"


async def test_rows_that_waited_in_the_version_before_are_sent_once(
    stack: Stack, database: dict[str, str]
) -> None:
    db, bus = stack.app.state.sessionmaker, Bus()
    await store(stack)
    await clean(stack)
    owner = await asyncpg.connect(database["owner"].replace("+asyncpg", ""))

    async def move(step: Any, target: str) -> None:
        cfg = Config(str(API_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
        cfg.set_main_option("sqlalchemy.url", database["owner"])
        await asyncio.to_thread(step, cfg, target)

    async def add(name: str, topic: str) -> None:
        await owner.execute(
            "INSERT INTO kadr_api.outbox (id, tenant_id, topic, key, payload) "
            "VALUES ($1, 'org_x', $2, $1, convert_to($1::varchar, 'UTF8'))",
            name,
            topic,
        )

    names = [f"evt_{letter}_{new_id('evt')[-6:]}" for letter in "abc"]
    try:
        await move(command.downgrade, "0010")
        await add(names[0], "kadr.thing")
        await add(names[1], "kadr.thing")
        await move(command.upgrade, "head")
        await relay_once(db, bus)
        await relay_once(db, bus)
        await add(names[2], AGAIN)
        await move(command.downgrade, "0010")
        await move(command.upgrade, "head")
        await relay_once(db, bus)
    finally:
        await move(command.upgrade, "head")
        await owner.close()
    assert [name for name in bus.sent if name in names] == names[:2]
    assert await mark(stack, names[2]) == (None, False)
