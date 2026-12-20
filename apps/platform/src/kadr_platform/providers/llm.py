import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jsonschema
import structlog

from kadr_platform.settings import LlmModel, LlmProvider

log = structlog.get_logger(__name__)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LlmUnavailableError(Exception):
    pass


class LlmOutputError(Exception):
    pass


@dataclass(slots=True)
class LlmRequest:
    system: str
    user: str
    schema: dict[str, Any]
    schema_name: str
    temperature: float = 0.0
    max_tokens: int = 2048
    prefer: str | None = None
    tags: tuple[str, ...] = ()
    end_user: str | None = None


@dataclass(slots=True)
class LlmResult:
    output: dict[str, Any]
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float
    attempts: list[str] = field(default_factory=list)


def _parse(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    cleaned = _FENCE.sub("", text.strip()).strip()
    if not cleaned.startswith("{"):
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LlmOutputError("the model did not return a JSON object")
        cleaned = cleaned[start : end + 1]
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LlmOutputError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise LlmOutputError("the model did not return a JSON object")
    try:
        jsonschema.validate(value, schema)
    except jsonschema.ValidationError as exc:
        raise LlmOutputError(
            f"schema violation at {list(exc.absolute_path)}: {exc.message}"
        ) from exc
    return value


def _schema_hint(request: LlmRequest) -> str:
    return (
        "\n\nRespond with a single JSON object and nothing else. It must validate against this "
        f"JSON Schema:\n{json.dumps(request.schema, ensure_ascii=False)}"
    )


class OpenAiCompatible:
    def __init__(self, http: httpx.AsyncClient, provider: LlmProvider) -> None:
        self._http = http
        self.provider = provider
        self._semaphore = asyncio.Semaphore(provider.max_concurrency)

    def _body(self, model: LlmModel, request: LlmRequest, repair: str | None) -> dict[str, Any]:
        system = request.system
        if model.structured != "json_schema":
            system += _schema_hint(request)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": request.user},
        ]
        if repair:
            messages.append({"role": "user", "content": repair})
        body: dict[str, Any] = {
            "model": model.id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if model.structured == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "strict": True,
                    "schema": request.schema,
                },
            }
        elif model.structured == "json_object":
            body["response_format"] = {"type": "json_object"}
        else:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": request.schema_name,
                        "description": "Return the result.",
                        "parameters": request.schema,
                    },
                }
            ]
            body["tool_choice"] = {"type": "function", "function": {"name": request.schema_name}}
        if self.provider.tagging:
            if request.end_user:
                body["user"] = request.end_user
            if request.tags:
                body["metadata"] = {"tags": list(request.tags)}
        if httpx.URL(self.provider.base_url).host == "openrouter.ai":
            if model.use_provider_temperature:
                body.pop("temperature", None)
            if model.reasoning_effort:
                body["reasoning"] = {"effort": model.reasoning_effort, "exclude": True}
            body["provider"] = {
                "require_parameters": True,
                "data_collection": self.provider.data_collection,
            }
        return body

    async def complete(
        self, model: LlmModel, request: LlmRequest, *, repair: str | None = None
    ) -> LlmResult:
        headers = {"Content-Type": "application/json", **self.provider.headers}
        key = self.provider.key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        started = time.monotonic()
        async with self._semaphore:
            try:
                res = await self._http.post(
                    f"{self.provider.base_url.rstrip('/')}/chat/completions",
                    json=self._body(model, request, repair),
                    headers=headers,
                    timeout=self.provider.timeout_seconds,
                )
            except httpx.HTTPError as exc:
                raise LlmUnavailableError(f"{self.provider.name}/{model.id}: {exc!r}") from exc
        if res.status_code == 429 or res.status_code >= 500 or res.status_code in (402, 404, 408):
            raise LlmUnavailableError(
                f"{self.provider.name}/{model.id}: HTTP {res.status_code} {res.text[:200]}"
            )
        if res.status_code >= 400:
            raise LlmUnavailableError(
                f"{self.provider.name}/{model.id}: HTTP {res.status_code} {res.text[:300]}"
            )
        try:
            body = res.json()
        except ValueError as exc:
            raise LlmUnavailableError(f"{self.provider.name}/{model.id}: non-JSON reply") from exc
        if body.get("error") or not body.get("choices"):
            raise LlmUnavailableError(
                f"{self.provider.name}/{model.id}: {str(body.get('error'))[:300]}"
            )
        message = body["choices"][0].get("message") or {}
        calls = message.get("tool_calls") or []
        text = calls[0]["function"]["arguments"] if calls else (message.get("content") or "")
        output = _parse(text, request.schema)
        usage = body.get("usage") or {}
        input_tokens = int(usage.get("prompt_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or 0)
        return LlmResult(
            output=output,
            provider=self.provider.name,
            model=str(body.get("model") or model.id),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=int((time.monotonic() - started) * 1000),
            cost_usd=round(
                input_tokens * model.input_cost_per_mtok / 1e6
                + output_tokens * model.output_cost_per_mtok / 1e6,
                6,
            ),
        )


class Anthropic:
    def __init__(self, http: httpx.AsyncClient, provider: LlmProvider) -> None:
        self._http = http
        self.provider = provider
        self._semaphore = asyncio.Semaphore(provider.max_concurrency)

    async def complete(
        self, model: LlmModel, request: LlmRequest, *, repair: str | None = None
    ) -> LlmResult:
        messages: list[dict[str, Any]] = [{"role": "user", "content": request.user}]
        if repair:
            messages.append({"role": "assistant", "content": "I will fix the output."})
            messages.append({"role": "user", "content": repair})
        body = {
            "model": model.id,
            "system": request.system,
            "messages": messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "tools": [
                {
                    "name": request.schema_name,
                    "description": "Return the result.",
                    "input_schema": request.schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": request.schema_name},
        }
        started = time.monotonic()
        async with self._semaphore:
            try:
                res = await self._http.post(
                    f"{self.provider.base_url.rstrip('/')}/v1/messages",
                    json=body,
                    headers={
                        "x-api-key": self.provider.key(),
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                        **self.provider.headers,
                    },
                    timeout=self.provider.timeout_seconds,
                )
            except httpx.HTTPError as exc:
                raise LlmUnavailableError(f"{self.provider.name}/{model.id}: {exc!r}") from exc
        if res.status_code >= 400:
            raise LlmUnavailableError(
                f"{self.provider.name}/{model.id}: HTTP {res.status_code} {res.text[:300]}"
            )
        payload = res.json()
        block = next((b for b in payload.get("content", []) if b.get("type") == "tool_use"), None)
        if block is None:
            raise LlmOutputError("the model did not call the result tool")
        output = block["input"]
        try:
            jsonschema.validate(output, request.schema)
        except jsonschema.ValidationError as exc:
            raise LlmOutputError(f"schema violation: {exc.message}") from exc
        usage = payload.get("usage") or {}
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        return LlmResult(
            output=dict(output),
            provider=self.provider.name,
            model=str(payload.get("model") or model.id),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=int((time.monotonic() - started) * 1000),
            cost_usd=round(
                input_tokens * model.input_cost_per_mtok / 1e6
                + output_tokens * model.output_cost_per_mtok / 1e6,
                6,
            ),
        )


Backend = OpenAiCompatible | Anthropic


class LlmRouter:
    def __init__(
        self,
        http: httpx.AsyncClient,
        providers: list[LlmProvider],
        *,
        repair_attempts: int = 1,
        patience_seconds: float = 0.0,
        deadline_seconds: float = 100.0,
    ) -> None:
        self._backends: list[Backend] = [
            Anthropic(http, p) if p.kind == "anthropic" else OpenAiCompatible(http, p)
            for p in providers
            if p.ready()
        ]
        self._repair_attempts = repair_attempts
        self._patience = patience_seconds
        self._deadline = deadline_seconds
        self._cooldown: dict[str, float] = {}
        self._denied: set[str] = set()

    @property
    def configured(self) -> bool:
        return bool(self._backends)

    def routes(self) -> list[tuple[Backend, LlmModel]]:
        return [(backend, model) for backend in self._backends for model in backend.provider.models]

    def any_external(self) -> bool:
        return any(b.provider.external for b in self._backends)

    def gateway(self) -> LlmProvider | None:
        for backend in self._backends:
            if isinstance(backend, OpenAiCompatible) and backend.provider.tagging:
                return backend.provider
        return None

    def _eligible(
        self, external_allowed: bool, prefer: str | None = None
    ) -> list[tuple[Backend, LlmModel]]:
        allowed = [(b, m) for b, m in self.routes() if external_allowed or not b.provider.external]
        now = time.monotonic()
        warm = [
            (b, m) for b, m in allowed if self._cooldown.get(f"{b.provider.name}/{m.id}", 0) <= now
        ]
        chosen = warm or allowed
        if prefer:
            chosen = sorted(chosen, key=lambda route: route[1].id != prefer)
        return chosen

    async def _attempt(
        self, backend: Backend, model: LlmModel, request: LlmRequest, attempts: list[str]
    ) -> LlmResult | None:
        label = f"{backend.provider.name}/{model.id}"
        repair: str | None = None
        for _ in range(self._repair_attempts + 1):
            try:
                return await backend.complete(model, request, repair=repair)
            except LlmUnavailableError as exc:
                attempts.append(f"{label}: {exc}")
                log.warning("llm.route_unavailable", route=label, error=str(exc)[:300])
                if "HTTP 429" in str(exc):
                    self._cooldown[label] = time.monotonic() + 30
                elif "HTTP 404" in str(exc):
                    self._cooldown[label] = time.monotonic() + 600
                elif "HTTP 401" in str(exc) or "HTTP 403" in str(exc):
                    self._cooldown[label] = time.monotonic() + 3600
                    self._denied.add(label)
                return None
            except LlmOutputError as exc:
                attempts.append(f"{label}: {exc}")
                log.warning("llm.output_invalid", route=label, error=str(exc))
                repair = (
                    f"Your previous answer was rejected: {exc}. Return only a JSON object "
                    "that satisfies the schema exactly."
                )
        return None

    async def complete(self, request: LlmRequest, *, external_allowed: bool = True) -> LlmResult:
        try:
            async with asyncio.timeout(self._deadline):
                return await self._route(request, external_allowed=external_allowed)
        except TimeoutError as exc:
            raise LlmUnavailableError("language model request deadline reached") from exc

    async def _route(self, request: LlmRequest, *, external_allowed: bool) -> LlmResult:
        attempts: list[str] = []
        deadline = time.monotonic() + self._patience
        delay = 2.0
        while True:
            for backend, model in self._eligible(external_allowed, request.prefer):
                result = await self._attempt(backend, model, request, attempts)
                if result is not None:
                    result.attempts = attempts
                    return result
            labels = {f"{b.provider.name}/{m.id}" for b, m in self.routes()}
            if not labels or labels <= self._denied or time.monotonic() + delay > deadline:
                break
            log.info("llm.waiting_for_capacity", seconds=delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 15.0)
        raise LlmUnavailableError("; ".join(attempts) or "no language model is configured")
