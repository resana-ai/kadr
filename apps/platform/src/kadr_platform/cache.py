import json
import time
from typing import Any, Protocol

from redis.asyncio import Redis
from redis.exceptions import RedisError


class Cache(Protocol):
    async def get(self, key: str) -> Any | None: ...

    async def set(self, key: str, value: Any, *, ttl_seconds: int) -> None: ...

    async def delete(self, key: str) -> None: ...


class MemoryCache:
    def __init__(self, max_items: int = 5000) -> None:
        self._items: dict[str, tuple[float, str]] = {}
        self._max = max_items

    async def get(self, key: str) -> Any | None:
        item = self._items.get(key)
        if item is None:
            return None
        if item[0] < time.monotonic():
            self._items.pop(key, None)
            return None
        return json.loads(item[1])

    async def set(self, key: str, value: Any, *, ttl_seconds: int) -> None:
        if key not in self._items and len(self._items) >= self._max:
            self._items.pop(next(iter(self._items)))
        self._items[key] = (time.monotonic() + ttl_seconds, json.dumps(value, default=str))

    async def delete(self, key: str) -> None:
        self._items.pop(key, None)


class RedisCache:
    def __init__(self, url: str, namespace: str = "resana:core") -> None:
        self._redis = Redis.from_url(url)
        self._namespace = namespace

    def _key(self, key: str) -> str:
        return f"{self._namespace}:{key}"

    async def get(self, key: str) -> Any | None:
        try:
            raw = await self._redis.get(self._key(key))
        except RedisError:
            return None
        return json.loads(raw) if raw else None

    async def set(self, key: str, value: Any, *, ttl_seconds: int) -> None:
        try:
            await self._redis.set(self._key(key), json.dumps(value, default=str), ex=ttl_seconds)
        except RedisError:
            return

    async def delete(self, key: str) -> None:
        try:
            await self._redis.delete(self._key(key))
        except RedisError:
            return

    async def close(self) -> None:
        await self._redis.aclose()
