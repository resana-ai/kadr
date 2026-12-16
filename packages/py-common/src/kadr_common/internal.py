from typing import Any, Self

import httpx

from kadr_common.paths import segment
from kadr_common.platform import PlatformClient


class InternalApiError(Exception):
    def __init__(self, status: int, body: Any) -> None:
        super().__init__(f"kadr-api internal call failed: {status}")
        self.status = status
        self.body = body


def seg(value: object) -> str:
    found = segment(value)
    if found is None:
        raise InternalApiError(404, "not an identifier")
    return found


class InternalClient:
    def __init__(
        self,
        base_url: str,
        platform: PlatformClient,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/internal/v1", timeout=10.0, transport=transport
        )
        self._platform = platform

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def call(
        self, method: str, path: str, *, json: Any = None, idempotency_key: str | None = None
    ) -> Any:
        headers = {"Authorization": f"Bearer {await self._platform.service_token()}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        res = await self._http.request(method, path, json=json, headers=headers)
        if res.status_code >= 400:
            try:
                body = res.json()
            except ValueError:
                body = res.text
            raise InternalApiError(res.status_code, body)
        return res.json() if res.content else None

    async def get(self, path: str) -> Any:
        return await self.call("GET", path)

    async def post(self, path: str, json: Any, *, idempotency_key: str | None = None) -> Any:
        return await self.call("POST", path, json=json, idempotency_key=idempotency_key)
