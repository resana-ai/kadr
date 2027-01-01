import asyncio
from typing import Any

import pytest
from api_harness import Stack
from sqlalchemy import event

from kadr_api.db import tenant_session
from kadr_api.models import UserSettings
from kadr_api.services.org import DEFAULT_USER_SETTINGS

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_parallel_first_visits_keep_the_saved_view(stack: Stack) -> None:
    """Keep the first insert uncommitted until a real panel request reaches its insert."""
    person = await stack.signup("prefs", "Sam Reed")
    org = await stack.create_org(person, "همکار", "Colleagues")
    await stack.settle()
    user = await stack.as_user("prefs", org=org)
    assert (await user.get("/v1/members")).status_code == 200
    sessionmaker = stack.app.state.sessionmaker
    engine = sessionmaker.kw["bind"].sync_engine
    attempted = asyncio.Event()

    def observe(_: Any, __: Any, statement: str, *___: Any) -> None:
        if statement.startswith("INSERT INTO kadr_api.user_settings "):
            attempted.set()

    saved = {**DEFAULT_USER_SETTINGS, "default_view": "list"}
    async with asyncio.TaskGroup() as group, tenant_session(sessionmaker, org) as session:
        session.add(
            UserSettings(id=f"{org}:{person.id}", tenant_id=org, user_id=person.id, data=saved)
        )
        await session.flush()
        event.listen(engine, "before_cursor_execute", observe)
        try:
            first = group.create_task(user.get("/v1/me/settings"))
            await asyncio.wait_for(attempted.wait(), timeout=10)
        finally:
            event.remove(engine, "before_cursor_execute", observe)
    assert first.result().status_code == 200
    assert first.result().json() == saved

    responses = await asyncio.gather(
        user.patch("/v1/me/settings", json={"theme": "dark"}),
        user.patch("/v1/me/settings", json={"calendar": "jalali"}),
        user.get("/v1/me"),
    )
    assert all(response.status_code == 200 for response in responses)
    expected = {**saved, "theme": "dark", "calendar": "jalali"}
    assert (await user.get("/v1/me/settings")).json() == expected
    assert (await user.get("/v1/me")).json()["settings"] == expected
