import re
from typing import Any

import httpx
import pytest
from api_harness import DOCX, Factory, Stack, make_resume
from sqlalchemy import select
from test_copilot import _core
from test_mcp import Mcp
from test_platform_companion import BASE, _pair

from kadr_api.db import system_session
from kadr_api.models import BoardApplicant
from kadr_common.platform import PlatformError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture(autouse=True)
def roomy_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    from kadr_platform.companion import service

    monkeypatch.setattr(service, "PAIR_TRIES_PER_MINUTE", 10_000)
    monkeypatch.setattr(service, "PAIRS_PER_HOUR", 10_000)


async def _unpair(stack: Stack, *people: str) -> None:
    for person in people:
        core = await _core(stack, person)
        for row in (await core.get(f"{BASE}/devices")).json()["items"]:
            await core.delete(f"{BASE}/devices/{row['id']}")


async def _next_task(device: httpx.AsyncClient, ref: str, kind: str) -> dict[str, Any]:
    items = (await device.get(f"{BASE}/work")).json()["items"]
    found = [t for t in items if t["ref"] == ref and t["kind"] == kind]
    assert len(found) == 1, items
    claimed = await device.post(f"{BASE}/work/{found[0]['id']}/claim")
    assert claimed.status_code == 200, claimed.text
    task: dict[str, Any] = claimed.json()
    return task


async def _report(
    stack: Stack, device: httpx.AsyncClient, task_id: str, **body: Any
) -> dict[str, Any]:
    res = await device.post(f"{BASE}/work/{task_id}/result", json={"outcome": "done", **body})
    assert res.status_code == 200, res.text
    await stack.pump()
    await stack.settle()
    done: dict[str, Any] = res.json()
    return done


async def _posting(stack: Stack, publication_id: str) -> dict[str, Any]:
    sara = await stack.as_user("sara")
    res = await sara.get(f"/v1/publications/{publication_id}")
    assert res.status_code == 200, res.text
    posting: dict[str, Any] = res.json()
    return posting


async def _board_cards(stack: Stack, job_id: str) -> list[dict[str, Any]]:
    sara = await stack.as_user("sara")
    res = await sara.get(f"/v1/jobs/{job_id}/applications", params={"limit": 100})
    assert res.status_code == 200, res.text
    return [c for c in res.json()["items"] if c["source"]["type"] == "board"]


APPLICANTS = [
    {
        "name": "Hamed Rahimi",
        "email": "hamed.rahimi@example.com",
        "resume_url": "https://jobinja.ir/employer/applications/901/resume",
        "applied_at": "2026-11-20T09:30:00Z",
        "external_id": "901",
    },
    {
        "name": "Mina Farahani",
        "phone": "09121112233",
        "profile_url": "https://jobinja.ir/user/mina-farahani",
        "external_id": "902",
    },
]


async def test_a_board_ad_is_posted_read_and_closed_by_the_paired_browser(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Payments Backend Engineer")
    sara = await stack.as_user("sara")
    device, _ = await _pair(stack, "sara")
    try:
        channels = {c["channel"]: c for c in (await sara.get("/v1/channels")).json()["items"]}
        assert channels["jobinja"]["mode"] == "companion"
        assert channels["jobinja"]["companion"]["online"] >= 1

        res = await sara.post(
            f"/v1/jobs/{job['id']}/publications",
            json={"channels": [{"channel": "jobinja", "mode": "companion"}]},
        )
        assert res.status_code == 201, res.text
        posting = res.json()["publications"][0]
        assert posting["mode"] == "companion"
        assert posting["status"] == "queued"
        assert posting["manual_kit"] is None
        await stack.settle()
        assert (await _posting(stack, posting["id"]))["status"] == "publishing"

        task = await _next_task(device, posting["id"], "publish_job")
        board = task["payload"]["job"]
        assert board["title"] == "Payments Backend Engineer"
        assert board["description"]
        assert board["apply_url"].endswith(f"/a/{posting['tracking_code']}")
        assert board["company"]
        assert task["payload"]["publication_id"] == posting["id"]

        again = await sara.post(f"/v1/publications/{posting['id']}/sync")
        assert again.status_code == 409

        await _report(
            stack,
            device,
            task["id"],
            result={
                "url": "https://jobinja.ir/companies/diginow/jobs/Xy12/payments-backend",
                "manage_url": "https://jobinja.ir/employer/jobs/Xy12",
                "applicants_url": "https://jobinja.ir/employer/jobs/Xy12/applications",
                "filled": ["title", "description", "city"],
            },
        )
        live = await _posting(stack, posting["id"])
        assert live["status"] == "published"
        assert live["url"].endswith("/jobs/Xy12/payments-backend")
        assert live["links"] == {
            "manage_url": "https://jobinja.ir/employer/jobs/Xy12",
            "applicants_url": "https://jobinja.ir/employer/jobs/Xy12/applications",
        }
        shown = (await sara.get(f"/v1/jobs/{job['id']}/companion")).json()
        assert shown["available"] is True
        assert [t["status"] for t in shown["tasks"] if t["id"] == task["id"]] == ["done"]

        res = await sara.post(f"/v1/publications/{posting['id']}/sync")
        assert res.status_code == 202, res.text
        await stack.settle()
        sync = await _next_task(device, posting["id"], "sync_applicants")
        assert sync["payload"]["url"].endswith("/Xy12/applications")
        await _report(
            stack, device, sync["id"], result={"applicants": APPLICANTS, "provider": "jobinja"}
        )
        cards = await _board_cards(stack, job["id"])
        assert sorted(c["source"]["channel"] for c in cards) == ["jobinja", "jobinja"]
        assert len(cards) == 2
        after = await _posting(stack, posting["id"])
        assert after["stats"]["applies"] == 2
        assert after["synced_at"]

        publisher = stack.workers["publisher"]
        assert await publisher.sync_applicants(posting["id"], hour="second") is True
        sync = await _next_task(device, posting["id"], "sync_applicants")
        newcomer = {"name": "Kaveh Jafari", "email": "kaveh.j@example.com", "external_id": "903"}
        await _report(
            stack,
            device,
            sync["id"],
            result={"applicants": [*APPLICANTS, newcomer], "provider": "jobinja"},
        )
        cards = await _board_cards(stack, job["id"])
        assert len(cards) == 3
        assert (await _posting(stack, posting["id"]))["stats"]["applies"] == 3

        removed = await sara.delete(f"/v1/publications/{posting['id']}")
        assert removed.status_code in (200, 204), removed.text
        await stack.settle()
        waiting = await _posting(stack, posting["id"])
        assert waiting["status"] == "removed"
        assert "paired browser" in (waiting["last_error"] or "")
        close = await _next_task(device, posting["id"], "remove_job")
        assert close["payload"]["url"] == "https://jobinja.ir/employer/jobs/Xy12"
        await _report(stack, device, close["id"], result={"url": close["payload"]["url"]})
        gone = await _posting(stack, posting["id"])
        assert gone["status"] == "removed"
        assert gone["last_error"] is None
    finally:
        await _unpair(stack, "sara")


async def test_a_failed_board_post_is_shown_and_closing_the_job_closes_the_ad(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Data Analyst")
    sara = await stack.as_user("sara")
    device, _ = await _pair(stack, "sara")
    try:
        res = await sara.post(
            f"/v1/jobs/{job['id']}/publications",
            json={"channels": [{"channel": "quera"}, {"channel": "jobvision"}]},
        )
        assert res.status_code == 201, res.text
        pubs = {p["channel"]: p for p in res.json()["publications"]}
        assert {p["mode"] for p in pubs.values()} == {"companion"}
        await stack.settle()

        quera = await _next_task(device, pubs["quera"]["id"], "publish_job")
        failed = await device.post(
            f"{BASE}/work/{quera['id']}/result",
            json={
                "outcome": "failed",
                "error": "The publish button was not found",
                "error_code": "submit_not_found",
                "retryable": False,
            },
        )
        assert failed.status_code == 200, failed.text
        assert failed.json()["status"] == "failed"
        await stack.pump()
        await stack.settle()
        shown = await _posting(stack, pubs["quera"]["id"])
        assert shown["status"] == "failed"
        assert "publish button" in shown["last_error"]

        vision = await _next_task(device, pubs["jobvision"]["id"], "publish_job")
        await _report(
            stack,
            device,
            vision["id"],
            result={
                "url": "https://jobvision.ir/jobs/77001",
                "manage_url": "https://employer.jobvision.ir/jobs/77001",
            },
        )
        assert (await _posting(stack, pubs["jobvision"]["id"]))["status"] == "published"

        closed = await sara.post(f"/v1/jobs/{job['id']}/close", json={"reason": "cancelled"})
        assert closed.status_code == 200, closed.text
        await stack.settle()
        close = await _next_task(device, pubs["jobvision"]["id"], "remove_job")
        assert close["payload"]["url"] == "https://employer.jobvision.ir/jobs/77001"
        await _report(stack, device, close["id"], result={})
        assert (await _posting(stack, pubs["jobvision"]["id"]))["status"] == "removed"
    finally:
        await _unpair(stack, "sara")


async def _agent(stack: Stack, user: str = "sara") -> Mcp:
    client = Mcp(stack, await stack.token(user, actor="agent"))
    await client.rpc(
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "resana-companion", "version": "1"},
        },
    )
    return client


async def test_people_found_on_profiles_and_boards_come_in_once(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Site Reliability Engineer")
    mcp = await _agent(stack)
    roles = await mcp.call("list_open_roles", q="Reliability")
    assert [r["id"] for r in roles["items"]] == [job["id"]]
    assert roles["items"][0]["title"] == "Site Reliability Engineer"

    profile = {
        "name": "Arash Kamali",
        "headline": "SRE at a payments company",
        "location": "Tehran",
        "emails": [],
        "phones": [],
        "links": ["https://github.com/arash-k", "https://www.linkedin.com/in/arash-kamali/"],
        "skills": ["Kubernetes", "Go", "Prometheus"],
        "experience": [{"title": "SRE", "company": "PayCo", "from": "2021"}],
    }
    source = {"provider": "linkedin", "url": "https://www.linkedin.com/in/arash-kamali/"}
    first = await mcp.call("import_candidate", profile=profile, source=source)
    assert first["created"] is True
    assert first["application_id"] is None
    assert first["url"].endswith(f"/candidates/{first['candidate_id']}")

    variant = {**source, "url": "https://linkedin.com/in/arash-kamali?trk=public_profile"}
    second = await mcp.call(
        "import_candidate",
        profile={**profile, "emails": ["arash@example.com"]},
        source=variant,
        job_id=job["id"],
    )
    assert second["candidate_id"] == first["candidate_id"]
    assert second["created"] is False
    assert second["application_created"] is True

    sara = await stack.as_user("sara")
    detail = (await sara.get(f"/v1/applications/{second['application_id']}")).json()
    assert detail["source"]["type"] == "sourced"
    assert detail["source"]["channel"] == "linkedin"
    assert "arash@example.com" in detail["candidate"]["emails"]
    assert "Kubernetes" in detail["candidate"]["profile"]["skills"]

    brought = await mcp.call(
        "import_applicants",
        job_id=job["id"],
        provider="quera",
        applicants=[
            *APPLICANTS,
            {"name": "No Contact"},
            {"name": "Mina Farahani", "phone": "09121112233", "external_id": "902"},
        ],
        url="https://quera.org/employer/jobs/55/applicants",
    )
    assert (brought["created"], brought["updated"], brought["skipped"]) == (2, 0, 2)
    again = await mcp.call(
        "import_applicants", job_id=job["id"], provider="quera", applicants=APPLICANTS
    )
    assert (again["created"], again["updated"]) == (0, 2)

    async def kept() -> list[BoardApplicant]:
        async with system_session(stack.app.state.sessionmaker) as session:
            return list(
                (
                    await session.scalars(
                        select(BoardApplicant).where(BoardApplicant.job_id == job["id"])
                    )
                ).all()
            )

    rows = await kept()
    assert len(rows) == 2
    assert all("@" not in r.ref and "jobinja.ir" not in r.ref for r in rows)
    owner = await stack.as_user("negar")
    erased = await owner.delete(f"/v1/candidates/{rows[0].candidate_id}")
    assert erased.status_code == 200, erased.text
    assert [r.candidate_id for r in await kept()] == [rows[1].candidate_id]

    viewer = await _agent(stack, "amir")
    refused = await viewer.call("import_candidate", profile=profile, source=source)
    assert "forbidden" in refused["error"]["type"]
    closed = await factory.open_job(title="Closed Role")
    await sara.post(f"/v1/jobs/{closed['id']}/close", json={"reason": "cancelled"})
    late = await mcp.call(
        "import_applicants", job_id=closed["id"], provider="quera", applicants=APPLICANTS
    )
    assert late["error"]["type"].endswith("job-not-open")


async def test_a_resume_read_on_a_board_is_uploaded_parsed_and_screened(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="QA Automation Engineer")
    device, _ = await _pair(stack, "sara")
    try:
        resume = make_resume(
            "Laleh Navabi", "laleh.navabi@example.com", "09123334455", skills=("Selenium", "Python")
        )
        refused = await device.post(
            f"{BASE}/files",
            json={"product": "nowhere", "name": "x.docx", "content_type": DOCX, "size": 10},
        )
        assert refused.status_code == 422
        ticket = await device.post(
            f"{BASE}/files",
            json={
                "product": "kadr",
                "name": "laleh.docx",
                "content_type": DOCX,
                "size": len(resume),
            },
        )
        assert ticket.status_code == 201, ticket.text
        assert ticket.json()["method"] == "PUT"
        async with httpx.AsyncClient(timeout=30) as http:
            put = await http.put(
                ticket.json()["upload_url"], content=resume, headers={"Content-Type": DOCX}
            )
        assert put.status_code == 204, put.text
        file_id = ticket.json()["file_id"]

        mcp = await _agent(stack)
        brought = await mcp.call(
            "import_applicants",
            job_id=job["id"],
            provider="jobinja",
            applicants=[
                {
                    "name": "Laleh Navabi",
                    "email": "laleh.navabi@example.com",
                    "resume_url": "https://jobinja.ir/employer/applications/77/resume",
                    "resume_file_id": file_id,
                    "resume_name": "laleh.docx",
                    "resume_type": DOCX,
                    "external_id": "77",
                }
            ],
        )
        assert brought["created"] == 1, brought
        await stack.settle()
        cards = await _board_cards(stack, job["id"])
        assert len(cards) == 1
        assert cards[0]["intake_status"] == "complete"
        sara = await stack.as_user("sara")
        detail = (await sara.get(f"/v1/applications/{cards[0]['id']}")).json()
        assert "+989123334455" in detail["candidate"]["phones"]
    finally:
        await _unpair(stack, "sara")


async def test_a_browser_is_paired_from_the_account_page_on_core(stack: Stack) -> None:
    sara = stack.people["sara"].browser
    page = await sara.get("/account/companion")
    assert page.status_code == 200, page.text[:300]
    assert 'name="resana-companion"' in page.text
    assert "/static/companion.js" in page.text
    paired = await stack.form(
        sara, "/account/companion", "/account/companion/pair", {"org_id": stack.org}
    )
    assert paired.status_code == 200, paired.text[:300]
    code = re.search(r'data-code="(\d{3}-\d{3}-\d{3})"', paired.text)
    assert code, paired.text[:500]
    outsider = await stack.form(
        sara, "/account/companion", "/account/companion/pair", {"org_id": stack.other_org}
    )
    assert "not a member" in outsider.text
    async with httpx.AsyncClient(base_url=stack.platform_url, timeout=30) as public:
        res = await public.post(
            f"{BASE}/pair", json={"code": code.group(1), "name": "Account page browser"}
        )
    assert res.status_code == 201, res.text
    device_id = res.json()["device"]["id"]
    listed = (await sara.get("/account/companion")).text
    assert "Account page browser" in listed
    gone = await stack.form(
        sara, "/account/companion", f"/account/companion/{device_id}/unpair", {}
    )
    assert gone.status_code == 303
    assert "Account page browser" not in (await sara.get("/account/companion")).text
    stranger = await stack.signup("roya", "Roya Karimi")
    assert "Account page browser" not in (await stranger.browser.get("/account/companion")).text


@pytest.mark.parametrize("status", [404, 403, 503])
async def test_boards_use_the_posting_kit_when_core_has_no_companion(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    async def missing(org_id: str) -> dict[str, Any]:
        raise PlatformError(status, "Unavailable")

    monkeypatch.setattr(stack.app.state.platform, "companion_status", missing)
    job = await factory.open_job(title="Board Without Companion")
    sara = await stack.as_user("sara")
    channels = {c["channel"]: c for c in (await sara.get("/v1/channels")).json()["items"]}
    assert channels["jobinja"]["mode"] == "guided_manual"
    assert channels["jobinja"]["companion_served"] is False
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "jobinja"}]}
    )
    assert res.status_code == 201, res.text
    posting = next(p for p in res.json()["publications"] if p["channel"] == "jobinja")
    assert posting["status"] == "awaiting_manual"
    mark = f"/v1/publications/{posting['id']}/mark-posted"
    for wrong in ("javascript:alert(1)", "https://user:pass@example.org/job"):
        assert (await sara.post(mark, json={"url": wrong})).status_code == 422
    body = {"url": "https://example.org/listing"}
    receipt = (await sara.post(mark, json=body)).json()
    assert receipt["status"] == "published"
    assert (await sara.post(mark, json=body)).json()["posted_at"] == receipt["posted_at"]
    assert (await sara.post(mark, json={"url": "https://example.org/2"})).status_code == 409
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "companion"}]},
    )
    assert res.status_code == 422
