from typing import Any

import httpx
import pytest

from kadr_common.events import CloudEvent
from kadr_common.platform import PlatformClient
from kadr_intake.handler import Intake

pytestmark = pytest.mark.anyio


class Internal:
    def __init__(self) -> None:
        self.posts: list[tuple[str, dict[str, Any]]] = []

    async def post(self, path: str, json: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.posts.append((path, json))
        return {}


def core(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/oauth/token":
        return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
    assert request.url.path == "/platform/v1/messages/msg_1"
    return httpx.Response(200, json={"direction": "inbound", "text": "I can start on Monday"})


async def deliver(product: str) -> Internal:
    internal = Internal()
    async with (
        httpx.AsyncClient() as http,
        PlatformClient(
            "http://core/platform/v1",
            client_id="kadr-intake",
            client_secret="test",
            token_url="http://core/oauth/token",
            transport=httpx.MockTransport(core),
        ) as platform,
    ):
        event = CloudEvent(
            source="core",
            type="core.message.received",
            tenantid="org_1",
            data={
                "message_id": "msg_1",
                "product": product,
                "reply_ref": "app_1",
                "channel": "email",
            },
        )
        await Intake(platform, internal, http)("core.message", event)
    return internal


async def test_a_reply_is_stored_with_the_text_core_holds() -> None:
    internal = await deliver("kadr")
    path, body = internal.posts[0]
    assert path == "/messages/inbound"
    assert body["application_id"] == "app_1"
    assert body["body"] == "I can start on Monday"


async def test_a_reply_to_another_product_is_left_alone() -> None:
    assert (await deliver("fori")).posts == []
