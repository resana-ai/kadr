from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from kadr_platform.errors import ProblemError
from kadr_platform.services import gateway

pytestmark = pytest.mark.anyio


def local_product(path: str = "/v1/hires/{ref}") -> Any:
    product = SimpleNamespace(
        gateway={
            "base_url": "http://product.test",
            "hires": path,
            "handoffs": "/v1/handoffs",
        }
    )
    return SimpleNamespace(get=AsyncMock(return_value=product))


def local_runtime(client: httpx.AsyncClient | None = None) -> Any:
    return SimpleNamespace(
        http=client,
        keys=SimpleNamespace(sign=AsyncMock(return_value="test")),
        settings=SimpleNamespace(product_gateway_timeout_seconds=1),
    )


@pytest.mark.parametrize("value", ["", ".", "..", "not a reference", "job/child", "ref#fragment"])
async def test_unknown_reference_is_not_delegated(value: str) -> None:
    rt = local_runtime()
    assert (
        await gateway.fetch_hire(
            local_product(), rt, product="kadr", org_id="org_one", ref_id=value
        )
        is None
    )
    rt.keys.sign.assert_not_awaited()


async def test_a_misconfigured_read_path_does_not_fetch_a_collection() -> None:
    rt = local_runtime()
    with pytest.raises(ProblemError) as refused:
        await gateway.fetch_hire(
            local_product("/v1/hires"), rt, product="kadr", org_id="org_one", ref_id="app_1"
        )
    assert refused.value.status == 502
    rt.keys.sign.assert_not_awaited()


async def test_hire_reference_keeps_the_registered_path() -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.raw_path == b"/v1/hires/app_1%3Aabc"
        assert request.headers["X-Resana-Org"] == "org_one"
        return httpx.Response(200, json={"id": "app_1:abc"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        assert await gateway.fetch_hire(
            local_product(),
            local_runtime(client),
            product="kadr",
            org_id="org_one",
            ref_id="app_1:abc",
        ) == {"id": "app_1:abc"}


@pytest.mark.parametrize("write", [False, True])
@pytest.mark.parametrize("reply", ["redirect", "empty", "array"])
async def test_handoff_requires_a_direct_json_object(write: bool, reply: str) -> None:
    destinations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        destinations.append(request.url.path)
        if reply == "redirect":
            return httpx.Response(307, headers={"location": "/changed"})
        if reply == "empty":
            return httpx.Response(204)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=True
    ) as client:
        rt = local_runtime(client)
        request = (
            gateway.handoff(local_product(), rt, product="kadr", org_id="org_one", payload={})
            if write
            else gateway.fetch_hire(
                local_product(), rt, product="kadr", org_id="org_one", ref_id="app_1"
            )
        )
        with pytest.raises(ProblemError) as refused:
            await request
        assert refused.value.status == 502
        assert destinations == ["/v1/handoffs" if write else "/v1/hires/app_1"]
