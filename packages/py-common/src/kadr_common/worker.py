import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any, Protocol, Self

import structlog
import uvicorn
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from kadr_common.bus import (
    AGAIN,
    DEAD,
    Consumer,
    KafkaPublisher,
    Publisher,
    ensure_topics,
    install_signal_handlers,
)
from kadr_common.db import create_sessionmaker
from kadr_common.delivery import core_says
from kadr_common.events import CloudEvent
from kadr_common.inbox import PROCESSED_EVENTS_DDL, claim
from kadr_common.internal import InternalClient
from kadr_common.platform import PlatformClient
from kadr_common.secrets import in_production, weak_database, weak_secret
from kadr_common.telemetry import setup_logging, setup_tracing

log = structlog.get_logger(__name__)

Loop = Callable[[], Coroutine[Any, Any, None]]

EVENTS = Counter(
    "kadr_worker_events_total", "Events handled by a worker", ["worker", "type", "outcome"]
)
LATENCY = Histogram("kadr_worker_event_seconds", "Event handling time", ["worker", "type"])


class WorkerSettings(BaseSettings):
    env: str = "dev"
    kafka_bootstrap: str = "localhost:9092"
    api_url: str = "http://localhost:8000"
    platform_api_url: str = "http://localhost:8080/platform/v1"
    platform_token_url: str = "http://localhost:8080/oauth/token"
    client_id: str = "kadr-worker"
    client_secret: SecretStr = SecretStr("dev-secret")
    database_url: str | None = None
    db_pool_size: int = Field(default=4, ge=1, le=100)
    db_max_overflow: int = Field(default=5, ge=0, le=100)
    port: int = 8001
    log_level: str = "INFO"
    log_json: bool = True
    otel_endpoint: str | None = None
    max_attempts: int = 5

    @model_validator(mode="after")
    def refuse_unsafe_production(self) -> Self:
        if not in_production(self.env):
            return self
        if weak_secret(self.client_secret.get_secret_value()):
            raise ValueError("client_secret is missing, short or a development value")
        if not self.database_url:
            raise ValueError("database_url is required in production")
        if weak_database(self.database_url):
            raise ValueError("database_url has a development password")
        return self


class Dedupe(Protocol):
    async def seen(self, consumer: str, event_id: str) -> bool: ...

    async def mark(self, consumer: str, event_id: str) -> None: ...


@dataclass
class MemoryDedupe:
    done: set[tuple[str, str]] = field(default_factory=set)

    async def seen(self, consumer: str, event_id: str) -> bool:
        return (consumer, event_id) in self.done

    async def mark(self, consumer: str, event_id: str) -> None:
        self.done.add((consumer, event_id))


class PgDedupe:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], schema: str) -> None:
        self._sessionmaker = sessionmaker
        self._schema = schema

    async def setup(self) -> None:
        async with self._sessionmaker() as session, session.begin():
            await session.execute(text(f"CREATE SCHEMA IF NOT EXISTS {self._schema}"))
            await session.execute(text(PROCESSED_EVENTS_DDL.format(schema=self._schema)))

    async def seen(self, consumer: str, event_id: str) -> bool:
        async with self._sessionmaker() as session:
            row = await session.execute(
                text(
                    f"SELECT 1 FROM {self._schema}.processed_events WHERE consumer = :c AND event_id = :e"
                ),
                {"c": consumer, "e": event_id},
            )
            return row.first() is not None

    async def mark(self, consumer: str, event_id: str) -> None:
        async with self._sessionmaker() as session, session.begin():
            await claim(session, self._schema, consumer, event_id)


Handler = Callable[[str, CloudEvent], Awaitable[None]]


def deduplicated(worker: str, dedupe: Dedupe, handler: Handler) -> Handler:
    async def wrapped(topic: str, event: CloudEvent) -> None:
        if await dedupe.seen(worker, event.id):
            EVENTS.labels(worker, event.type, "duplicate").inc()
            return
        started = time.perf_counter()
        try:
            await handler(topic, event)
        except Exception:
            EVENTS.labels(worker, event.type, "error").inc()
            raise
        LATENCY.labels(worker, event.type).observe(time.perf_counter() - started)
        EVENTS.labels(worker, event.type, "ok").inc()
        await dedupe.mark(worker, event.id)

    return wrapped


@dataclass
class Runtime:
    name: str
    settings: WorkerSettings
    platform: PlatformClient
    internal: InternalClient
    publisher: Publisher
    dedupe: Dedupe
    engine: AsyncEngine | None = None
    sessionmaker: async_sessionmaker[AsyncSession] | None = None
    ready: bool = False
    tasks: list[asyncio.Task[Any]] = field(default_factory=list)


def health_app(runtime: Runtime) -> Starlette:
    async def livez(_: Request) -> Response:
        return JSONResponse({"status": "ok"})

    async def readyz(_: Request) -> Response:
        return JSONResponse(
            {"status": "ok" if runtime.ready else "starting"},
            status_code=200 if runtime.ready else 503,
        )

    async def metrics(_: Request) -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return Starlette(
        routes=[Route("/livez", livez), Route("/readyz", readyz), Route("/metrics", metrics)]
    )


class _Server(uvicorn.Server):
    def install_signal_handlers(self) -> None:
        return None


Setup = Callable[[Runtime], Awaitable[tuple[list[str], Handler, list[Loop]]]]


async def run_worker(name: str, schema: str, settings: WorkerSettings, setup: Setup) -> None:
    setup_logging(name, settings.log_level, json=settings.log_json)
    setup_tracing(name, settings.otel_endpoint)
    platform = PlatformClient(
        settings.platform_api_url,
        client_id=settings.client_id,
        client_secret=settings.client_secret.get_secret_value(),
        token_url=settings.platform_token_url,
    )
    internal = InternalClient(settings.api_url, platform)
    publisher = KafkaPublisher(settings.kafka_bootstrap, name)
    dedupe: Dedupe = MemoryDedupe()
    engine = None
    sessionmaker = None
    if settings.database_url:
        engine, sessionmaker = create_sessionmaker(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        pg = PgDedupe(sessionmaker, schema)
        await pg.setup()
        dedupe = pg
    runtime = Runtime(name, settings, platform, internal, publisher, dedupe, engine, sessionmaker)
    server = _Server(
        uvicorn.Config(health_app(runtime), host="0.0.0.0", port=settings.port, log_level="warning")
    )
    server_task = asyncio.create_task(server.serve())
    stop = asyncio.Event()
    install_signal_handlers(stop.set)
    try:
        await publisher.start()
        topics, handler, loops = await setup(runtime)
        await ensure_topics(settings.kafka_bootstrap, [*topics, DEAD, AGAIN])
        consumer = Consumer(
            bootstrap=settings.kafka_bootstrap,
            group_id=name,
            topics=[*topics, AGAIN],
            handler=deduplicated(name, dedupe, handler),
            dlq=publisher,
            max_attempts=settings.max_attempts,
        )
        runtime.tasks.append(asyncio.create_task(consumer.run()))
        runtime.tasks.extend(asyncio.create_task(loop()) for loop in loops)
        runtime.ready = True
        log.info("worker.started", worker=name, topics=topics)
        await stop.wait()
        consumer.stop()
    finally:
        runtime.ready = False
        for task in runtime.tasks:
            task.cancel()
        await asyncio.gather(*runtime.tasks, return_exceptions=True)
        with contextlib.suppress(Exception):
            await publisher.stop()
        await internal.__aexit__()
        await platform.aclose()
        if engine is not None:
            await engine.dispose()
        server.should_exit = True
        await server_task
        log.info("worker.stopped", worker=name)


async def every(
    seconds: float, fn: Callable[[], Awaitable[Any]], *, name: str, startup_delay: float = 2.0
) -> None:
    started = False
    while True:
        pause = seconds
        try:
            await fn()
            started = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not started and core_says(exc) == "away":
                log.warning("worker.startup_retry", task=name)
                pause = min(startup_delay, seconds)
            else:
                log.exception("worker.periodic_failed", task=name)
        await asyncio.sleep(pause)


async def until_ok(fn: Callable[[], Awaitable[Any]], *, name: str, delay: float = 2.0) -> None:
    while True:
        try:
            await fn()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("worker.startup_retry", task=name)
            await asyncio.sleep(delay)
        else:
            return
