from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree

import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

SITE = "/v1/public/sites/diginow"


async def _channels(stack: Stack) -> dict[str, dict]:
    sara = await stack.as_user("sara")
    return {c["channel"]: c for c in (await sara.get("/v1/channels")).json()["items"]}


async def _feed(stack: Stack, name: str, **headers: str) -> ElementTree.Element:
    res = await stack.public().get(f"{SITE}/feeds/{name}", headers=headers)
    assert res.status_code == 200, res.text
    return ElementTree.fromstring(res.text)


def _ids(root: ElementTree.Element, tag: str) -> list[str]:
    return [node.text or "" for node in root.findall(f"job/{tag}")]


async def test_a_board_reads_the_feed_and_its_applicants_are_attributed(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Payments Backend Developer")
    other = await factory.open_job(title="Office Coordinator")
    sara = await stack.as_user("sara")
    channels = await _channels(stack)
    feed = channels["jobinja"]["feed"]
    assert feed["format"] == "jobs-xml"
    assert feed["url"].endswith("/feeds/diginow/jobinja.xml")
    assert channels["quera"]["feed"]["url"].endswith("/feeds/diginow/quera.xml")
    assert channels["linkedin"]["feed"]["format"] == "linkedin"
    assert channels["careers"].get("feed") is None

    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "jobinja", "mode": "feed"}]},
    )
    assert res.status_code == 201, res.text
    posting = next(p for p in res.json()["publications"] if p["channel"] == "jobinja")
    assert posting["mode"] == "feed"
    assert posting["status"] == "published"
    assert posting["url"] == feed["url"]

    root = await _feed(stack, "jobinja.xml", **{"User-Agent": "JobinjaBot/2.1"})
    assert _ids(root, "referencenumber") == [job["id"]]
    listed = root.find("job")
    assert listed is not None
    assert (listed.findtext("title") or "") == "Payments Backend Developer"
    assert (listed.findtext("url") or "").endswith(f"/a/{posting['tracking_code']}")
    assert "<li>" in (listed.findtext("description") or "")
    assert other["id"] not in _ids(await _feed(stack, "jobvision.xml"), "referencenumber")

    data = (await stack.public().get(f"{SITE}/feeds/jobinja.json")).json()
    assert data["version"] == "resana.jobs.v1"
    assert [item["id"] for item in data["jobs"]] == [job["id"]]
    assert data["jobs"][0]["tracking_code"] == posting["tracking_code"]

    click = await stack.public().post(
        f"/v1/public/tracking/{posting['tracking_code']}/click", json={"visitor": "v1"}
    )
    assert click.status_code == 200, click.text
    assert click.json()["redirect"].endswith(f"?t={posting['tracking_code']}")
    applied = await factory.apply(
        job["id"],
        name="Parisa Moradi",
        phone="09121112233",
        email="parisa.moradi@example.com",
        tracking_code=posting["tracking_code"],
    )
    await stack.settle()
    app = (await sara.get(f"/v1/applications/{applied['application_id']}")).json()
    assert app["source"]["channel"] == "jobinja"
    stats = (await sara.get(f"/v1/publications/{posting['id']}")).json()["stats"]
    assert stats["clicks"] == 1
    assert stats["applies"] == 1

    overview = (await sara.get("/v1/feeds")).json()
    assert overview["available"] is True
    assert overview["rss"]["url"].endswith("/feeds/diginow/jobs.rss")
    boards = {b["board"]: b for b in overview["boards"]}
    assert boards["jobinja"]["jobs"] == 1
    assert boards["jobinja"]["reads"] == 2
    assert boards["jobinja"]["last_agent"]
    assert boards["jobinja"]["last_read_at"]
    assert boards["jobvision"]["jobs"] == 0
    assert boards["jobvision"]["reads"] == 1


async def test_feed_answers_conditional_requests_and_previews_are_not_reads(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Data Engineer")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "irantalent", "mode": "feed"}]},
    )
    assert res.status_code == 201, res.text
    before = {b["board"]: b for b in (await sara.get("/v1/feeds")).json()["boards"]}
    first = await stack.public().get(f"{SITE}/feeds/irantalent.xml?preview=true")
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("application/xml")
    assert first.headers["cache-control"] == "public, max-age=300"
    assert int(first.headers["x-feed-jobs"]) >= 1
    again = await stack.public().get(
        f"{SITE}/feeds/irantalent.xml?preview=true",
        headers={"If-None-Match": f'W/{first.headers["etag"]}, "other"'},
    )
    assert again.status_code == 304
    assert again.text == ""
    after = {b["board"]: b for b in (await sara.get("/v1/feeds")).json()["boards"]}
    assert after["irantalent"]["reads"] == before["irantalent"]["reads"]

    for name in ("irantalent.rss", "nope.xml", "jobs.xml"):
        assert (await stack.public().get(f"{SITE}/feeds/{name}")).status_code == 404
    assert (await stack.public().get("/v1/public/sites/no-such/feeds/jobs.rss")).status_code == 404

    rss = await stack.public().get(f"{SITE}/feeds/jobs.rss")
    assert rss.status_code == 200
    assert rss.headers["content-type"].startswith("application/rss+xml")
    channel = ElementTree.fromstring(rss.text).find("channel")
    assert channel is not None
    guids = [item.findtext("guid") for item in channel.findall("item")]
    assert job["id"] in guids


async def test_feed_follows_the_job_and_the_posting(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Support Specialist")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "feed"}]},
    )
    assert res.status_code == 201, res.text
    posting = next(p for p in res.json()["publications"] if p["channel"] == "karboom")

    async def listed() -> bool:
        return job["id"] in _ids(await _feed(stack, "karboom.xml"), "referencenumber")

    assert await listed()

    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "guided_manual"}]},
    )
    assert res.status_code == 409
    assert res.json()["reason"] == "published_in_other_mode"
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "careers", "mode": "feed"}]},
    )
    assert res.status_code == 409
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "resana"}]},
    )
    assert res.status_code in (409, 422)

    assert (await sara.post(f"/v1/jobs/{job['id']}/pause")).status_code == 200
    assert not await listed()
    assert (await sara.post(f"/v1/jobs/{job['id']}/resume")).status_code == 200
    assert await listed()

    res = await sara.patch(
        f"/v1/publications/{posting['id']}",
        json={"expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
    )
    assert res.status_code == 200, res.text
    assert not await listed()
    res = await sara.patch(
        f"/v1/publications/{posting['id']}",
        json={"expires_at": (datetime.now(UTC) + timedelta(days=20)).isoformat()},
    )
    assert res.status_code == 200, res.text
    assert await listed()

    res = await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "cancelled"})
    assert res.status_code == 200, res.text
    assert not await listed()
    state = (await sara.get(f"/v1/publications/{posting['id']}")).json()
    assert state["status"] == "removed"
    res = await sara.post(f"/v1/jobs/{job['id']}/reopen", json={})
    assert res.status_code == 200, res.text
    assert await listed()

    res = await sara.delete(f"/v1/publications/{posting['id']}")
    assert res.status_code in (200, 204), res.text
    assert not await listed()
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "guided_manual"}]},
    )
    assert res.status_code == 201, res.text
    assert res.json()["publications"][0]["status"] == "awaiting_manual"
    assert not await listed()


async def test_scheduled_feed_posting_goes_live_on_time(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="QA Engineer")
    sara = await stack.as_user("sara")
    later = datetime.now(UTC) + timedelta(hours=6)
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={
            "channels": [{"channel": "e-estekhdam", "mode": "feed"}],
            "scheduled_at": later.isoformat(),
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["publications"][0]["status"] == "scheduled"
    root = await _feed(stack, "e-estekhdam.xml")
    assert job["id"] not in _ids(root, "referencenumber")
    await stack.run_job("scheduled_careers", later + timedelta(minutes=1))
    root = await _feed(stack, "e-estekhdam.xml")
    assert job["id"] in _ids(root, "referencenumber")


async def test_linkedin_feed_needs_what_linkedin_asks_for(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Growth Marketing Manager")
    sara = await stack.as_user("sara")
    leila = await stack.as_user("leila")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "linkedin", "mode": "feed"}]},
    )
    assert res.status_code == 201, res.text
    posting = res.json()["publications"][0]
    linkedin = next(
        b for b in (await sara.get("/v1/feeds")).json()["boards"] if b["board"] == "linkedin"
    )
    assert set(linkedin["needs"]) == {"linkedin_company_id", "poster_email"}
    assert linkedin["jobs"] >= 1

    res = await sara.patch("/v1/settings", json={"job_feeds": {"poster_email": "x@y.example"}})
    assert res.status_code == 403
    res = await leila.patch("/v1/settings", json={"job_feeds": {"linkedin_company_id": "acme"}})
    assert res.status_code == 422
    res = await leila.patch("/v1/settings", json={"job_feeds": {"linkedin_company_id": "4242"}})
    assert res.status_code == 200, res.text
    res = await leila.patch(
        "/v1/settings", json={"job_feeds": {"poster_email": "Talent@DigiNow.example"}}
    )
    assert res.status_code == 200, res.text
    assert res.json()["job_feeds"] == {
        "linkedin_company_id": "4242",
        "poster_email": "talent@diginow.example",
    }

    root = await _feed(stack, "linkedin.xml")
    item = next(j for j in root.findall("job") if j.findtext("partnerJobId") == job["id"])
    assert item.findtext("companyId") == "4242"
    assert item.findtext("posterEmail") == "talent@diginow.example"
    assert item.findtext("jobtype") == "FULL_TIME"
    assert item.findtext("workplaceTypes") == "On-site"
    assert item.findtext("location") == "Tehran, Iran"
    apply_url = item.findtext("applyUrl") or ""
    assert apply_url.endswith(f"/jobs/{job['slug']}?t={posting['tracking_code']}")
    assert "/a/" not in apply_url
    linkedin = next(
        b for b in (await sara.get("/v1/feeds")).json()["boards"] if b["board"] == "linkedin"
    )
    assert linkedin["needs"] == []

    res = await leila.patch(
        "/v1/settings", json={"job_feeds": {"linkedin_company_id": None, "poster_email": None}}
    )
    assert res.status_code == 200, res.text
