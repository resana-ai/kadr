import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import text

from kadr_api.db import system_session

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_two_senders_send_once_and_hold_no_row_while_core_answers(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = await factory.open_job(title="Slow Core Role")
    applied = await factory.apply(
        job["id"], name="Parisa Nouri", phone="09126667711", email="parisa.n@example.com"
    )
    await factory.flush_messages()
    sara = await stack.as_user("sara")
    path = f"/v1/applications/{applied['application_id']}/messages"
    res = await sara.post(
        path,
        json={
            "kind": "custom",
            "channels": ["email"],
            "subject": "One question",
            "body": "Which day suits you?",
        },
    )
    assert res.status_code in (200, 201, 202), res.text
    platform = stack.app.state.platform
    real = platform.send_message
    sends: list[str] = []
    changed: list[int] = []

    async def slow(org_id: str, **order: Any) -> Any:
        if order["subject"] != "One question":
            return await real(org_id, **order)
        sends.append(order["idempotency_key"])
        async with asyncio.timeout(5), system_session(stack.app.state.sessionmaker) as session:
            touched = await session.execute(
                text("UPDATE kadr_api.candidate_messages SET error = NULL WHERE id = :id"),
                {"id": order["idempotency_key"]},
            )
        changed.append(int(getattr(touched, "rowcount", 0)))
        return await real(org_id, **order)

    monkeypatch.setattr(platform, "send_message", slow)
    later = datetime.now(UTC) + timedelta(days=3)
    await asyncio.gather(*(stack.run_job("dispatch_messages", later) for _ in range(3)))
    assert len(sends) == 1
    assert changed == [1]
    items = (await sara.get(path)).json()["items"]
    [message] = [m for m in items if m["subject"] == "One question"]
    assert message["status"] == "sent"
