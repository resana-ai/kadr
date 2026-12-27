import asyncio
import json
from typing import Any, cast

import httpx
import pytest

from kadr_common.internal import InternalClient
from kadr_common.platform import PlatformClient
from kadr_screening.handler import Screening

pytestmark = pytest.mark.anyio


class Inputs:
    def __init__(self) -> None:
        self.results: list[dict[str, Any]] = []

    async def get(self, path: str) -> dict[str, Any]:
        return {
            "tenant_id": "org_work",
            "criteria_version": 3,
            "criteria_confirmed": True,
            "criteria": [{"criterion_id": "c", "text": "sales", "kind": "must", "weight": 1}],
            "resume_pages": ["Sales"],
        }

    async def post(self, path: str, payload: dict[str, Any]) -> None:
        self.results.append(payload)


@pytest.mark.parametrize("outcome", ["success", "model_down", "core_down"])
async def test_parallel_screeners_share_the_last_seat(outcome: str) -> None:
    inputs = Inputs()
    actions: list[str] = []
    taken = False

    def accept(request: httpx.Request) -> httpx.Response:
        nonlocal taken
        path = request.url.path
        if path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t"})
        assert request.headers["X-Resana-Org"] == "org_work"
        if path.endswith("/entitlements"):
            return httpx.Response(200, json={"plan": "limited", "limits": {}, "reserved": {}})
        if path.endswith("/usage/reservations"):
            assert json.loads(request.content)["quantity"] == 1
            assert request.headers["Idempotency-Key"].startswith("screen:")
            if outcome == "core_down":
                return httpx.Response(503)
            if taken:
                return httpx.Response(402, json={"code": "CORE_QUOTA_EXCEEDED"})
            taken = True
            actions.append("held")
            return httpx.Response(201, json={"id": "hold_1", "left": 1})
        if path.endswith("/match/score"):
            actions.append("matched")
            return httpx.Response(200, json={"score": 0.2})
        if path.endswith("/usage/reservations/hold_1"):
            assert request.method == "DELETE"
            actions.append("released")
            return httpx.Response(200, json={"freed": 1})
        assert path.endswith("/ai/chat/completions")
        if outcome == "model_down":
            return httpx.Response(503)
        return httpx.Response(
            200, json={"output": {"criteria": []}, "model_version": "m", "prompt_version": "p"}
        )

    async with PlatformClient(
        "http://core/platform/v1",
        client_id="kadr-screening",
        client_secret="test",
        token_url="http://core/oauth/token",
        transport=httpx.MockTransport(accept),
        retries=0,
    ) as platform:
        workers = [Screening(platform, cast(InternalClient, inputs)) for _ in range(2)]
        await asyncio.gather(
            *(worker.screen(f"app_{i}", reason="new") for i, worker in enumerate(workers))
        )
    statuses = sorted(r["status"] for r in inputs.results)
    if outcome == "core_down":
        assert not actions
        assert statuses == ["pending_ai", "pending_ai"]
    elif outcome == "model_down":
        assert actions == ["held", "matched", "released"]
        assert statuses == ["pending_ai", "pending_quota"]
    else:
        assert actions == ["held", "matched"]
        assert statuses == ["done", "pending_quota"]
        done = next(r for r in inputs.results if r["status"] == "done")
        assert done["reservation_id"] == "hold_1"
