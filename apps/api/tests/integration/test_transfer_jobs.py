import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import select
from test_ecosystem_partners import _token, _transfer

from kadr_api.db import tenant_session
from kadr_api.models import Activity, Application, Job
from kadr_api.services.org import search_compact_for
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_transfer_picker_searches_every_open_role_and_pages_tied_rows(stack: Stack) -> None:
    owner = await stack.as_user("negar")
    assert (await owner.get("/v1/jobs")).status_code == 200
    token = await _token(stack, "ahanroba-api", "kadr.transfers:write")
    headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": stack.org}
    route = "/v1/transfers/jobs"
    at = datetime.now(UTC)
    mark = new_id("job")
    ids = []

    def role(n: int, state: str, stamp: datetime) -> Job:
        title = f"{mark} مهندس نرم‌افزار ۲" if n == 0 else f"{mark} Support {n}"
        return Job(
            id=new_id("job"),
            tenant_id=stack.org,
            slug=f"{mark}-{n}",
            title=title,
            status=state,
            city="Yazd",
            created_at=stamp,
            owner_id="usr_search",
            created_by="usr_search",
            search_compact=search_compact_for(title, None),
        )

    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        for n in range(128):
            state = "draft" if n == 127 else "paused" if n == 0 else "open"
            row = role(n, state, at if n else at - timedelta(days=1))
            db.add(row)
            ids.append(row.id)
        private = role(1181, "open", at + timedelta(minutes=3))
        private.confidential = True
        private_id = private.id
        db.add(private)
    empty = await stack.client.get(route, params={"q": "%_"}, headers=headers)
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    private_match = await stack.client.get(route, params={"q": f"{mark} 1181"}, headers=headers)
    assert private_match.status_code == 200
    assert private_match.json()["items"] == []
    refused = await stack.client.post(
        "/v1/transfers", json=_transfer(private_id, "private"), headers=headers
    )
    assert refused.status_code == 404
    assert mark not in refused.text
    first = await stack.client.get(route, params={"q": mark}, headers=headers)
    assert first.status_code == 200, first.text
    assert len(first.json()["items"]) == 100
    assert first.json()["next_cursor"]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        db.add(role(150, "open", at + timedelta(minutes=1)))
    second = await stack.client.get(
        route, params={"cursor": first.json()["next_cursor"], "q": mark}, headers=headers
    )
    assert second.status_code == 200
    assert second.json()["next_cursor"] is None
    rows = first.json()["items"] + second.json()["items"]
    assert len(rows) == 127
    assert {r["id"] for r in rows} == set(ids[:-1])
    assert all(set(row) == {"id", "title", "city", "status"} for row in rows)
    query = {"q": f"{mark} مهندس 2", "limit": 1}
    found = (await stack.client.get(route, params=query, headers=headers)).json()
    assert [r["id"] for r in found["items"]] == [ids[0]]
    assert found["items"][0]["status"] == "paused"
    assert found["next_cursor"] is None
    for invalid in ({"q": "x" * 101}, {"limit": 0}, {"limit": 101}, {"cursor": "invalid"}):
        assert (await stack.client.get(route, params=invalid, headers=headers)).status_code in (
            400,
            422,
        )
    assert (await owner.get(route)).status_code == 403


async def test_partner_replays_do_not_edit_candidate_activity_or_combine_people(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job("sara", title="Parallel partner receipt")
    token = await _token(stack, "ahanroba-api", "platform kadr.transfers:write")
    headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": stack.org}
    path = "/v1/transfers"
    body = _transfer(job["id"], new_id("ref"))
    responses = await asyncio.gather(
        *(stack.client.post(path, json=body, headers=headers) for _ in range(3))
    )
    assert all(r.status_code == 201 for r in responses)
    [application_id] = {r.json()["application_id"] for r in responses}
    assert sum(r.json()["duplicate"] for r in responses) == 2
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        app = await db.get(Application, application_id)
        assert app
        assert app.extra_sources == []
        actions = list(
            await db.scalars(select(Activity.kind).where(Activity.application_id == application_id))
        )
        assert actions.count("application.transferred_in") == 1
        assert "application.updated_by_candidate" not in actions

    other = _transfer(job["id"], new_id("ref"))
    other["candidate"]["phone"] = "+989177000009"
    assert other["candidate"]["phone"] != body["candidate"]["phone"]
    second = await stack.client.post(path, json=other, headers=headers)
    assert second.status_code == 201
    assert not second.json()["duplicate"]
    other["candidate"]["email"] = body["candidate"]["email"]
    conflict = await stack.client.post(path, json=other, headers=headers)
    assert conflict.status_code == 409
    assert "contact-conflict" in conflict.text
    assert application_id not in conflict.text
    assert second.json()["candidate_id"] not in conflict.text
    other["candidate"]["email"] = "@unknown"
    assert (await stack.client.post(path, json=other, headers=headers)).status_code == 422
