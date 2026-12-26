from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from kadr_api.errors import ProblemError
from kadr_api.services.allowance import checked_plan
from kadr_common.platform import Entitlements, PlatformError


def context(*results: Any) -> Any:
    return SimpleNamespace(
        tenant="org_test", platform=SimpleNamespace(entitlements=AsyncMock(side_effect=results))
    )


@pytest.mark.anyio
async def test_missing_and_unavailable_are_distinct_from_unlimited() -> None:
    ctx = context(
        Entitlements(plan="free", limits={}),
        PlatformError(503, "private detail"),
        TimeoutError(),
        Entitlements(plan="team", limits={"active_jobs": 0}),
        Entitlements(plan="enterprise", limits={"active_jobs": None}),
    )
    for _ in range(3):
        with pytest.raises(ProblemError) as blocked:
            await checked_plan(ctx, "active_jobs")
        assert blocked.value.status == 503
        assert blocked.value.slug == "platform-unavailable"
        assert "private detail" not in str(blocked.value)
    assert (await checked_plan(ctx, "active_jobs")).limits["active_jobs"] == 0
    assert (await checked_plan(ctx, "active_jobs")).limits["active_jobs"] is None
    assert [c.args for c in ctx.platform.entitlements.await_args_list] == [("org_test",)] * 5
