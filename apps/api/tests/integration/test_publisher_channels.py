import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack, User, free_port, serve_in_thread
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from kadr_publisher.handler import CareersCache

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def market(stack: Stack, ref: str) -> dict[str, Any]:
    rows = await stack.platform_rows(
        "select title, status from platform.market_jobs where id = :id", id=ref
    )
    return rows[0]


async def resana_posting(sara: User, job_id: str) -> dict[str, Any]:
    items = (await sara.get(f"/v1/jobs/{job_id}/publications")).json()["items"]
    return next(p for p in items if p["channel"] == "resana")


async def test_marketplace_listing_follows_the_job(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Marketplace Sync Role")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "resana"}]}
    )
    assert res.status_code == 201, res.text
    await stack.settle()
    posting = await resana_posting(sara, job["id"])
    ref = posting["external_ref"]
    assert await market(stack, ref) == {"title": "Marketplace Sync Role", "status": "published"}

    async def metadata() -> dict[str, Any]:
        return (
            await stack.platform_rows(
                "select skills, salary_visible, salary_min, salary_max, status "
                "from platform.market_jobs where id = :id",
                id=ref,
            )
        )[0]

    assert await metadata() == {
        "skills": ["python", "postgresql", "kubernetes"],
        "salary_visible": True,
        "salary_min": 600_000_000,
        "salary_max": 900_000_000,
        "status": "published",
    }
    current = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    res = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"title": "Marketplace Sync Lead"},
        headers={"If-Match": f'"{current["version"]}"'},
    )
    assert res.status_code == 200, res.text
    await stack.settle()
    assert (await market(stack, ref))["title"] == "Marketplace Sync Lead"

    await sara.post(f"/v1/jobs/{job['id']}/pause")
    await stack.settle()
    assert (await market(stack, ref))["status"] == "paused"
    path = f"/v1/jobs/{job['id']}"
    current = (await sara.get(path)).json()
    changed = await sara.patch(
        path,
        json={
            "salary": {"min": {"amount": 700_000_000, "currency": "IRR"}, "visible": False},
            "criteria": [
                {"text": "Read production traces", "skill_ref": "tracing"},
                {"text": "Investigate trace propagation", "skill_ref": "tracing"},
            ],
        },
        headers={"If-Match": f'"{current["version"]}"'},
    )
    assert changed.status_code == 200
    await stack.settle()
    hidden = await metadata()
    assert hidden["salary_visible"] is False
    assert hidden["salary_min"] is None
    assert hidden["salary_max"] is None
    assert hidden["skills"] == ["python", "postgresql", "kubernetes"]
    assert hidden["status"] == "paused"
    assert (await sara.post(path + "/criteria/confirm")).status_code == 200
    await stack.settle()
    updated = await metadata()
    assert updated["skills"] == ["tracing"]
    assert updated["status"] == "paused"
    await sara.post(f"/v1/jobs/{job['id']}/resume")
    await stack.settle()
    assert (await market(stack, ref))["status"] == "published"

    assert (await sara.post(f"/v1/publications/{posting['id']}/retry")).status_code == 409
    res = await sara.post(
        f"/v1/publications/{posting['id']}/mark-posted", json={"url": "https://example.com/x"}
    )
    assert res.status_code == 409
    res = await sara.delete(f"/v1/publications/{posting['id']}")
    assert res.status_code in (200, 204), res.text
    await stack.settle()
    assert (await resana_posting(sara, job["id"]))["status"] == "removed"
    assert (await market(stack, ref))["status"] == "closed"


async def test_scheduled_and_guided_postings(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Scheduled Marketplace Role")
    sara = await stack.as_user("sara")
    publisher = stack.workers["publisher"]
    later = datetime.now(UTC) + timedelta(days=2)
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={
            "channels": [
                {"channel": "resana", "scheduled_at": later.isoformat()},
                {"channel": "jobinja", "mode": "guided_manual"},
            ]
        },
    )
    assert res.status_code == 201, res.text
    await stack.settle()
    posting = await resana_posting(sara, job["id"])
    assert posting["status"] == "scheduled"
    assert posting["id"] in publisher.scheduled

    later = later + timedelta(hours=3)
    res = await sara.patch(
        f"/v1/publications/{posting['id']}", json={"scheduled_at": later.isoformat()}
    )
    assert res.status_code == 200, res.text
    await stack.settle()
    publisher.scheduled.clear()
    await publisher.load_scheduled()
    assert publisher.scheduled[posting["id"]] == later
    assert await publisher.run_due(later - timedelta(minutes=5)) == 0
    assert await publisher.run_due(later + timedelta(minutes=1)) >= 1
    await stack.settle()
    live = await resana_posting(sara, job["id"])
    assert live["status"] == "published"
    assert (await market(stack, live["external_ref"]))["status"] == "published"
    res = await sara.patch(
        f"/v1/publications/{posting['id']}", json={"scheduled_at": later.isoformat()}
    )
    assert res.status_code == 409
    assert await publisher.refresh_stats() == 0

    guided = next(
        p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
        if p["channel"] == "jobinja"
    )
    res = await sara.patch(
        f"/v1/publications/{guided['id']}",
        json={"variant_text": "We are hiring a scheduled marketplace role", "cost_amount": 0},
    )
    assert res.status_code == 200, res.text
    assert guided["tracking_url"] in res.json()["manual_kit"]["text"]
    res = await sara.post(
        f"/v1/publications/{guided['id']}/mark-posted",
        json={"url": "https://jobinja.ir/companies/diginow/jobs/123"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "published"


async def test_careers_pages_are_revalidated_with_a_signature(
    stack: Stack, factory: Factory
) -> None:
    seen: list[dict[str, Any]] = []

    async def hook(request: Request) -> Response:
        seen.append({"headers": dict(request.headers), "body": await request.body()})
        return Response(status_code=200)

    port = free_port()
    server, thread = serve_in_thread(
        Starlette(routes=[Route("/api/revalidate", hook, methods=["POST"])]), port
    )
    publisher = stack.workers["publisher"]
    original = publisher.careers
    secret = "careers-revalidation-secret-for-tests"
    publisher.careers = CareersCache(f"http://127.0.0.1:{port}/api/revalidate", secret)
    try:
        admin = await stack.as_user("leila")
        slug = (await admin.get("/v1/careers-site")).json()["slug"]
        await admin.post("/v1/careers-site/publish")
        await stack.settle()
        assert seen
        delivery = seen[-1]
        tags = json.loads(delivery["body"])["tags"]
        assert f"site:{slug}" in tags
        parts = dict(p.split("=", 1) for p in delivery["headers"]["kadr-signature"].split(","))
        expected = hmac.new(
            secret.encode(), f"{parts['t']}.".encode() + delivery["body"], hashlib.sha256
        ).hexdigest()
        assert hmac.compare_digest(expected, parts["v1"])
        before = len(seen)
        await factory.open_job(title="Revalidated Role")
        await stack.settle()
        assert len(seen) > before
        publisher.careers = CareersCache(f"http://127.0.0.1:{port}/missing", secret)
        assert await publisher.revalidate_careers(stack.org) is False
        assert await publisher.revalidate_careers("org_unknown") is False
    finally:
        publisher.careers = original
        server.should_exit = True
        thread.join(timeout=5)
