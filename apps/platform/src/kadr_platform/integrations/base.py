import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from opentelemetry import trace
from opentelemetry.instrumentation.utils import suppress_http_instrumentation

from kadr_platform.runtime import Runtime

log = structlog.get_logger(__name__)
tracer = trace.get_tracer("resana.integrations")

BACKOFF = [0.4, 1.2]
RETRY_AFTER_CAP = 3.0
TIMEOUT = 20.0
RETRIED = frozenset({429, 500, 502, 503, 504})
MESSAGE_LIMIT = 300


class ProviderError(Exception):
    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        permanent: bool = True,
        status: int | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.permanent = permanent
        self.status = status
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    label: str
    secret: bool = False
    required: bool = True
    help: str = ""


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    cls: str
    description: str
    schema: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class OAuth:
    authorize_at: str
    exchange_at: str
    scopes: tuple[str, ...]
    pkce: bool = True
    extra: Mapping[str, str] = field(default_factory=dict)
    sign_in_scopes: tuple[str, ...] = ()
    scopes_for: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Provider:
    id: str
    name: str
    name_fa: str
    category: str
    auth: str
    summary: str
    fields: tuple[Field, ...] = ()
    actions: tuple[Action, ...] = ()
    oauth: OAuth | None = None
    bases: Mapping[str, str] = field(default_factory=dict)
    needs_partner: str = ""
    docs: str = ""
    webhooks: bool = False
    profile_import: bool = False
    personal: bool = False
    chat_is_personal: bool = False

    def action(self, name: str) -> Action | None:
        return next((a for a in self.actions if a.name == name), None)


def obj(properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(required)}


TEXT = {"type": "string"}


def _short(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    if isinstance(body, dict):
        error = body.get("error")
        detail = (
            body.get("description")
            or body.get("message")
            or body.get("error_description")
            or (error.get("message") if isinstance(error, dict) else error)
        )
        if detail:
            return str(detail)[:MESSAGE_LIMIT]
    return f"HTTP {response.status_code}"


def _wait(response: httpx.Response) -> int | None:
    raw = response.headers.get("retry-after")
    if raw and raw.isdigit():
        return int(raw)
    return None


def failure(provider: str, response: httpx.Response) -> ProviderError:
    status = response.status_code
    message = f"{provider}: {_short(response)}"
    if status == 401:
        return ProviderError(message, code="unauthorized", status=status)
    if status == 403:
        return ProviderError(message, code="forbidden", status=status)
    if status == 404:
        return ProviderError(message, code="not_found", status=status)
    if status == 429:
        return ProviderError(
            message,
            code="rate_limited",
            permanent=False,
            status=status,
            retry_after=_wait(response),
        )
    if status >= 500:
        return ProviderError(message, code="unavailable", permanent=False, status=status)
    return ProviderError(message, code="rejected", status=status)


async def send(
    rt: Runtime,
    provider: str,
    method: str,
    url: str,
    *,
    ok: tuple[int, ...] = (200, 201, 202, 204),
    **kwargs: Any,
) -> httpx.Response:
    last: ProviderError | None = None
    seen = {
        "integration.provider": provider,
        "http.request.method": method,
        "server.address": urlsplit(url).hostname or "",
    }
    for attempt in range(len(BACKOFF) + 1):
        try:
            with (
                tracer.start_as_current_span("integration.request", attributes=seen) as span,
                suppress_http_instrumentation(),
            ):
                response = await rt.http.request(method, url, timeout=TIMEOUT, **kwargs)
                span.set_attribute("http.response.status_code", response.status_code)
        except httpx.HTTPError as exc:
            last = ProviderError(
                f"{provider} could not be reached: {type(exc).__name__}",
                code="unreachable",
                permanent=False,
            )
        else:
            if response.status_code in ok:
                return response
            last = failure(provider, response)
            if response.status_code not in RETRIED:
                break
        if attempt == len(BACKOFF):
            break
        wait = BACKOFF[attempt]
        if last.retry_after is not None:
            if last.retry_after > RETRY_AFTER_CAP:
                break
            wait = max(wait, float(last.retry_after))
        log.info("integration.retry", provider=provider, attempt=attempt + 1, code=last.code)
        await asyncio.sleep(wait)
    if last is None:
        raise ProviderError(f"{provider} did not answer", code="unavailable", permanent=False)
    raise last


Saver = Callable[[], Awaitable[None]]


@dataclass
class Link:
    rt: Runtime
    provider: Provider
    connection_id: str
    org_id: str
    config: dict[str, Any]
    secrets: dict[str, Any]
    save: Saver | None = None

    def base(self, name: str = "api") -> str:
        override = self.rt.settings.integration_urls.get(f"{self.provider.id}.{name}")
        return (override or self.provider.bases[name]).rstrip("/")

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        return await send(self.rt, self.provider.id, method, url, **kwargs)

    async def bearer(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        headers = {
            **dict(kwargs.pop("headers", {}) or {}),
            "Authorization": f"Bearer {self.secrets.get('access_token') or ''}",
        }
        return await self.request(method, url, headers=headers, **kwargs)

    async def saved(self) -> None:
        if self.save is not None:
            await self.save()


Handler = Callable[[Link, dict[str, Any]], Awaitable[dict[str, Any]]]

Health = Callable[[Link], Awaitable[dict[str, Any]]]
Verify = Callable[[Link, Mapping[str, str], bytes], bool]
Events = Callable[[Link, Any], list[dict[str, Any]]]
Challenge = Callable[[Link, Mapping[str, str]], str | None]


@dataclass(frozen=True, slots=True)
class Driver:
    provider: Provider
    health: Health
    actions: Mapping[str, Handler] = field(default_factory=dict)
    verify: Verify | None = None
    events: Events | None = None
    challenge: Challenge | None = None
    profile: Health | None = None


def need(args: dict[str, Any], name: str) -> str:
    value = str(args.get(name) or "").strip()
    if not value:
        raise ProviderError(f"{name} is required", code="bad_request")
    return value
