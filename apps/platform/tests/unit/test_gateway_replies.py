from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from kadr_platform.errors import ProblemError
from kadr_platform.services import mcp_gateway

pytestmark = pytest.mark.anyio


async def _call(handler: Callable[[httpx.Request], httpx.Response]) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        rt: Any = SimpleNamespace(http=http)
        return await mcp_gateway._rpc(rt, "http://product:8000", "t", "org_1", "tools/list", {})


async def test_a_redirect_is_reported_as_the_product_being_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://product:8000/mcp/"
        return httpx.Response(307, headers={"location": "http://product:8000/mcp"})

    with pytest.raises(ProblemError) as refused:
        await _call(handler)
    assert (refused.value.status, refused.value.code) == (502, "product_unavailable")
    assert "307" in refused.value.detail


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        ("application/json", ""),
        ("text/html", "<h1>Bad gateway</h1>"),
        ("application/json", "[1, 2]"),
        ("text/event-stream", "event: ping\n\n"),
        ("text/event-stream", "data: not json\n\n"),
    ],
)
async def test_an_answer_that_is_not_a_json_rpc_message_is_a_tool_error(
    kind: str, body: str
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": kind}, content=body.encode())

    with pytest.raises(ProblemError) as refused:
        await _call(handler)
    assert (refused.value.status, refused.value.code) == (502, "tool_error")


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        ("application/json", '{"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}'),
        (
            "text/event-stream",
            'event: message\ndata: {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}\n\n',
        ),
    ],
)
async def test_json_and_event_stream_answers_are_read(kind: str, body: str) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": kind}, content=body.encode())

    assert await _call(handler) == {"tools": []}
