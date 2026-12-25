from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import Factory, Stack
from sqlalchemy import delete
from test_mcp import _agent

from kadr_api.db import tenant_session
from kadr_api.models import ImportBatch, Offer
from kadr_api.services.crypto import seal
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
async def history_jobs(stack: Stack) -> AsyncIterator[list[str]]:
    jobs: list[str] = []
    yield jobs
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        await db.execute(delete(ImportBatch).where(ImportBatch.job_id.in_(jobs)))
        await db.execute(delete(Offer).where(Offer.job_id.in_(jobs)))


async def test_import_history_filters_before_paging_and_redacts_sources(
    stack: Stack, factory: Factory, history_jobs: list[str]
) -> None:
    job = await factory.open_job(title="کارشناس ۴۲", title_en="Quartz 42")
    private = await factory.open_job(user="leila", title="Quartz 42 private")
    history_jobs.extend([job["id"], private["id"]])
    sara = await stack.as_user("sara")
    stamp = datetime.now(UTC)
    expected: list[str] = []
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        for i in range(107):
            batch_id = new_id("imp")
            db.add(
                ImportBatch(
                    id=batch_id,
                    tenant_id=stack.org,
                    job_id=job["id"] if i else private["id"],
                    kind="zip",
                    file_id=new_id("file"),
                    status="done",
                    total=500,
                    succeeded=500,
                    failed=0,
                    errors=[{"row": 0, "code": "limit", "file": "private-scan.pdf"}],
                    requested_by=stack.uid("sara" if i else "leila"),
                    created_at=stamp,
                )
            )
            if i:
                expected.append(batch_id)
        for status in ("running", "completed"):
            db.add(
                ImportBatch(
                    id=new_id("imp"),
                    tenant_id=stack.org,
                    job_id=job["id"],
                    kind="csv",
                    status=status,
                    requested_by=stack.uid("sara"),
                    created_at=stamp + timedelta(seconds=1),
                )
            )
    expected.sort(reverse=True)
    query = {"q": "quartz ۴۲", "file_type": "zip", "status": "attention"}
    first = (await sara.get("/v1/imports", params=query)).json()
    assert first["total"] == 106
    assert first["next_cursor"] == "100"
    assert [row["id"] for row in first["items"]] == expected[:100]
    assert first["items"][0]["job_title_en"] == "Quartz 42"
    assert first["items"][0]["errors"][0]["file"] == "private-scan.pdf"
    tail = await sara.get("/v1/imports", params={**query, "cursor": "100", "q": "كارشناس 42"})
    assert [row["id"] for row in tail.json()["items"]] == expected[100:]
    assert tail.json()["next_cursor"] is None
    for phase in ("active", "complete"):
        out = await sara.get(
            "/v1/imports", params={"q": "quartz 42", "file_type": "csv", "status": phase}
        )
        assert out.json()["total"] == 1
    admin = await stack.as_user("negar")
    assert (await admin.get("/v1/imports", params=query)).json()["total"] == 107
    app = await stack.as_user("sara", actor="agent")
    for path in ("/v1/imports", "/v1/imports/" + expected[0]):
        res = await app.get(path)
        assert res.status_code == 200
        assert "private-scan.pdf" not in res.text
    mcp = await _agent(stack)
    tool = "list_company_records"
    first = await mcp.call(tool, kind="imports", **query)
    assert first["total"] == 106
    assert first["next_cursor"] == "20"
    assert [row["id"] for row in first["items"]] == expected[:20]
    assert first["items"][0]["issue_count"] == 1
    assert "errors" not in first["items"][0]
    for page in ({"cursor": "100"}, {"rows_from": 101}):
        last = await mcp.call(tool, kind="imports", **query, **page)
        assert "more" not in last
        assert last["next_cursor"] is None
        assert [row["id"] for row in last["items"]] == expected[100:]
    assert "error" in await mcp.call(tool, kind="tags", **query)
    assert "error" in await mcp.call(tool, kind="imports", cursor="1", rows_from=2)
    assert "error" in await (await _agent(stack, "ali")).call(tool, kind="imports")
    cutoff = (await sara.get("/v1/imports", params=query)).json()["items"][0]["created_at"]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        db.add(
            ImportBatch(
                id=new_id("imp"),
                tenant_id=stack.org,
                job_id=job["id"],
                kind="zip",
                status="failed",
                requested_by=stack.uid("sara"),
                created_at=stamp + timedelta(seconds=5),
            )
        )
    fresh = (await sara.get("/v1/imports", params=query)).json()
    assert fresh["total"] == 107
    steady = (
        await sara.get("/v1/imports", params={**query, "through": cutoff, "cursor": "100"})
    ).json()
    assert steady["total"] == 106
    assert [row["id"] for row in steady["items"]] == expected[100:]


async def test_offer_history_boundaries_blind_review_and_agent_pages(
    stack: Stack, factory: Factory, history_jobs: list[str]
) -> None:
    job = await factory.open_job(title="دفتر طراحی ۷", title_en="Quartz 7")
    private = await factory.open_job(user="leila", title="Quartz 7 confidential")
    history_jobs.extend([job["id"], private["id"]])
    sara = await stack.as_user("sara")
    stamp = datetime.now(UTC)
    expected: list[str] = []
    hidden = ""
    for role, job_id, label in (
        ("sara", job["id"], "visible"),
        ("sara", job["id"], "blind"),
        ("leila", private["id"], "private"),
    ):
        api = await stack.as_user(role)
        made = await api.post(
            f"/v1/jobs/{job_id}/applications",
            json={"name": f"History {label}", "email": f"{label}@example.org"},
        )
        assert made.status_code == 201, made.text
        app = made.json()["application_id"]
        stages = (await api.get(f"/v1/jobs/{job_id}/pipeline")).json()["stages"]
        category = "screen" if label == "blind" else "offer"
        stage = next(s for s in stages if s["category"] == category)
        if category == "screen":
            assert stage["anonymous"]
            hidden = app
        moved = await api.post(f"/v1/applications/{app}/move", json={"to_stage_id": stage["id"]})
        assert moved.is_success, moved.text
        async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
            for _ in range(209 if label == "visible" else 1):
                offer_id = new_id("ofr")
                db.add(
                    Offer(
                        id=offer_id,
                        tenant_id=stack.org,
                        job_id=job_id,
                        application_id=app,
                        status="declined",
                        compensation_enc=seal(
                            stack.org,
                            {"amount": 500_000_000, "currency": "IRR", "period": "monthly"},
                        ),
                        employment_type="full_time",
                        start_date="2027-01-01",
                        created_by=stack.uid(role),
                        created_at=stamp,
                        expires_at=stamp + timedelta(days=1),
                    )
                )
                if label == "visible":
                    expected.append(offer_id)
    expected.sort(reverse=True)
    query = {"q": "quartz ۷", "status": "expired,declined"}
    first = (await sara.get("/v1/offers", params=query)).json()
    assert first["total"] == 209
    assert first["next_cursor"] == "200"
    assert [item["id"] for item in first["items"]] == expected[:200]
    assert all(item["candidate_name"] == "History visible" for item in first["items"])
    last = await sara.get("/v1/offers", params={**query, "q": "طراحي 7", "cursor": "200"})
    assert [item["id"] for item in last.json()["items"]] == expected[200:]
    assert last.json()["next_cursor"] is None
    for size in (1, 25):
        chunk = await sara.get("/v1/offers", params={**query, "limit": size, "cursor": "197"})
        assert [item["id"] for item in chunk.json()["items"]] == expected[197 : 197 + size]
    filtered = await sara.get("/v1/offers", params={**query, "job_id": private["id"]})
    assert filtered.json() == {"items": [], "total": 0, "next_cursor": None}
    mcp = await _agent(stack)
    args = {"status": "declined", "q": "QUARTZ 7"}
    middle = await mcp.call("list_offers", rows_from=198, limit=3, **args)
    assert "rows_from=201" in middle["more"]
    assert middle["total"] == 209
    assert [row["offer_id"] for row in middle["items"]] == expected[197:200]
    tail = await mcp.call("list_offers", rows_from=201, **args)
    assert [row["offer_id"] for row in tail["items"]] == expected[200:]
    assert "more" not in tail
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as db:
        db.add(
            Offer(
                id=new_id("ofr"),
                tenant_id=stack.org,
                job_id=job["id"],
                application_id=first["items"][0]["application_id"],
                status="declined",
                compensation_enc=seal(
                    stack.org, {"amount": 500_000_000, "currency": "IRR", "period": "monthly"}
                ),
                employment_type="full_time",
                start_date="2027-01-01",
                created_by=stack.uid("sara"),
                created_at=stamp + timedelta(seconds=5),
                expires_at=stamp + timedelta(days=1),
            )
        )
    assert (await sara.get("/v1/offers", params=query)).json()["total"] == 210
    steady = (
        await sara.get(
            "/v1/offers",
            params={**query, "through": first["items"][0]["created_at"], "cursor": "200"},
        )
    ).json()
    assert steady["total"] == 209
    assert [row["id"] for row in steady["items"]] == expected[200:]
    reveal = await sara.post(
        f"/v1/applications/{hidden}/reveal-identity",
        json={"reason": "Review the offer with the authorized recruiter"},
    )
    assert reveal.status_code == 200
    assert (await sara.get("/v1/offers", params=query)).json()["total"] == 211
    assert (await mcp.call("list_offers", **args))["total"] == 211


@pytest.mark.parametrize("route", ["/v1/imports", "/v1/offers"])
async def test_history_invalid_and_stale_pages_are_predictable(
    stack: Stack, factory: Factory, route: str
) -> None:
    await factory.open_job()
    sara = await stack.as_user("sara")
    for bad in (
        {"limit": "0"},
        {"cursor": "-1"},
        {"q": "q" * 121},
        {"status": "lost"},
        {"through": "2026-12-29T12:00:00"},
        {"through": "invalid"},
    ):
        assert (await sara.get(route, params=bad)).status_code == 422
    for params in ({"cursor": "999999999", "q": "NoSuchRole28"}, {"q": "% _"}):
        assert (await sara.get(route, params=params)).json() == {
            "items": [],
            "next_cursor": None,
            "total": 0,
        }
