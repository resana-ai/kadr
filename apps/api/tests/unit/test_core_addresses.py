from collections.abc import Awaitable, Callable

import httpx
import pytest

from kadr_common.platform import PlatformClient, PlatformError

pytestmark = pytest.mark.anyio
Call = Callable[[PlatformClient, str], Awaitable[object]]


def client(transport: httpx.MockTransport) -> PlatformClient:
    return PlatformClient(
        "http://core.test/platform/v1",
        client_id="kadr",
        client_secret="test",
        token_url="http://core.test/token",
        transport=transport,
    )


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda c, value: c.register_product(value, {}), id="register_product"),
        pytest.param(
            lambda c, value: c.register_prompt("prompts/kadr/" + value, {}), id="register_prompt"
        ),
        pytest.param(
            lambda c, value: c.delete_connection("org", value, on_behalf_of="user"),
            id="delete_connection",
        ),
        pytest.param(lambda c, value: c.get_org(value), id="get_org"),
        pytest.param(lambda c, value: c.installed_products(value), id="installed_products"),
        pytest.param(lambda c, value: c.org_members(value), id="org_members"),
        pytest.param(
            lambda c, value: c.invite_member(
                value, email="a@resana.test", name="A", role="member", on_behalf_of="u"
            ),
            id="invite_member",
        ),
        pytest.param(lambda c, value: c.release_screening("org", value), id="release_screening"),
        pytest.param(lambda c, value: c.message_text("org", value), id="message_text"),
        pytest.param(lambda c, value: c.get_file(value), id="get_file"),
        pytest.param(lambda c, value: c.file_url(value), id="file_url"),
        pytest.param(lambda c, value: c.download(value, org_id="org"), id="archive"),
        pytest.param(lambda c, value: c.delete_file(value), id="delete_file"),
        pytest.param(lambda c, value: c.verify_otp(value, "123456"), id="verify_otp"),
        pytest.param(lambda c, value: c.put_hire("org", value, {}), id="put_hire"),
        pytest.param(
            lambda c, value: c.dsr_result(value, status="done", summary={}), id="dsr_result"
        ),
        pytest.param(
            lambda c, value: c.connector("org", value, "read", {}, idempotency_key="key"),
            id="connector",
        ),
        pytest.param(
            lambda c, value: c.connector("org", "calendar", value, {}, idempotency_key="key"),
            id="connector_second",
        ),
        pytest.param(lambda c, value: c.companion_get("org", value), id="companion_get"),
        pytest.param(lambda c, value: c.companion_cancel("org", value), id="companion_cancel"),
        pytest.param(lambda c, value: c.patch_resana_job("org", value, {}), id="patch_resana_job"),
        pytest.param(
            lambda c, value: c.get_resana_application(value, org_id="org", grant_id=None),
            id="get_resana_application",
        ),
        pytest.param(
            lambda c, value: c.delete_webhook_subscription("org", value),
            id="delete_webhook_subscription",
        ),
        pytest.param(
            lambda c, value: c.test_webhook_subscription("org", value),
            id="test_webhook_subscription",
        ),
        pytest.param(lambda c, value: c.webhook_deliveries("org", value), id="webhook_deliveries"),
    ],
)
async def test_the_client_rejects_an_invalid_identifier_before_auth_or_http(call: Call) -> None:
    def refused(req: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected outbound request to {req.url.path}")

    platform = client(httpx.MockTransport(refused))
    try:
        for value in ("", ".", "..", "a/../b", "a\\b", "%2f", "a?other", "a#fragment", "a" * 256):
            with pytest.raises(PlatformError) as exc:
                await call(platform, value)
            assert exc.value.status == 404
    finally:
        await platform.aclose()


async def test_prompt_registry_preserves_only_the_products_own_namespace() -> None:
    seen: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "local", "expires_in": 600})
        return httpx.Response(200, json={"version": 1})

    platform = client(httpx.MockTransport(record))
    try:
        for prompt in ("prompts/other/title", "title", "prompts/kadr/team/title"):
            with pytest.raises(PlatformError):
                await platform.register_prompt(prompt, {})
        assert not seen
        await platform.register_prompt("prompts/kadr/title_v1", {})
        assert seen == ["/token", "/platform/v1/ai/prompts/prompts/kadr/title_v1"]
    finally:
        await platform.aclose()
