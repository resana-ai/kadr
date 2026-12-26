from typing import Any

import httpx
import pytest

from kadr_common.events import INTERNAL_TOPICS, CloudEvent
from kadr_common.platform import PlatformClient, PlatformError
from kadr_intake.handler import Intake

pytestmark = pytest.mark.anyio


class Internal:
    def __init__(self) -> None:
        self.posts: list[str] = []

    async def get(self, path: str) -> dict[str, Any]:
        if path == "/resana-jobs/mjob_A":
            return {"tenant_id": "org_A", "job_id": "job_A"}
        assert path == "/files/file_A"
        return {
            "tenant_id": "org_A",
            "core_file_id": "fil_shared",
            "resana_application_id": "mapp_A",
        }

    async def post(self, path: str, json: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.posts.append(path)
        if path == "/intake/applications":
            return {"file_id": "file_A", "created": True}
        return {}


async def test_resume_requests_are_scoped_on_delivery_and_reparse() -> None:
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/token":
            return httpx.Response(200, json={"access_token": "local"})
        assert request.headers["X-Resana-Org"] == "org_A"
        if path == "/applications/mapp_A":
            assert request.url.params.get("grant_id") == "grt_A"
            return httpx.Response(
                200,
                json={
                    "id": "mapp_A",
                    "job_id": "mjob_A",
                    "org_id": "org_A",
                    "file_id": "fil_shared",
                    "grant_id": "grt_A",
                    "user_id": "usr_A",
                    "status": "submitted",
                },
            )
        assert request.url.params.get("application_id") == "mapp_A"
        seen.append(path)
        if path == "/files/fil_shared":
            return httpx.Response(
                200,
                json={
                    "id": "fil_shared",
                    "name": "test.txt",
                    "size": 1,
                    "content_type": "text/plain",
                    "sha256": "test",
                    "scan_status": "clean",
                },
            )
        if path == "/documents/parse":
            return httpx.Response(200, json={"document_id": "doc_A", "status": "parsed"})
        assert path == "/files/fil_shared/url"
        return httpx.Response(200, json={"url": "https://private.test/content"})

    client = PlatformClient(
        "https://core.test",
        client_id="kadr-intake",
        client_secret="test",
        token_url="/token",
        transport=httpx.MockTransport(handle),
    )
    internal = Internal()
    intake = Intake(client, internal, None)
    await intake.resana_application(
        {"job_id": "mjob_A", "application_id": "mapp_A", "grant_id": "grt_A"}, "org_A"
    )
    retry = CloudEvent(
        source="kadr",
        type="command",
        tenantid="org_A",
        data={"command": "reparse", "file_id": "file_A", "core_file_id": "fil_shared"},
    )
    await intake(INTERNAL_TOPICS["intake_items"], retry)
    await intake(INTERNAL_TOPICS["intake_items"], retry.model_copy(update={"tenantid": "org_B"}))
    await intake(
        INTERNAL_TOPICS["intake_items"],
        retry.model_copy(update={"data": {**retry.data, "core_file_id": "fil_wrong"}}),
    )
    await client.file_url("fil_shared", org_id="org_A", application_id="mapp_A")
    assert seen == ["/files/fil_shared", "/documents/parse"] * 2 + ["/files/fil_shared/url"]
    assert internal.posts == [
        "/intake/applications",
        "/files/file_A/parsed",
        "/files/file_A/parsed",
    ]
    await client.aclose()


async def test_withdrawn_create_does_not_stall_the_consumer() -> None:
    class Gone:
        async def get_resana_application(self, *_: Any, **__: Any) -> None:
            raise PlatformError(404, "application withdrawn")

    internal = Internal()
    intake = Intake(Gone(), internal, None)
    await intake.resana_application(
        {"job_id": "mjob_A", "application_id": "mapp_A", "grant_id": "grt_A"}, "org_A"
    )
    assert internal.posts == []


@pytest.mark.parametrize(
    ("replace", "expected"),
    [
        ({}, 200),
        ({"org_id": "org_B"}, 404),
        ({"org_id": None}, 404),
        ({"id": "fil_other"}, 404),
        ({"product": "other"}, 404),
        ({"scan_status": "pending"}, 425),
        ({"scan_status": "error"}, 425),
        ({"scan_status": "infected"}, 451),
    ],
)
async def test_zip_download_verifies_ownership_and_keeps_service_auth_on_core(
    replace: dict[str, str | None], expected: int
) -> None:
    seen: list[str] = []
    filename = "/platform/v1/files/fil_archive"

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "core.test"
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "local"})
        assert request.headers["X-Resana-Org"] == "org_A"
        seen.append(request.url.path)
        if request.url.path == filename:
            assert request.headers["Authorization"] == "Bearer local"
            return httpx.Response(
                200,
                json={
                    "id": "fil_archive",
                    "org_id": "org_A",
                    "product": "kadr",
                    "scan_status": "clean",
                    **replace,
                },
            )
        if request.url.path == filename + "/url":
            assert request.headers["Authorization"] == "Bearer local"
            assert request.url.params["for"] == "service"
            return httpx.Response(
                200,
                json={"url": f"https://public.test{filename}/content?exp=10&sig=test&extra=x"},
            )
        assert request.url.path == filename + "/content"
        assert "Authorization" not in request.headers
        assert dict(request.url.params) == {"exp": "10", "sig": "test"}
        return httpx.Response(200, content=b"archive")

    async with PlatformClient(
        "https://core.test/platform/v1",
        client_id="kadr-intake",
        client_secret="test",
        token_url="https://core.test/token",
        transport=httpx.MockTransport(handle),
    ) as client:
        if expected == 200:
            assert await client.download("fil_archive", org_id="org_A") == b"archive"
            assert seen == [filename, filename + "/url", filename + "/content"]
        else:
            with pytest.raises(PlatformError) as error:
                await client.download("fil_archive", org_id="org_A")
            assert error.value.status == expected
            assert seen == [filename]
