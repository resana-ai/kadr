import time
from collections import Counter
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from kadr_api import middleware
from kadr_api.middleware import Limit, RateLimiter, RateLimitMiddleware

pytestmark = pytest.mark.anyio


class Buckets:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()

    async def incr(self, key: str) -> int:
        self.counts[key] += 1
        return self.counts[key]

    async def expire(self, key: str, ttl: int) -> None:
        assert self.counts[key] == 1
        assert ttl > 0


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    instant = [118.125]
    simulated = SimpleNamespace(time=lambda: instant[0], monotonic=time.monotonic)
    monkeypatch.setattr(middleware, "time", simulated)
    return instant


async def test_fixed_limit_rounds_up_to_the_next_bucket(clock: list[float]) -> None:
    limiter = RateLimiter()
    limiter._redis = Buckets()
    limit = Limit("read", 1, 60)
    assert await limiter.hit(limit, "one") == (True, 0, 2)
    clock[0] = 119.999
    assert await limiter.hit(limit, "one") == (False, 0, 1)
    clock[0] = 120.0
    assert await limiter.hit(limit, "one") == (True, 0, 60)


async def test_local_reset_accounts_for_all_counted_attempts(clock: list[float]) -> None:
    limiter = RateLimiter()
    limit = Limit("read", 2, 60)
    assert await limiter.hit(limit, "one") == (True, 1, 60)
    clock[0] += 15
    assert await limiter.hit(limit, "one") == (True, 0, 45)
    clock[0] += 15
    assert await limiter.hit(limit, "one") == (False, 0, 45)
    assert await limiter.hit(limit, "other") == (True, 1, 60)
    clock[0] += 45
    assert await limiter.hit(limit, "one") == (True, 0, 15)


@pytest.mark.parametrize(("shared", "expected"), [(False, "60"), (True, "1")])
async def test_waiting_once_after_a_429_allows_the_next_read(
    clock: list[float], shared: bool, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    limiter = RateLimiter()
    if shared:
        limiter._redis = Buckets()
    app.state.ratelimiter = limiter
    app.add_middleware(RateLimitMiddleware)
    monkeypatch.setattr(middleware.get_settings(), "ratelimit_read_per_minute", 1)

    @app.get("/v1/jobs")
    async def jobs() -> dict[str, int]:
        return {"total": 0}

    clock[0] = 119.75
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": "Bearer synthetic"},
    ) as client:
        assert (await client.get("/v1/jobs")).status_code == 200
        blocked = await client.get("/v1/jobs")
        assert blocked.status_code == 429
        assert blocked.headers["RateLimit-Remaining"] == "0"
        assert blocked.headers["RateLimit-Reset"] == expected
        assert blocked.headers["Retry-After"] == expected
        clock[0] += int(expected)
        assert (await client.get("/v1/jobs")).status_code == 200
