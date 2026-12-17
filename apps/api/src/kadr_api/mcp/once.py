import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import uuid4

import structlog
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent

log = structlog.get_logger()

HEADER = "idempotency-key"
KEPT = 24 * 3600
LEASE = 600
PATIENCE = 20.0
WORKING = "Not finished yet. Call this tool again with exactly the same arguments."
STARTED = (
    "Started, and still being done. Do not call this tool again: a read tool shows the result."
)
REUSED = "idempotency-key-reused: this Idempotency-Key was used for other arguments"
DOWN = "upstream-unavailable: nothing was done; try again in a moment"


class Keep(Protocol):
    async def add(self, name: str, text: str, seconds: int) -> bool: ...
    async def put(self, name: str, text: str, seconds: int) -> None: ...
    async def get(self, name: str) -> str | None: ...
    async def drop(self, name: str) -> None: ...


class MemoryKeep:
    def __init__(self) -> None:
        self._texts: dict[str, tuple[float, str]] = {}

    async def add(self, name: str, text: str, seconds: int) -> bool:
        if await self.get(name) is not None:
            return False
        await self.put(name, text, seconds)
        return True

    async def put(self, name: str, text: str, seconds: int) -> None:
        now = time.monotonic()
        self._texts = {n: kept for n, kept in self._texts.items() if kept[0] > now}
        self._texts[name] = (now + seconds, text)

    async def get(self, name: str) -> str | None:
        kept = self._texts.get(name)
        return kept[1] if kept and kept[0] > time.monotonic() else None

    async def drop(self, name: str) -> None:
        self._texts.pop(name, None)


class RedisKeep:
    def __init__(self, redis: Any) -> None:
        self._redis = redis

    async def add(self, name: str, text: str, seconds: int) -> bool:
        return bool(await self._redis.set(f"mcp:{name}", text, nx=True, ex=seconds))

    async def put(self, name: str, text: str, seconds: int) -> None:
        await self._redis.set(f"mcp:{name}", text, ex=seconds)

    async def get(self, name: str) -> str | None:
        text = await self._redis.get(f"mcp:{name}")
        return text.decode() if isinstance(text, bytes) else text

    async def drop(self, name: str) -> None:
        await self._redis.delete(f"mcp:{name}")


def digest(*parts: Any) -> str:
    text = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class _Running:
    name: str
    same: str
    keyed: bool
    late: bool = False


@dataclass
class Once:
    patience: float = PATIENCE
    asks_again: frozenset[str] = frozenset()
    _tasks: set[asyncio.Task[Any]] = field(default_factory=set)

    async def __call__(
        self,
        keep: Keep,
        run: Callable[[], Awaitable[Any]],
        *,
        who: str,
        tool: str,
        arguments: dict[str, Any],
        key: str | None = None,
        output: dict[str, Any] | None = None,
        approved: bool = False,
    ) -> Any:

        def later(since: float) -> CallToolResult:
            return _later(output, approved, since)

        same = digest(who, tool, arguments)
        try:
            late = await keep.get(f"late:{same}")
        except Exception as exc:
            log.warning("mcp.memory_unavailable", tool=tool, error=type(exc).__name__)
            if key:
                raise ToolError(DOWN) from exc
            return await run()
        name = digest(who, tool, "key", key) if key else uuid4().hex
        if late is not None and key and name != late:
            alias = json.dumps({"same": same, "original": late})
            if not await keep.add(f"call:{name}", alias, KEPT):
                bound = await keep.get(f"call:{name}")
                if bound and json.loads(bound).get("original") != late:
                    late = None
        if late is not None:
            since, answer = await self._join(keep, name if key else late, same)
            if since is not None:
                return later(since)
            await keep.drop(f"late:{same}")
            if answer is not None:
                return answer
        now = time.time()
        claim = json.dumps({"same": same, "at": now})
        if key:
            while not await keep.add(f"call:{name}", claim, LEASE):
                since, answer = await self._join(keep, name, same)
                if since is not None:
                    return later(since)
                if answer is not None:
                    return answer
        call = _Running(name, same, keyed=key is not None)
        task = asyncio.create_task(self._run(keep, call, run))
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        await asyncio.wait({task}, timeout=self.patience)
        if not task.done():
            call.late = True
            if not key:
                await keep.add(f"call:{name}", claim, LEASE)
            await keep.put(f"late:{same}", name, LEASE)
            return later(now)
        return task.result()

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled():
            task.exception()

    async def _run(self, keep: Keep, call: _Running, run: Callable[[], Awaitable[Any]]) -> Any:
        name = f"call:{call.name}"
        try:
            result = await run()
        except Exception as exc:
            if call.late:
                said = CallToolResult(
                    content=[TextContent(type="text", text=str(exc))], is_error=True
                )
                await self._tell(keep, call, said, LEASE)
            elif call.keyed:
                await keep.drop(name)
            raise
        ended = self._ended_well(result)
        if call.late or (call.keyed and ended):
            await self._tell(keep, call, result, KEPT if ended else LEASE)
        elif call.keyed:
            await keep.drop(name)
        return result

    async def _tell(self, keep: Keep, call: _Running, result: Any, seconds: int) -> None:
        kept = result.model_dump(mode="json", by_alias=True, exclude_none=True)
        text = json.dumps({"same": call.same, "result": kept}, ensure_ascii=False)
        try:
            await keep.put(f"call:{call.name}", text, seconds)
        except Exception as exc:
            log.warning("mcp.answer_not_kept", error=type(exc).__name__)

    def _ended_well(self, result: Any) -> bool:
        if not isinstance(result, CallToolResult) or result.is_error:
            return False
        said = result.structured_content or {}
        return not said.get("error") and said.get("status") not in self.asks_again

    async def _join(self, keep: Keep, name: str, same: str) -> tuple[float | None, Any]:
        until = time.monotonic() + self.patience
        while True:
            text = await keep.get(f"call:{name}")
            if text is None:
                return None, None
            kept = json.loads(text)
            if kept["same"] != same:
                raise ToolError(REUSED)
            if "original" in kept:
                source = await keep.get(f"call:{kept['original']}")
                if source is None:
                    await keep.drop(f"call:{name}")
                    return None, None
                kept = json.loads(source)
                if kept["same"] != same or "original" in kept:
                    raise ToolError(REUSED)
            if "result" in kept:
                answer = CallToolResult.model_validate(kept["result"])
                if not self._ended_well(answer):
                    await keep.drop(f"call:{name}")
                return None, answer
            if time.monotonic() >= until:
                return float(kept["at"]), None
            await asyncio.sleep(min(0.2, max(until - time.monotonic(), 0.01)))


def _later(output: dict[str, Any] | None, approved: bool, since: float) -> CallToolResult:
    said = {
        "status": "started" if approved else "working",
        "message": STARTED if approved else WORKING,
        "seconds": round(time.time() - since),
    }
    if output is not None and output.get("properties"):
        text = f"{said['status']}: {said['message']} ({said['seconds']} seconds so far)"
        return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(said))], structured_content=said
    )
