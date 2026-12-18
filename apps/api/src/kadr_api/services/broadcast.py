import asyncio
import json
from collections import defaultdict
from typing import Any

import structlog

CHANNEL = "kadr:live"
RETRY_SECONDS = 3
log = structlog.get_logger(__name__)


class Broadcaster:
    def __init__(self, redis_url: str | None = None) -> None:
        self.subscribers: dict[str, set[asyncio.Queue[str]]] = defaultdict(set)
        self._tasks: set[asyncio.Task[Any]] = set()
        self._redis: Any = None
        if redis_url:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(redis_url, socket_connect_timeout=2)

    def subscribe(self, tenant_id: str) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        self.subscribers[tenant_id].add(queue)
        return queue

    def unsubscribe(self, tenant_id: str, queue: asyncio.Queue[str]) -> None:
        waiting = self.subscribers.get(tenant_id)
        if waiting is None:
            return
        waiting.discard(queue)
        if not waiting:
            del self.subscribers[tenant_id]

    def publish(self, tenant_id: str, event: dict[str, Any]) -> None:
        payload = json.dumps(event, default=str)
        if self._redis is None:
            self.deliver(tenant_id, payload)
            return
        task = asyncio.create_task(self._share(tenant_id, payload))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def deliver(self, tenant_id: str, payload: str) -> None:
        for queue in list(self.subscribers.get(tenant_id, ())):
            if not queue.full():
                queue.put_nowait(payload)

    async def _share(self, tenant_id: str, payload: str) -> None:
        try:
            async with asyncio.timeout(3):
                await self._redis.publish(CHANNEL, json.dumps([tenant_id, payload]))
        except Exception as exc:
            log.warning("live.share_failed", error=str(exc)[:200])
            self.deliver(tenant_id, payload)

    async def listen(self) -> None:
        if self._redis is None:
            return
        while True:
            try:
                async with self._redis.pubsub() as channel:
                    await channel.subscribe(CHANNEL)
                    async for message in channel.listen():
                        if message["type"] == "message":
                            tenant_id, payload = json.loads(message["data"])
                            self.deliver(tenant_id, payload)
            except Exception as exc:
                log.warning("live.listen_failed", error=str(exc)[:200])
                await asyncio.sleep(RETRY_SECONDS)

    async def aclose(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
