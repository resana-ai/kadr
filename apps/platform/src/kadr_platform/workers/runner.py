import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import structlog
import uvicorn
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import delete, select
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from kadr_common.bus import (
    Consumer,
    InMemoryBus,
    KafkaPublisher,
    ensure_topics,
    install_signal_handlers,
)
from kadr_platform import outbox
from kadr_platform.models import AuthCode, BrowserSession, IdempotencyRecord, OneTimeCode, Product
from kadr_platform.runtime import Runtime
from kadr_platform.services import comms, exports, files, webhooks
from kadr_platform.workers import events, inbound

log = structlog.get_logger(__name__)


async def cleanup(rt: Runtime) -> None:
    now = datetime.now(UTC)
    async with rt.sessionmaker() as session, session.begin():
        await session.execute(
            delete(OneTimeCode).where(OneTimeCode.expires_at < now - timedelta(days=1))
        )
        await session.execute(
            delete(AuthCode).where(AuthCode.expires_at < now - timedelta(hours=1))
        )
        await session.execute(
            delete(BrowserSession).where(BrowserSession.expires_at < now - timedelta(days=7))
        )
        await session.execute(
            delete(IdempotencyRecord).where(IdempotencyRecord.created_at < now - timedelta(days=2))
        )


async def _loop(
    name: str,
    fn: Callable[[], Awaitable[int]],
    stop: asyncio.Event,
    wake: asyncio.Event | None,
    idle: float,
) -> None:
    while not stop.is_set():
        try:
            moved = await fn()
        except Exception:
            log.exception("platform.loop_failed", loop=name)
            moved = 0
        if moved:
            continue
        waiter = wake if wake is not None else stop
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(waiter.wait(), timeout=idle)
        if wake is not None:
            wake.clear()


async def _listen(rt: Runtime, channels: dict[str, asyncio.Event], stop: asyncio.Event) -> None:
    dsn = rt.settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    while not stop.is_set():
        try:
            connection = await asyncpg.connect(dsn)
        except OSError, asyncpg.PostgresError:
            log.warning("platform.listen_unavailable")
            await asyncio.sleep(5)
            continue
        try:
            for channel, event in channels.items():
                await connection.add_listener(channel, lambda *_args, e=event: e.set())
            await stop.wait()
        finally:
            with contextlib.suppress(Exception):
                await connection.close()


async def product_topics(rt: Runtime) -> list[str]:
    async with rt.sessionmaker() as session:
        topics: set[str] = set()
        for product in (await session.scalars(select(Product))).all():
            topics.update(product.event_topics)
    return sorted(topics)


def health(state: dict[str, Any]) -> Starlette:
    async def livez(_: Request) -> Response:
        return JSONResponse({"status": "ok"})

    async def readyz(_: Request) -> Response:
        ready = bool(state.get("ready"))
        return JSONResponse(
            {"status": "ok" if ready else "starting", **state.get("info", {})},
            status_code=200 if ready else 503,
        )

    async def metrics(_: Request) -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return Starlette(
        routes=[Route("/livez", livez), Route("/readyz", readyz), Route("/metrics", metrics)]
    )


class _Server(uvicorn.Server):
    def install_signal_handlers(self) -> None:
        return None


TOPICS_REFRESH_SECONDS = 60


async def _consume(rt: Runtime, stop: asyncio.Event, state: dict[str, Any]) -> None:
    current: list[str] = []
    loaded = False
    subscribed: set[str] = set()
    consumer: Consumer | None = None
    task: asyncio.Task[None] | None = None

    async def handler(topic: str, event: Any) -> None:
        await events.handle(rt, topic, event)

    try:
        while not stop.is_set():
            try:
                topics = await product_topics(rt)
            except Exception:
                log.exception("platform.topics_unavailable")
                topics = current
            else:
                loaded = True
            if topics != current:
                current = topics
                state["info"]["topics"] = topics
                if rt.settings.kafka_bootstrap and topics:
                    if consumer is not None and task is not None:
                        consumer.stop()
                        await asyncio.gather(task, return_exceptions=True)
                    await ensure_topics(rt.settings.kafka_bootstrap, topics)
                    consumer = Consumer(
                        bootstrap=rt.settings.kafka_bootstrap,
                        group_id="resana-platform",
                        topics=topics,
                        handler=handler,
                        dlq=rt.publisher if isinstance(rt.publisher, KafkaPublisher) else None,
                    )
                    task = asyncio.create_task(consumer.run())
                elif isinstance(rt.publisher, InMemoryBus):
                    fresh = [t for t in topics if t not in subscribed]
                    rt.publisher.subscribe(fresh, handler)
                    subscribed.update(fresh)
                log.info("platform.consuming", topics=topics)
            state["ready"] = loaded
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=TOPICS_REFRESH_SECONDS)
    finally:
        state["ready"] = False
        if consumer is not None:
            consumer.stop()
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def run(rt: Runtime, *, port: int, inbound_smtp: bool = True) -> None:
    stop = asyncio.Event()
    install_signal_handlers(stop.set)
    state: dict[str, Any] = {"ready": False, "info": {}}
    server = _Server(uvicorn.Config(health(state), host="0.0.0.0", port=port, log_level="warning"))
    server_task = asyncio.create_task(server.serve())
    tasks: list[asyncio.Task[Any]] = []
    try:
        await rt.start()
        message_wake, webhook_wake = asyncio.Event(), asyncio.Event()
        tasks.append(
            asyncio.create_task(
                _listen(
                    rt, {"platform_messages": message_wake, "platform_webhooks": webhook_wake}, stop
                )
            )
        )
        tasks.append(asyncio.create_task(outbox.relay_forever(rt.sessionmaker, rt.publisher, stop)))
        tasks.append(
            asyncio.create_task(
                _loop("messages", lambda: comms.dispatch_due(rt), stop, message_wake, 3)
            )
        )
        tasks.append(
            asyncio.create_task(
                _loop("webhooks", lambda: webhooks.dispatch_due(rt), stop, webhook_wake, 5)
            )
        )
        tasks.append(
            asyncio.create_task(_loop("scans", lambda: files.scan_queued(rt), stop, None, 15))
        )

        tasks.append(
            asyncio.create_task(_loop("exports", lambda: exports.run_queued(rt), stop, None, 20))
        )
        tasks.append(
            asyncio.create_task(
                _loop("export_schedules", lambda: exports.fire_due(rt), stop, None, 60)
            )
        )

        async def housekeeping() -> int:
            await cleanup(rt)
            await exports.expire(rt)
            return 0

        tasks.append(asyncio.create_task(_loop("cleanup", housekeeping, stop, None, 3600)))
        if inbound_smtp:
            tasks.append(asyncio.create_task(inbound.serve(rt, stop)))
        state["info"] = {"topics": [], "inbound_smtp": inbound_smtp}
        tasks.append(asyncio.create_task(_consume(rt, stop, state)))
        log.info("platform.worker_started")
        await stop.wait()
    finally:
        state["ready"] = False
        stop.set()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await rt.stop()
        server.should_exit = True
        await server_task
