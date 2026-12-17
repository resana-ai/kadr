import hashlib
import ipaddress
import json
import math
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any, cast

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as Away
from redis.exceptions import ReadOnlyError
from redis.exceptions import TimeoutError as Slow
from sqlalchemy import delete, text
from starlette.middleware.base import BaseHTTPMiddleware

from kadr_api.context import ReceiptTransaction
from kadr_api.errors import ProblemError, problem_response
from kadr_api.job_receipts import AUTHORITY, JobReceipt
from kadr_api.models import IdempotencyKey
from kadr_api.settings import Settings, get_settings

IDEMPOTENCY_TTL = timedelta(hours=24)


class IdempotencyMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        key = request.headers.get("idempotency-key")
        if request.method != "POST" or not key or request.url.path.startswith("/mcp"):
            return await call_next(request)
        body = await request.body()
        tenant = request.headers.get("x-resana-org") or (
            "internal" if request.url.path.startswith("/internal") else "public"
        )
        auth = request.headers.get("authorization", "")
        scope_key = hashlib.sha256(f"{auth[-24:]}|{request.url.path}|{key}".encode()).hexdigest()[
            :40
        ]
        legacy_tenant, legacy_key = tenant, scope_key
        job = None
        if request.url.path == "/v1/jobs":
            try:
                job = await JobReceipt.resolve(request, key)
            except ProblemError as exc:
                return problem_response(
                    request, exc.status, exc.slug, exc.detail, exc.title, **exc.extra
                )
            tenant, scope_key = job.principal.tenant, job.key
        query = request.scope.get("query_string")
        digest = hashlib.sha256(query + b"\0" + body if query else body).hexdigest()
        sessionmaker = request.app.state.sessionmaker
        async with sessionmaker() as session, session.begin():
            lock = await session.scalar(
                text("SELECT pg_try_advisory_xact_lock(hashtextextended(:name, 0))"),
                {"name": f"kadr:http:{tenant}:{scope_key}"},
            )
            if not lock:
                return problem_response(
                    request, 409, "conflict", "the original request is still in progress"
                )
            cutoff = datetime.now(UTC) - IDEMPOTENCY_TTL
            await session.execute(
                delete(IdempotencyKey).where(
                    IdempotencyKey.tenant_id == tenant,
                    IdempotencyKey.key == scope_key,
                    IdempotencyKey.created_at < cutoff,
                )
            )
            existing = await session.get(IdempotencyKey, (tenant, scope_key))
            if existing is None and job is not None:
                existing = await job.legacy(session, legacy_tenant, legacy_key, cutoff)
            if existing is None:
                session.add(
                    IdempotencyKey(
                        tenant_id=tenant,
                        key=scope_key,
                        request_hash=digest,
                        status_code=0,
                        body=None,
                        headers={},
                    )
                )
                await session.flush()
            if existing is not None:
                if existing.request_hash != digest:
                    return problem_response(request, 422, "idempotency-key-reused", None)
                if existing.status_code == 0:
                    return problem_response(
                        request, 409, "conflict", "the original request is still in progress"
                    )
                if job is not None:
                    try:
                        await job.check_access(request, session, existing)
                    except ProblemError as exc:
                        return problem_response(
                            request, exc.status, exc.slug, exc.detail, exc.title, **exc.extra
                        )
                    if existing.key != scope_key:
                        existing.tenant_id, existing.key = tenant, scope_key
                        existing.headers = {**existing.headers, AUTHORITY: job.authority}
                headers = dict(existing.headers or {})
                headers.pop(AUTHORITY, None)
                headers["Idempotent-Replayed"] = "true"
                return JSONResponse(
                    existing.body, status_code=existing.status_code, headers=headers
                )
            receipt = ReceiptTransaction(session)
            request.state.receipt = receipt
            try:
                response = await call_next(request)
                streamed = cast("StreamingResponse", response)
                chunks = [chunk async for chunk in streamed.body_iterator]
            finally:
                del request.state.receipt
            raw = b"".join(c.encode() if isinstance(c, str) else bytes(c) for c in chunks)
            if not session.in_transaction():
                receipt.notify = None
            elif response.status_code >= 400:
                await session.execute(
                    delete(IdempotencyKey).where(
                        IdempotencyKey.tenant_id == tenant, IdempotencyKey.key == scope_key
                    )
                )
            else:
                try:
                    payload = json.loads(raw) if raw else None
                except ValueError:
                    payload = None
                kept = {
                    k: v
                    for k, v in response.headers.items()
                    if k.lower() in {"etag", "location", "content-type"}
                }
                row = await session.get(IdempotencyKey, (tenant, scope_key))
                if row is None:
                    raise RuntimeError("missing request reservation")
                row.status_code = response.status_code
                row.body = payload
                row.headers = kept if job is None else {**kept, AUTHORITY: job.authority}
        if receipt.notify:
            receipt.notify()
        return Response(
            content=raw,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )


PAUSE = 5.0
log = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class Limit:
    name: str
    limit: int
    window: int


class RateLimiter:
    def __init__(self, redis_url: str | None = None) -> None:
        self._memory: dict[str, list[float]] = defaultdict(list)
        self._once: dict[str, float] = {}
        self._again = 0.0
        self._redis: Any = None
        if redis_url:
            self._redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)

    async def _shared[T](self, call: Callable[[], Awaitable[T]]) -> T | None:
        if self._redis is None or time.monotonic() < self._again:
            return None
        try:
            return await call()
        except (Away, Slow, ReadOnlyError, OSError) as exc:
            self._again = time.monotonic() + PAUSE
            log.warning("valkey.away", error=type(exc).__name__)
            return None

    async def hit(self, limit: Limit, key: str) -> tuple[bool, int, int]:
        bucket = f"kadr:rl:{limit.name}:{key}"
        now = time.time()
        reset = math.ceil(limit.window - now % limit.window)
        window_key = f"{bucket}:{int(now // limit.window)}"

        async def counted() -> int:
            made = int(await self._redis.incr(window_key))
            if made == 1:
                await self._redis.expire(window_key, limit.window)
            return made

        count = await self._shared(counted)
        if count is not None:
            return count <= limit.limit, max(limit.limit - count, 0), reset
        stamps = [t for t in self._memory[bucket] if t > now - limit.window]
        stamps.append(now)
        self._memory[bucket] = stamps
        count = len(stamps)
        release = stamps[-limit.limit] if 0 < limit.limit < count else stamps[0]
        reset = max(1, math.ceil(release + limit.window - now))
        return count <= limit.limit, max(limit.limit - count, 0), reset

    async def once(self, key: str, seconds: int) -> bool:
        async def first() -> bool:
            return bool(await self._redis.set(f"kadr:once:{key}", "1", nx=True, ex=seconds))

        said = await self._shared(first)
        if said is not None:
            return said
        now = time.time()
        self._once = {k: until for k, until in self._once.items() if until > now}
        if key in self._once:
            return False
        self._once[key] = now + seconds
        return True

    def reset(self) -> None:
        self._memory.clear()


def public_limits(settings: Settings | None = None) -> tuple[tuple[str, str, str, Limit], ...]:
    s = settings or get_settings()
    apply = s.ratelimit_apply_per_minute
    portal = Limit("portal", s.ratelimit_portal_per_minute, 60)
    return (
        ("POST", "/v1/public/jobs/", "/apply", Limit("apply", apply, 60)),
        (
            "POST",
            "/v1/public/jobs/",
            "/uploads",
            Limit("uploads", apply * s.ratelimit_uploads_per_apply, 60),
        ),
        (
            "POST",
            "/v1/public/portal-links",
            "",
            Limit("portal_links_ip", s.ratelimit_portal_links_per_hour, 3600),
        ),
        (
            "POST",
            "/v1/public/tracking/",
            "",
            Limit("tracking", s.ratelimit_tracking_per_minute, 60),
        ),
        ("GET", "/v1/public/captcha", "", Limit("captcha", s.ratelimit_captcha_per_minute, 60)),
        ("POST", "/v1/public/applications/", "", portal),
        ("GET", "/v1/public/applications/", "", portal),
        ("GET", "/v1/public/", "", Limit("public_read", s.ratelimit_public_read_per_minute, 60)),
    )


AI_ROUTES = ("/ai-draft", "/inclusive-check", "/messages/draft")


@lru_cache(maxsize=4)
def _networks(cidrs: tuple[str, ...]) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(ipaddress.ip_network(c, strict=False) for c in cidrs)


def _trusted(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in net for net in _networks(tuple(get_settings().trusted_proxy_cidrs)))


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if not _trusted(peer):
        return peer
    chain = [
        hop.strip() for hop in request.headers.get("x-forwarded-for", "").split(",") if hop.strip()
    ]
    for hop in reversed(chain):
        if not _trusted(hop):
            return hop
    return chain[0] if chain else peer


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        limiter: RateLimiter = request.app.state.ratelimiter
        path = request.url.path
        chosen: Limit | None = None
        key = ""
        for method, prefix, suffix, limit in public_limits():
            if request.method == method and path.startswith(prefix) and path.endswith(suffix):
                chosen, key = limit, client_ip(request)
                break
        if chosen is None and path.startswith("/v1/") and "authorization" in request.headers:
            settings = get_settings()
            if request.method == "POST" and path.endswith(AI_ROUTES):
                chosen = Limit("ai", settings.ratelimit_ai_per_minute, 60)
            elif request.method == "GET":
                chosen = Limit("read", settings.ratelimit_read_per_minute, 60)
            else:
                chosen = Limit("write", settings.ratelimit_write_per_minute, 60)
            key = hashlib.sha256(request.headers["authorization"].encode()).hexdigest()[:24]
        if chosen is None:
            return await call_next(request)
        allowed, remaining, reset = await limiter.hit(chosen, key)
        headers = {
            "RateLimit-Limit": str(chosen.limit),
            "RateLimit-Remaining": str(remaining),
            "RateLimit-Reset": str(reset),
        }
        if not allowed:
            response: Response = problem_response(
                request, 429, "rate-limited", None, retry_after=reset
            )
            response.headers.update(headers)
            return response
        response = await call_next(request)
        response.headers.update(headers)
        return response


def install_middleware(app: FastAPI) -> None:
    app.add_middleware(IdempotencyMiddleware)
    app.add_middleware(RateLimitMiddleware)


async def purge_idempotency(session_execute: Callable[..., Awaitable[object]]) -> None:
    await session_execute(
        text("DELETE FROM kadr_api.idempotency_keys WHERE created_at < now() - interval '24 hours'")
    )
