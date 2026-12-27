import asyncio

import httpx
import pytest

from kadr_platform.providers.llm import LlmRequest, LlmRouter, LlmUnavailableError
from kadr_platform.settings import LlmModel, LlmProvider

pytestmark = pytest.mark.anyio


async def test_a_stalled_route_cannot_outlive_the_request_or_start_more_work() -> None:
    started = asyncio.Event()
    stopped = asyncio.Event()
    calls = 0

    async def hang(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        started.set()
        try:
            await asyncio.sleep(5)
        finally:
            stopped.set()
        raise AssertionError("the deadline did not cancel inference")

    provider = LlmProvider(
        name="local",
        base_url="http://localhost",
        models=[LlmModel(id="first"), LlmModel(id="fallback")],
        timeout_seconds=30,
    )
    prompt = LlmRequest(
        system="Be brief", user="Help", schema={"type": "object"}, schema_name="demo"
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(hang)) as http:
        router = LlmRouter(http, [provider], patience_seconds=3, deadline_seconds=0.3)
        with pytest.raises(LlmUnavailableError, match="deadline"):
            await asyncio.wait_for(router.complete(prompt), 2)
        assert started.is_set()
        assert stopped.is_set()
        assert calls == 1

        started.clear()
        task = asyncio.create_task(router.complete(prompt))
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
