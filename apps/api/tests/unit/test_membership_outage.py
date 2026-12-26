import httpx
import pytest

from kadr_api.errors import ProblemError
from kadr_api.main import membership_resolver
from kadr_api.security import MembershipCache
from kadr_common.platform import PlatformClient

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("answer", "status"),
    [(503, 503), (500, 503), (404, None), (403, None)],
)
async def test_an_outage_of_core_is_not_told_as_a_missing_membership(
    answer: int, status: int | None
) -> None:
    def core(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        return httpx.Response(answer, json={"code": ""})

    async with PlatformClient(
        "http://core/platform/v1",
        client_id="kadr",
        client_secret="test",
        token_url="http://core/oauth/token",
        transport=httpx.MockTransport(core),
    ) as platform:
        resolve = membership_resolver(platform, MembershipCache())
        if status is None:
            assert await resolve("org_here", "usr_1") == (None, "")
            return
        with pytest.raises(ProblemError) as told:
            await resolve("org_here", "usr_1")
        assert told.value.status == status
