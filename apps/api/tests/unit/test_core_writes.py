import httpx
import pytest

from kadr_api.main import NotificationRouter
from kadr_common.events import CloudEvent
from kadr_common.platform import PlatformClient, PlatformUnavailableError

pytestmark = pytest.mark.anyio


class Core:
    def __init__(self) -> None:
        self.status = 202
        self.seen: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        self.seen.append(request)
        if request.method == "POST" and not request.headers.get("idempotency-key"):
            return httpx.Response(422, json={"detail": "Idempotency-Key: field required"})
        if request.url.path.endswith("/documents/render"):
            return httpx.Response(
                200, json={"document_id": "doc_1", "url": "http://core/f", "sha256": "0" * 64}
            )
        return httpx.Response(self.status, json={})


def client(core: Core) -> PlatformClient:
    return PlatformClient(
        "http://core/platform/v1",
        client_id="kadr",
        client_secret="test",
        token_url="http://core/oauth/token",
        transport=httpx.MockTransport(core),
    )


def notification() -> CloudEvent:
    return CloudEvent(
        source="kadr",
        type="kadr-int.notifications.hired",
        tenantid="org_1",
        data={"user_ids": ["usr_1"], "kind": "hired", "title": "Hired", "link": "/x"},
    )


async def test_a_notification_reaches_core_with_the_key_of_its_event() -> None:
    core = Core()
    async with client(core) as platform:
        router = NotificationRouter(None, platform, "http://kadr")
        event = notification()
        await router.publish("kadr-int.notifications", "hired", event.to_bytes())
        await router.publish("kadr-int.notifications", "hired", event.to_bytes())
    assert [r.headers["idempotency-key"] for r in core.seen] == [event.id, event.id]


async def test_a_notification_waits_while_core_is_down() -> None:
    core = Core()
    core.status = 503
    async with client(core) as platform:
        router = NotificationRouter(None, platform, "http://kadr")
        with pytest.raises(PlatformUnavailableError):
            await router.publish("kadr-int.notifications", "hired", notification().to_bytes())


async def test_a_document_is_rendered_with_a_key() -> None:
    core = Core()
    async with client(core) as platform:
        await platform.render_document("org_1", html="<p>x</p>", title="Offer")
    assert core.seen[0].headers["idempotency-key"]
