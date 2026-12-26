import hashlib
import hmac
import json
from typing import Any

import pytest
from api_harness import Factory, Stack, User, free_port, serve_in_thread
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def receiver() -> tuple[Starlette, list[dict[str, Any]]]:
    seen: list[dict[str, Any]] = []

    async def hook(request: Request) -> Response:
        seen.append({"headers": dict(request.headers), "body": await request.body()})
        return Response(status_code=204)

    return Starlette(routes=[Route("/hook", hook, methods=["POST"])]), seen


def signed(secret: str, delivery: dict[str, Any]) -> bool:
    parts = dict(p.split("=", 1) for p in delivery["headers"]["resana-signature"].split(","))
    expected = hmac.new(
        secret.encode(), f"{parts['t']}.".encode() + delivery["body"], hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])


async def staff_ops(stack: Stack, person: str = "admin") -> User:
    token = await stack._authorize(
        stack.people[person],
        "kadr-web",
        "openid profile email kadr.ops",
        secret="kadr-web-dev-secret",
    )
    return User(stack.client, {"Authorization": f"Bearer {token}"})


async def test_webhooks_deliver_signed_events(stack: Stack, factory: Factory) -> None:
    app, seen = receiver()
    port = free_port()
    server, thread = serve_in_thread(app, port)
    try:
        sara = await stack.as_user("sara")
        admin = await stack.as_user("leila")
        assert (await sara.get("/v1/webhooks")).status_code == 403
        url = f"http://127.0.0.1:{port}/hook"
        res = await admin.post("/v1/webhooks", json={"url": url, "events": ["kadr.everything"]})
        assert res.status_code == 422
        res = await admin.post(
            "/v1/webhooks", json={"url": url, "events": ["kadr.application.received"]}
        )
        assert res.status_code == 201, res.text
        sub = res.json()
        assert sub["secret"].startswith("whsec_")
        assert any(s["id"] == sub["id"] for s in (await admin.get("/v1/webhooks")).json()["items"])

        res = await admin.post(f"/v1/webhooks/{sub['id']}/test")
        assert res.status_code == 200, res.text
        await stack.settle()
        assert seen
        assert signed(sub["secret"], seen[-1])

        job = await factory.open_job(title="Webhook Listener Role")
        applied = await factory.apply(
            job["id"], name="Hooman Vafa", phone="09127775500", email="hooman.v@example.com"
        )
        await stack.settle()
        events = [
            d for d in seen if d["headers"].get("resana-event") == "kadr.application.received"
        ]
        assert events, await stack.platform_rows(
            "select event_type, status, error from platform.webhook_deliveries"
            " where subscription_id = :sub",
            sub=sub["id"],
        )
        payload = json.loads(events[-1]["body"])
        assert payload["data"]["application_id"] == applied["application_id"]
        assert all(signed(sub["secret"], d) for d in events)
        deliveries = (await admin.get(f"/v1/webhooks/{sub['id']}/deliveries")).json()["items"]
        assert any(d["outcome"] == "succeeded" and d["status"] == 204 for d in deliveries)
        assert (await admin.delete(f"/v1/webhooks/{sub['id']}")).status_code == 204
        assert all(s["id"] != sub["id"] for s in (await admin.get("/v1/webhooks")).json()["items"])
    finally:
        server.should_exit = True
        thread.join(timeout=5)


async def test_referral_links_and_external_referrals(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Account Manager")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/referral-links", json={"referrer_user_id": stack.uid("kian")}
    )
    assert res.status_code == 201, res.text
    link = res.json()
    assert link["url"].endswith(f"?ref={link['link_code']}")
    applied = await factory.apply(
        job["id"],
        name="Delaram Shams",
        phone="09127775511",
        email="delaram.s@example.com",
        referral_code=link["link_code"],
    )
    await stack.settle()
    detail = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert detail["source"]["type"] == "referral"
    assert detail["source"]["referrer_user_id"] == stack.uid("kian")

    res = await sara.post(
        "/v1/referrals",
        json={
            "job_id": job["id"],
            "referrer_user_id": stack.uid("ali"),
            "name": "Behnaz Kord",
            "email": "behnaz.k@example.com",
            "relationship": "former colleague",
            "external_ref": "moaref-1234",
        },
    )
    assert res.status_code == 201, res.text
    second = await factory.apply(
        job["id"],
        name="Darya Shams",
        phone="09127775512",
        email="darya.s@example.com",
        referral_code=link["link_code"],
    )
    await stack.settle()
    referrals = (await sara.get("/v1/referrals", params={"job_id": job["id"]})).json()["items"]
    sources = {r["source"] for r in referrals}
    assert {"kadr_link", "moaref"} <= sources
    shared = next(r for r in referrals if r["link_code"] == link["link_code"])
    assert shared["url"] == link["url"]
    assert shared["applies"] == 2
    assert shared["status"] == "link"
    people = {r["application_id"]: r for r in referrals if r["application_id"]}
    assert {applied["application_id"], second["application_id"]} <= set(people)
    assert people[second["application_id"]]["candidate_name"] == "Darya Shams"
    assert people[second["application_id"]]["referrer_name"]
    others = (await sara.get("/v1/referrals", params={"job_id": "job_missing"})).json()["items"]
    assert others == []
    viewer = await stack.as_user("amir")
    res = await viewer.post(
        f"/v1/jobs/{job['id']}/referral-links", json={"referrer_user_id": stack.uid("kian")}
    )
    assert res.status_code in (403, 404)


async def test_domains_versions_reports_and_org_export(stack: Stack, factory: Factory) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    domain = f"careers-{stack.run_id}.diginow.example"
    res = await admin.post("/v1/careers-site/domains", json={"domain": domain})
    assert res.status_code == 200, res.text
    instructions = res.json()
    assert instructions["domain"] == domain
    assert instructions["records"]
    assert (await admin.get(f"/v1/careers-site/domains/{domain}")).status_code == 200
    assert (await admin.delete(f"/v1/careers-site/domains/{domain}")).status_code == 204
    assert (await admin.get(f"/v1/careers-site/domains/{domain}")).status_code == 404
    assert (
        await admin.post("/v1/careers-site/domains", json={"domain": "not a domain"})
    ).status_code == 422

    await admin.post("/v1/careers-site/publish")
    versions = (await admin.get("/v1/careers-site/versions")).json()["items"]
    assert versions
    assert all("snapshot" not in v for v in versions)

    job = await factory.open_job(title="Reports Analyst")
    await factory.apply(
        job["id"], name="Ilia Sadri", phone="09127775522", email="ilia.s@example.com"
    )
    await stack.settle()
    durations = (await sara.get("/v1/reports/stage-durations", params={"job_id": job["id"]})).json()
    assert isinstance(durations["median_days_in_stage"], dict)
    team = (await sara.get("/v1/reports/team-activity")).json()
    assert team["interviews"] >= 0
    assert "scorecards_on_time_rate" in team
    offers = (await sara.get("/v1/reports/offers", params={"job_id": job["id"]})).json()
    assert offers["sent"] == 0
    assert offers["acceptance_rate"] is None

    export = (
        await sara.post(
            "/v1/exports", json={"kind": "applications_csv", "filters": {"job_id": job["id"]}}
        )
    ).json()
    status = (await sara.get(f"/v1/exports/{export['id']}")).json()
    assert status["row_count"] == 1
    assert status["kind"] == "applications_csv"
    assert (await admin.post("/v1/privacy/org-export")).status_code == 403
    owner = await stack.as_user("negar")
    res = await owner.post("/v1/privacy/org-export")
    assert res.status_code == 200, res.text
    whole = res.json()
    assert whole["download_url"].endswith("/download")
    download = await owner.get(whole["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/json")
    archive = download.json()
    assert archive["format"] == "kadr-org-archive/1"
    assert archive["org"]["id"] == stack.org
    assert any(j["id"] == job["id"] for j in archive["jobs"])
    assert any(c["candidate"]["name"] == "Ilia Sadri" for c in archive["candidates"])
    assert whole["row_count"] == len(archive["candidates"])
    imports = (await sara.get("/v1/imports")).json()
    assert "items" in imports


async def test_ops_needs_a_staff_token(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Ops Visibility Role")
    await factory.apply(
        job["id"], name="Sina Ghiasi", phone="09127775533", email="sina.g@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    assert (await sara.get(f"/v1/ops/tenants/{stack.org}/health")).status_code == 403
    pretender = await staff_ops(stack, "sara")
    assert (await pretender.get(f"/v1/ops/tenants/{stack.org}/health")).status_code == 403

    ops = await staff_ops(stack)
    health = (await ops.get(f"/v1/ops/tenants/{stack.org}/health")).json()
    assert health["tenant_id"] == stack.org
    assert "failed_publications" in health
    res = await ops.post(f"/v1/ops/tenants/{stack.org}/reindex")
    assert res.status_code == 200, res.text
    assert res.json()["reindexed"] >= 1
    metrics = (await ops.get("/v1/ops/screening/metrics")).json()
    assert "band_distribution" in metrics

    pubs = (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
    careers = next(p for p in pubs if p["channel"] == "careers")
    assert (await ops.post(f"/v1/ops/publications/{careers['id']}/replay")).status_code == 409
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "resana"}]}
    )
    marketplace = next(p for p in res.json()["publications"] if p["channel"] == "resana")
    await stack.settle()
    res = await ops.post(f"/v1/ops/publications/{marketplace['id']}/replay")
    assert res.json()["status"] == "queued"
    await stack.settle()
    again = next(
        p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
        if p["id"] == marketplace["id"]
    )
    assert again["status"] == "published"
    assert (await ops.post("/v1/ops/publications/pub_missing/replay")).status_code == 404

    res = await ops.put(
        "/v1/ops/holidays/1406",
        json=[{"date": "2027-03-21", "title": "Nowruz"}, {"date": "2027-03-22", "title": "Nowruz"}],
    )
    assert res.json() == {"jalali_year": 1406, "count": 2}
    official = (await sara.get("/v1/holidays", params={"year": 1406})).json()["items"]
    assert any(h["title"] == "Nowruz" and h["source"] == "official" for h in official)

    parisa = await stack.as_user("parisa", org=stack.other_org)
    site = (await parisa.get("/v1/careers-site")).json()
    await parisa.post("/v1/careers-site/publish")
    assert (await stack.public().get(f"/v1/public/sites/{site['slug']}")).status_code == 200
    res = await ops.post(f"/v1/ops/careers-sites/{site['slug']}/suspend")
    assert res.json()["suspended"] is True
    assert (await stack.public().get(f"/v1/public/sites/{site['slug']}")).status_code in (
        404,
        410,
        451,
    )
    res = await ops.post(f"/v1/ops/careers-sites/{site['slug']}/restore")
    assert res.json()["suspended"] is False
    assert (await stack.public().get(f"/v1/public/sites/{site['slug']}")).status_code == 200
    assert (await ops.post("/v1/ops/careers-sites/no-such-site/suspend")).status_code == 404
