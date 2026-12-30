import asyncio
import os
import secrets
import signal
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
from aiokafka import AIOKafkaConsumer
from sqlalchemy import text

from kadr_common.bus import Consumer, KafkaPublisher, ensure_topics
from kadr_common.db import create_sessionmaker
from kadr_common.events import INTERNAL_TOPICS, CloudEvent
from kadr_common.worker import (
    MemoryDedupe,
    PgDedupe,
    Runtime,
    WorkerSettings,
    deduplicated,
    every,
    run_worker,
    until_ok,
)

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture(scope="module")
def bootstrap() -> Iterator[str]:
    if external := os.environ.get("KADR_TEST_KAFKA_BOOTSTRAP"):
        yield external
        return
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    from testcontainers.community.kafka import RedpandaContainer

    image = os.environ.get(
        "KADR_TEST_REDPANDA_IMAGE", "mirror.gcr.io/redpandadata/redpanda:v26.2.2"
    )
    with RedpandaContainer(image) as broker:
        yield broker.get_bootstrap_server()


@pytest.fixture
async def publisher(bootstrap: str) -> AsyncIterator[KafkaPublisher]:
    producer = KafkaPublisher(bootstrap, "kadr-tests")
    await producer.start()
    yield producer
    await producer.stop()


def event(kind: str = "kadr.test.happened", **data: Any) -> CloudEvent:
    return CloudEvent(source="//kadr.test", type=kind, subject="s1", tenantid="org_1", data=data)


async def dead_letters(bootstrap: str, source: str, expect: int) -> list[bytes]:
    reader = AIOKafkaConsumer(
        INTERNAL_TOPICS["dead_letters"],
        bootstrap_servers=bootstrap,
        group_id=f"reader-{secrets.token_hex(4)}",
        auto_offset_reset="earliest",
    )
    await reader.start()
    seen: list[bytes] = []
    try:
        async with asyncio.timeout(30):
            while len(seen) < expect:
                batch = await reader.getmany(timeout_ms=500)
                seen.extend(
                    r.value or b""
                    for records in batch.values()
                    for r in records
                    if r.key == source.encode()
                )
    finally:
        await reader.stop()
    return seen


async def consume_until(consumer: Consumer, done: asyncio.Event) -> None:
    task = asyncio.create_task(consumer.run())
    try:
        async with asyncio.timeout(60):
            await done.wait()
    finally:
        consumer.stop()
        await task


async def test_events_are_delivered_in_key_order(bootstrap: str, publisher: KafkaPublisher) -> None:
    topic = f"kadr.order.{secrets.token_hex(3)}"
    await ensure_topics(bootstrap, [topic])
    await ensure_topics(bootstrap, [topic])
    sent = [event(n=i) for i in range(5)]
    for item in sent:
        await publisher.publish(topic, "app_1", item.to_bytes())
    received: list[CloudEvent] = []
    done = asyncio.Event()

    async def handler(_topic: str, got: CloudEvent) -> None:
        received.append(got)
        if len(received) == len(sent):
            done.set()

    await consume_until(
        Consumer(bootstrap=bootstrap, group_id=f"g-{topic}", topics=[topic], handler=handler),
        done,
    )
    assert [e.id for e in received] == [e.id for e in sent]
    assert [e.data["n"] for e in received] == [0, 1, 2, 3, 4]


async def test_failures_and_garbage_go_to_the_dead_letter_topic(
    bootstrap: str, publisher: KafkaPublisher
) -> None:
    topic = f"kadr.fail.{secrets.token_hex(3)}"
    dead = INTERNAL_TOPICS["dead_letters"]
    await ensure_topics(bootstrap, [topic, dead])
    broken = event("kadr.test.broken")
    await publisher.publish(topic, "app_2", broken.to_bytes())
    await publisher.publish(topic, "app_2", b"not json at all")
    marker = event("kadr.test.marker")
    await publisher.publish(topic, "app_2", marker.to_bytes())
    attempts: list[str] = []
    done = asyncio.Event()

    async def handler(_topic: str, got: CloudEvent) -> None:
        if got.id == marker.id:
            done.set()
            return
        attempts.append(got.id)
        raise RuntimeError("downstream is down")

    await consume_until(
        Consumer(
            bootstrap=bootstrap,
            group_id=f"g-{topic}",
            topics=[topic],
            handler=handler,
            dlq=publisher,
            max_attempts=2,
        ),
        done,
    )
    assert attempts == [broken.id, broken.id]
    letters = await dead_letters(bootstrap, topic, 2)
    assert len(letters) == 2
    assert b"not json at all" in letters
    assert any(CloudEvent.from_bytes(p).id == broken.id for p in letters if p.startswith(b"{"))


async def exercise(store: MemoryDedupe | PgDedupe) -> None:
    calls: list[str] = []

    async def handler(_topic: str, got: CloudEvent) -> None:
        calls.append(got.id)

    async def failing(_topic: str, got: CloudEvent) -> None:
        raise ValueError(f"cannot handle {got.id}")

    wrapped = deduplicated("tests", store, handler)
    first = event()
    await wrapped("t", first)
    await wrapped("t", first)
    await wrapped("t", event())
    assert calls.count(first.id) == 1
    assert len(calls) == 2
    flaky = event()
    with pytest.raises(ValueError, match="cannot handle"):
        await deduplicated("tests", store, failing)("t", flaky)
    assert not await store.seen("tests", flaky.id)


async def test_dedupe_runs_each_event_once() -> None:
    await exercise(MemoryDedupe())
    admin = os.environ.get("KADR_TEST_PG_ADMIN")
    if not admin:
        pytest.skip("needs KADR_TEST_PG_ADMIN")
    engine, sessionmaker = create_sessionmaker(
        admin.replace("postgresql://", "postgresql+asyncpg://", 1), pool_size=2
    )
    schema = "dedupe_" + "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(8))
    try:
        store = PgDedupe(sessionmaker, schema)
        await store.setup()
        await exercise(store)
    finally:
        async with sessionmaker() as session, session.begin():
            await session.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await engine.dispose()


async def test_worker_runtime_serves_health_and_stops_on_sigterm(
    bootstrap: str, publisher: KafkaPublisher
) -> None:
    topic = f"kadr.worker.{secrets.token_hex(3)}"
    port = 18000 + secrets.randbelow(2000)
    handled = asyncio.Event()
    ticks: list[int] = []

    async def setup(runtime: Runtime) -> tuple[list[str], Any, list[Any]]:
        async def handler(_topic: str, _event: CloudEvent) -> None:
            handled.set()

        async def tick() -> None:
            ticks.append(1)

        return [topic], handler, [lambda: every(0.05, tick, name="tick")]

    settings = WorkerSettings(
        kafka_bootstrap=bootstrap, port=port, log_json=False, log_level="WARNING"
    )
    worker = asyncio.create_task(run_worker("kadr-test-worker", "kadr_test", settings, setup))
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as http:
        async with asyncio.timeout(60):
            while True:
                try:
                    if (await http.get("/readyz")).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.2)
        assert (await http.get("/livez")).json() == {"status": "ok"}
        await publisher.publish(topic, "k", event().to_bytes())
        async with asyncio.timeout(60):
            await handled.wait()
        metrics = (await http.get("/metrics")).text
        assert (
            'kadr_worker_events_total{outcome="ok",type="kadr.test.happened",worker="kadr-test-worker"}'
            in metrics
            or 'kadr_worker_events_total{worker="kadr-test-worker",type="kadr.test.happened",outcome="ok"}'
            in metrics
        )
    assert ticks
    os.kill(os.getpid(), signal.SIGTERM)
    async with asyncio.timeout(30):
        await worker


async def test_until_ok_retries_until_the_call_succeeds() -> None:
    tries: list[int] = []

    async def flaky() -> None:
        tries.append(1)
        if len(tries) < 3:
            raise ConnectionError("not yet")

    async with asyncio.timeout(10):
        await until_ok(flaky, name="flaky", delay=0.01)
    assert len(tries) == 3
