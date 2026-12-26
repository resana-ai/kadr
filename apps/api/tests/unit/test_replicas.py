import asyncio
import json
from typing import Any

import pytest

from kadr_api.middleware import RateLimiter
from kadr_api.services import captcha
from kadr_api.services.broadcast import Broadcaster

pytestmark = pytest.mark.anyio


class Shared:
    def __init__(self) -> None:
        self.keys: set[str] = set()
        self.readers: list[asyncio.Queue[dict[str, Any]]] = []

    async def set(self, key: str, _value: str, *, nx: bool, ex: int) -> bool | None:
        assert nx
        assert ex > 0
        if key in self.keys:
            return None
        self.keys.add(key)
        return True

    async def publish(self, _channel: str, data: str) -> None:
        for reader in self.readers:
            reader.put_nowait({"type": "message", "data": data})

    def pubsub(self) -> Channel:
        return Channel(self)


class Channel:
    def __init__(self, shared: Shared) -> None:
        self.shared = shared
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def __aenter__(self) -> Channel:
        return self

    async def __aexit__(self, *_: object) -> None:
        self.shared.readers.remove(self.queue)

    async def subscribe(self, _channel: str) -> None:
        self.shared.readers.append(self.queue)

    async def listen(self) -> Any:
        while True:
            yield await self.queue.get()


async def test_a_solved_captcha_works_once_for_all_servers() -> None:
    shared = Shared()
    one, two = RateLimiter(), RateLimiter()
    one._redis = two._redis = shared
    challenge = captcha.issue()
    key = captcha.fingerprint(f"{challenge.token}:1")
    assert key == captcha.fingerprint(f"{challenge.token}:2")
    assert await one.once(key, 60)
    assert not await two.once(key, 60)
    alone = RateLimiter()
    assert await alone.once(key, 60)
    assert not await alone.once(key, 60)


async def test_a_change_on_one_server_reaches_a_person_on_another() -> None:
    shared = Shared()
    one, two = Broadcaster(), Broadcaster()
    one._redis = two._redis = shared
    listeners = [asyncio.create_task(b.listen()) for b in (one, two)]
    for _ in range(50):
        await asyncio.sleep(0)
    assert len(shared.readers) == 2
    here, there = one.subscribe("org_a"), two.subscribe("org_a")
    stranger = two.subscribe("org_b")
    one.publish("org_a", {"kind": "application.moved", "job_id": "job_1"})
    for queue in (here, there):
        got = json.loads(await asyncio.wait_for(queue.get(), 2))
        assert got["job_id"] == "job_1"
        assert queue.empty()
    assert stranger.empty()
    two.unsubscribe("org_b", stranger)
    assert "org_b" not in two.subscribers
    for task in listeners:
        task.cancel()
    await asyncio.gather(*listeners, return_exceptions=True)
