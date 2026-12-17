import asyncio
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
from typing import Any

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from kadr_api.api.internal import router as internal_router
from kadr_api.api.v1 import (
    agent_requests,
    applications,
    candidates,
    customize,
    ecosystem,
    hiring_help,
    interviews,
    jobs,
    me,
    messages,
    offers,
    org_tools,
    public,
    publications,
    review,
)
from kadr_api.api.v1 import settings as settings_router
from kadr_api.api.v1.ops import router as ops_router
from kadr_api.careers_cache import KadrSession
from kadr_api.domain.notifications import topic_of
from kadr_api.domain.permissions import Role
from kadr_api.errors import ProblemError, install_problem_handlers
from kadr_api.health import router as health_router
from kadr_api.jobs.core import Scheduler
from kadr_api.mcp import build_mcp_app
from kadr_api.mcp import server as mcp_server
from kadr_api.mcp.once import Keep, MemoryKeep, RedisKeep
from kadr_api.metrics import MetricsMiddleware, refresh_backlog
from kadr_api.middleware import RateLimiter, install_middleware
from kadr_api.platform_client import build_platform
from kadr_api.registration import register
from kadr_api.relay import Relay, keep
from kadr_api.security import AGENT_SCOPES, MembershipCache
from kadr_api.services.broadcast import Broadcaster
from kadr_api.settings import Settings, get_settings
from kadr_common.body_limit import BodyLimit
from kadr_common.bus import DeadLetters, InMemoryBus, KafkaPublisher, Publisher, ensure_topics
from kadr_common.db import create_sessionmaker
from kadr_common.delivery import core_says
from kadr_common.events import CORE_TOPICS, INTERNAL_TOPICS, PUBLIC_EVENTS, CloudEvent
from kadr_common.platform import PlatformClient, PlatformError
from kadr_common.telemetry import setup_logging, setup_tracing
from kadr_common.worker import every, until_ok

log = structlog.get_logger(__name__)

VERSION = "0.1.0"


def membership_resolver(platform: PlatformClient, cache: MembershipCache) -> Any:
    pending: dict[str, asyncio.Task[dict[str, tuple[str, str]]]] = {}

    async def fetch(org_id: str) -> dict[str, tuple[str, str]]:
        try:
            rows = await platform.org_members(org_id)
        except PlatformError as exc:
            said = core_says(exc)
            log.warning("membership_unreadable", org=org_id, status=exc.status, says=said)
            if said == "refused":
                return {}
            raise ProblemError(503, "platform-unavailable") from exc
        members = {m.user_id: (m.role, m.name) for m in rows}
        cache.put(org_id, members)
        return members

    async def resolve(org_id: str, user_id: str) -> tuple[Role | None, str]:
        task = pending.get(org_id)
        if task is None or task.done():
            task = asyncio.create_task(fetch(org_id))
            pending[org_id] = task
        try:
            members = await asyncio.shield(task)
        finally:
            if task.done() and pending.get(org_id) is task:
                pending.pop(org_id, None)
        hit = members.get(user_id)
        if hit is None:
            return None, ""
        try:
            return Role(hit[0]), hit[1]
        except ValueError:
            return None, hit[1]

    return resolve


def _call_memory(settings: Settings, stack: AsyncExitStack) -> Keep:
    if not settings.redis_url:
        return MemoryKeep()
    redis = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    stack.push_async_callback(redis.aclose)
    return RedisKeep(redis)


async def _publisher(settings: Settings, stack: AsyncExitStack) -> Publisher:
    if settings.bus == "memory":
        return InMemoryBus()
    topics = (
        [t for t, _ in PUBLIC_EVENTS.values()]
        + list(INTERNAL_TOPICS.values())
        + [f"{t}" for t in CORE_TOPICS.values()]
    )
    for attempt in range(30):
        try:
            await ensure_topics(settings.kafka_bootstrap, sorted(set(topics)))
            break
        except Exception:
            log.warning("kafka.not_ready", attempt=attempt)
            await asyncio.sleep(1)
    producer = KafkaPublisher(settings.kafka_bootstrap, "kadr-api")
    await producer.start()
    stack.push_async_callback(producer.stop)
    return producer


class NotificationRouter:
    def __init__(self, publisher: Publisher, platform: PlatformClient, base_url: str) -> None:
        self._publisher = publisher
        self._platform = platform
        self._base_url = base_url.rstrip("/")

    async def publish(self, topic: str, key: str, payload: bytes) -> None:
        if topic == "kadr-int.notifications":
            event = CloudEvent.from_bytes(payload)
            data = event.data
            link = data.get("link")
            await self._platform.notify(
                event.tenantid or "",
                user_ids=list(data["user_ids"]),
                kind=str(data["kind"]),
                topic=topic_of(str(data["kind"])),
                title=data["title"],
                body=data.get("body") or "",
                link=f"{self._base_url}{link}"
                if isinstance(link, str) and link.startswith("/")
                else link,
                idempotency_key=event.id,
                **({"interview": data["interview"]} if data.get("interview") else {}),
            )
            return
        await self._publisher.publish(topic, key, payload)


class McpAddress:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._app({**scope, "root_path": "", "path": "/"}, receive, send)


class McpAuthGate:
    def __init__(self, app: ASGIApp, metadata_url: str) -> None:
        self._app = app
        self._metadata_url = metadata_url

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            if not headers.get(b"authorization", b"").lower().startswith(b"bearer "):
                response = JSONResponse(
                    {
                        "error": "unauthorized",
                        "error_description": "sign in with Resana to use Kadr",
                    },
                    status_code=401,
                    headers={
                        "WWW-Authenticate": f'Bearer resource_metadata="{self._metadata_url}"'
                    },
                )
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)


def protected_resource(settings: Settings) -> dict[str, Any]:
    base = settings.api_public_url.rstrip("/")
    return {
        "resource": f"{base}/mcp",
        "resource_name": "Kadr",
        "authorization_servers": [settings.oidc_issuer.rstrip("/")],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["openid", "profile", "email", "offline_access", *AGENT_SCOPES],
        "resource_documentation": f"{base}/docs",
    }


class KadrAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        if self.openapi_schema:
            return self.openapi_schema
        schema = get_openapi(
            title=self.title, version=self.version, summary=self.summary, routes=self.routes
        )
        schema["servers"] = [{"url": "https://kadr.resana.ai/api"}]
        schema["components"].setdefault("securitySchemes", {})["resana"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
        schema["security"] = [{"resana": []}]
        self.openapi_schema = schema
        return schema


def create_app(
    settings: Settings | None = None, *, platform: PlatformClient | None = None
) -> FastAPI:
    settings = settings or get_settings()
    setup_logging("kadr-api", settings.log_level, json=settings.log_json)
    setup_tracing("kadr-api", settings.otel_endpoint)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            engine, sessionmaker = create_sessionmaker(
                settings.database_url,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                session_class=KadrSession,
            )
            stack.push_async_callback(engine.dispose)
            client = platform or build_platform(settings)
            if platform is None:
                stack.push_async_callback(client.aclose)
            cache = MembershipCache()
            app.state.settings = settings
            app.state.sessionmaker = sessionmaker
            app.state.platform = client
            app.state.membership_cache = cache
            app.state.membership = membership_resolver(client, cache)
            broadcaster = Broadcaster(settings.redis_url)
            app.state.broadcaster = broadcaster
            stack.push_async_callback(broadcaster.aclose)
            app.state.ratelimiter = RateLimiter(settings.redis_url)
            app.state.calls = _call_memory(settings, stack)
            app.state.known_orgs = set()
            publisher = await _publisher(settings, stack)
            app.state.bus = publisher
            app.state.outbox_publisher = NotificationRouter(
                publisher, client, settings.public_base_url
            )
            relay = Relay(sessionmaker, app.state.outbox_publisher, client)
            app.state.relay = relay
            tasks: list[asyncio.Task[None]] = [asyncio.create_task(broadcaster.listen())]
            if settings.register_with_platform:
                tasks.append(
                    asyncio.create_task(
                        until_ok(lambda: register(client, settings), name="platform_registration")
                    )
                )
            if settings.embedded_relay:
                tasks.append(asyncio.create_task(relay.run()))
                if settings.bus != "memory":
                    letters = DeadLetters(
                        settings.kafka_bootstrap, "kadr-api-letters", partial(keep, sessionmaker)
                    )
                    tasks.append(asyncio.create_task(until_ok(letters.run, name="dead_letters")))
            tasks.append(
                asyncio.create_task(
                    every(30, lambda: refresh_backlog(sessionmaker), name="backlog_metrics")
                )
            )
            if settings.env in ("dev", "e2e"):
                scheduler = Scheduler(sessionmaker, client)
                app.state.scheduler = scheduler
                tasks.append(asyncio.create_task(scheduler.run()))
            async with app.state.mcp_manager.run():
                try:
                    yield
                finally:
                    relay.stop()
                    if hasattr(app.state, "scheduler"):
                        app.state.scheduler.stop()
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)

    app = KadrAPI(
        title="Kadr API",
        version=VERSION,
        summary="ATS for hiring teams — part of Resana AI",
        root_path=settings.root_path,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    install_problem_handlers(app)
    install_middleware(app)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(BodyLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "ETag",
            "Location",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
            "Retry-After",
        ],
    )
    app.include_router(health_router)
    for module in (
        me,
        jobs,
        publications,
        applications,
        review,
        messages,
        candidates,
        interviews,
        offers,
        settings_router,
        agent_requests,
        customize,
        hiring_help,
        org_tools,
        ecosystem,
    ):
        app.include_router(module.router)
    app.include_router(public.router)
    app.include_router(ops_router)
    app.include_router(internal_router)

    @app.get("/.well-known/oauth-protected-resource", include_in_schema=False)
    @app.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
    async def resource_metadata() -> dict[str, Any]:
        return protected_resource(settings)

    metadata_url = f"{settings.api_public_url.rstrip('/')}/.well-known/oauth-protected-resource/mcp"
    mcp_app = McpAuthGate(build_mcp_app(app), metadata_url)
    for path in ("/mcp", "/mcp/"):
        app.router.routes.append(Route(path, endpoint=McpAddress(mcp_app)))
    app.state.mcp_manager = mcp_server.session_manager

    return app


app = create_app()
