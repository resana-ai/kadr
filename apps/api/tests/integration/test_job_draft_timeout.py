import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Stack
from test_job_draft import NOTES, WRITTEN, ask, model, silent, writes

from kadr_api.services import drafting

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_generation_timeout_does_not_lose_work_or_hold_a_ten_minute_lease(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drafting, "DRAFT_TIMEOUT_SECONDS", 0.25)
    model(stack, monkeypatch, silent)
    made = await ask(stack, "Customer support specialist")
    person = await stack.as_user("sara")
    path = f"/v1/jobs/{made['job_id']}"
    now = datetime.now(UTC)
    assert await asyncio.wait_for(stack.run_job("job_drafts", now), 4) == 0
    assert (await person.get(path)).json()["description_en"] == NOTES
    assert await stack.run_job("job_drafts", now + timedelta(seconds=30)) == 0
    model(stack, monkeypatch, writes)
    assert await stack.run_job("job_drafts", now + timedelta(seconds=70)) == 1
    result = (await person.get(path)).json()
    assert result["description_en"] == WRITTEN
    assert result["status"] == "draft"
