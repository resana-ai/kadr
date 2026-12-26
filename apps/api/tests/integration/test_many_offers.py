from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import event

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@contextmanager
def counted(stack: Stack) -> Iterator[list[str]]:
    seen: list[str] = []
    engine = stack.app.state.sessionmaker.kw["bind"].sync_engine

    def note(_: Any, __: Any, statement: str, *___: Any) -> None:
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", note)


async def test_more_offers_ask_the_database_no_more_often(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    counts = []
    for number in range(3):
        job = await factory.open_job(title=f"Counted Offer Role {number}")
        applied = await factory.apply(
            job["id"],
            name=f"Counted Person {number}",
            phone=f"0912999{number:04}",
            email=f"counted.{number}@example.com",
        )
        app_id = applied["application_id"]
        stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
        await sara.post(
            f"/v1/applications/{app_id}/move",
            json={"to_stage_id": next(s["id"] for s in stages if s["category"] == "offer")},
        )
        made = await sara.post(
            f"/v1/applications/{app_id}/offers",
            json={
                "salary": {"amount": 500_000_000, "currency": "IRR"},
                "start_date": "2027-02-01",
            },
        )
        assert made.status_code == 201, made.text
        with counted(stack) as seen:
            listed = (await sara.get("/v1/offers")).json()["items"]
        one = (await sara.get(f"/v1/offers/{made.json()['id']}")).json()
        assert next(o for o in listed if o["id"] == one["id"]) == one
        counts.append(len(seen))
    assert counts[0] == counts[2], counts
