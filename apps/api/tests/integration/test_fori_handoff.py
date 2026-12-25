from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select
from test_ecosystem_partners import _token

from kadr_api.db import tenant_session
from kadr_api.models import Activity, Application
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_fori_handoff_accepts_only_the_granted_fields(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job("sara", title="Front desk")
    token = await _token(stack, "fori-api", "kadr.transfers:write")
    headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": stack.org}
    source = {"product": "fori", "ref": new_id("app")}
    candidate = {"name": "باران توکلی", "phone": "+989120000067"}
    body: dict[str, Any] = {
        "job_id": job["id"],
        "source": source,
        "candidate": candidate,
        "consent_basis": "grant:grt_01QA29",
    }
    route = "/v1/transfers"
    for grant in (None, "", "grant:grt_", "grant:grt_  ", "grant:grt_ref/other"):
        rejected = await stack.client.post(
            route, json={**body, "consent_basis": grant}, headers=headers
        )
        assert rejected.status_code == 403
    for change in (
        {"source": {**source, "ref": ""}},
        {"source": {**source, "note": "private"}},
        {"candidate": {"name": candidate["name"]}},
        {"candidate": {"name": candidate["name"], "email": "private@example.test"}},
        {"candidate": {**candidate, "phone": " "}},
        {"candidate": {**candidate, "name": "  "}},
        {"candidate": {**candidate, "email": "private@example.test"}},
        {"candidate": {**candidate, "city": "Tehran"}},
        {"candidate": {**candidate, "links": []}},
        {"candidate": {**candidate, "memo": "private"}},
        {"memo": "private"},
    ):
        rejected = await stack.client.post(route, json={**body, **change}, headers=headers)
        assert rejected.status_code == 422
        assert candidate["phone"] not in rejected.text
        assert "private" not in rejected.text
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        assert (
            await session.scalar(select(Application.id).where(Application.job_id == job["id"]))
            is None
        )
    first = await stack.client.post(route, json=body, headers=headers)
    assert first.status_code == 201
    assert not first.json()["duplicate"]
    replay = await stack.client.post(route, json=body, headers=headers)
    assert replay.status_code == 201
    assert replay.json()["duplicate"]
    assert replay.json()["application_id"] == first.json()["application_id"]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        sources = list(
            await session.scalars(
                select(Activity.meta).where(
                    Activity.application_id == first.json()["application_id"],
                    Activity.kind == "application.transferred_in",
                )
            )
        )
        assert sources == [{**source, "basis": body["consent_basis"]}]
