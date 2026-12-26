from datetime import UTC, datetime, timedelta

import httpx
import pytest
from api_harness import Stack
from sqlalchemy import update

from kadr_platform.models import StoredFile

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


async def service(stack: Stack, org: str) -> httpx.AsyncClient:
    token = await stack.service_token("kadr")
    return httpx.AsyncClient(
        base_url=stack.platform_url,
        timeout=60,
        headers={"Authorization": f"Bearer {token}", "X-Resana-Org": org},
    )


async def ticket(
    http: httpx.AsyncClient, name: str, content_type: str, size: int
) -> dict[str, str]:
    res = await http.post(
        "/platform/v1/files", json={"name": name, "content_type": content_type, "size": size}
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def test_uploads_are_sniffed_signed_and_single_use(stack: Stack) -> None:
    async with await service(stack, stack.org) as http, httpx.AsyncClient(timeout=60) as raw:
        res = await http.post(
            "/platform/v1/files",
            json={"name": "tool.exe", "content_type": "application/x-msdownload", "size": 10},
        )
        assert res.status_code == 415
        res = await http.post(
            "/platform/v1/files",
            json={"name": "big.pdf", "content_type": "application/pdf", "size": 0},
        )
        assert res.status_code == 413

        photo = await ticket(http, "scan.pdf", "application/pdf", len(JPEG))
        tampered = photo["upload_url"].replace("sig=", "sig=x")
        assert (await raw.put(tampered, content=JPEG)).status_code == 403
        assert (await raw.put(photo["upload_url"], content=b"")).status_code in (400, 422)
        assert (await raw.put(photo["upload_url"], content=JPEG)).status_code == 204
        assert (await raw.put(photo["upload_url"], content=JPEG)).status_code == 409
        info = (await http.get(f"/platform/v1/files/{photo['file_id']}")).json()
        assert info["content_type"] == "image/jpeg"
        link = (
            await http.get(f"/platform/v1/files/{photo['file_id']}/url", params={"ttl": 60})
        ).json()["url"]
        res = await raw.get(link)
        assert res.status_code == 200
        assert res.headers["content-disposition"].startswith("inline")
        assert res.content == JPEG

        sticker = await ticket(http, "sticker.webp", "image/webp", len(WEBP))
        assert (await raw.put(sticker["upload_url"], content=WEBP)).status_code == 204
        assert (await http.get(f"/platform/v1/files/{sticker['file_id']}")).json()[
            "content_type"
        ] == "image/webp"

        junk = await ticket(http, "junk.pdf", "application/pdf", 64)
        res = await raw.put(junk["upload_url"], content=b"\x00\x01\x02binary" * 4)
        assert res.status_code == 415

        pending = await ticket(http, "later.pdf", "application/pdf", 64)
        link = (await http.get(f"/platform/v1/files/{pending['file_id']}/url")).json()["url"]
        assert (await raw.get(link)).status_code == 409
        async with stack.prt.sessionmaker() as session, session.begin():
            await session.execute(
                update(StoredFile)
                .where(StoredFile.id == pending["file_id"])
                .values(upload_expires_at=datetime.now(UTC) - timedelta(minutes=1))
            )
        res = await raw.put(pending["upload_url"], content=b"%PDF-1.4 late")
        assert res.status_code == 410

        outsider = await stack.as_platform_user("parisa", org=stack.other_org)
        res = await outsider.get(f"/platform/v1/files/{photo['file_id']}")
        assert res.status_code in (403, 404)

        assert (await http.delete(f"/platform/v1/files/{photo['file_id']}")).status_code == 204
        assert (await http.get(f"/platform/v1/files/{photo['file_id']}")).status_code == 404
        assert (await http.get("/platform/v1/files/file_missing")).status_code == 404
