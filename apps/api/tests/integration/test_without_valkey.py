from typing import Any

import pytest
from api_harness import Factory, Stack
from redis.asyncio import Redis
from test_mcp import _agent

from kadr_api.mcp.once import RedisKeep
from kadr_api.middleware import RateLimiter

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
AWAY = "redis://127.0.0.1:1/0"


async def test_the_page_goes_on_and_only_an_agents_change_is_refused(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = await factory.open_job(title="Without Valkey Role")
    applied = await factory.apply(
        job["id"], name="Nika Rad", phone="09358887766", email="without.valkey@example.com"
    )
    path = f"/v1/applications/{applied['application_id']}/notes"
    state = stack.app.state
    monkeypatch.setattr(state, "ratelimiter", RateLimiter(AWAY))
    monkeypatch.setattr(state, "calls", RedisKeep(Redis.from_url(AWAY)))
    sara = await stack.as_user("sara")
    keyed = {"Idempotency-Key": "without-valkey-page"}
    first = await sara.post(path, json={"body": "Careful and clear"}, headers=keyed)
    assert first.status_code in (200, 201), first.text
    again = await sara.post(path, json={"body": "Careful and clear"}, headers=keyed)
    assert again.json()["id"] == first.json()["id"]

    client = await _agent(stack)
    client.headers["Idempotency-Key"] = "without-valkey-agent"
    read: dict[str, Any] = await client.rpc("tools/call", {"name": "list_jobs", "arguments": {}})
    assert not read.get("isError")
    asked = {"application_id": applied["application_id"], "body": "From the assistant"}
    said = await client.rpc("tools/call", {"name": "add_note", "arguments": asked})
    assert "nothing was done" in said["content"][0]["text"]
    notes = await sara.get(path)
    assert "From the assistant" not in notes.text


async def test_limits_hold_without_valkey() -> None:
    from kadr_api.middleware import Limit

    limiter, limit = RateLimiter(AWAY), Limit("test", 2, 60)
    assert [(await limiter.hit(limit, "one"))[0] for _ in range(3)] == [True, True, False]
    assert await limiter.once("a", 60)
    assert not await limiter.once("a", 60)
