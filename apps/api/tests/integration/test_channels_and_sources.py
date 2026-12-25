import io
import re
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from api_harness import AI, DOCX, Factory, Stack, make_resume
from sqlalchemy import select, update

from kadr_api.db import system_session
from kadr_api.models import CandidateFile, Outbox
from kadr_common.events import INTERNAL_TOPICS

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _cards(stack: Stack, job_id: str) -> list[dict]:
    api = await stack.as_user("sara")
    return list((await api.get(f"/v1/jobs/{job_id}/applications")).json()["items"])


async def test_resana_marketplace_round_trip(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Product Data Analyst")
    sara = await stack.as_user("sara")
    channels = {c["channel"]: c for c in (await sara.get("/v1/channels")).json()["items"]}
    assert channels["resana"]["available"] is True
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "resana"}]}
    )
    assert res.status_code == 201, res.text
    await stack.settle()
    posting = next(
        p
        for p in (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
        if p["channel"] == "resana"
    )
    assert posting["status"] == "published"
    resana_job_id = posting["external_ref"]
    assert resana_job_id

    candidate = await stack.signup(
        "kamran", "Kamran Farhadi", email_address=f"kamran.{stack.run_id}@candidate.example"
    )
    board = await candidate.browser.get("/jobs")
    assert resana_job_id in board.text
    csrf = await stack.page(candidate.browser, f"/jobs/{resana_job_id}")
    resume = make_resume(
        "Kamran Farhadi", candidate.email, "09125556677", skills=("Python", "SQL", "Power BI")
    )
    res = await candidate.browser.post(
        f"/jobs/{resana_job_id}/apply",
        data={"csrf": csrf, "consent": "yes", "phone": "09125556677", "cover_letter": "Hello"},
        files={"resume": ("kamran.docx", resume, DOCX)},
    )
    assert res.status_code == 303, res.text[:400]
    await stack.settle()
    cards = [c for c in await _cards(stack, job["id"]) if c["source"]["type"] == "resana"]
    assert len(cards) == 1
    assert cards[0]["intake_status"] == "complete"
    assert cards[0]["screening_status"] == ("done" if AI else "pending_ai")

    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    interview = next(s for s in stages if s["category"] == "interview")
    res = await sara.post(
        f"/v1/applications/{cards[0]['id']}/move", json={"to_stage_id": interview["id"]}
    )
    assert res.status_code == 200, res.text
    await stack.settle()
    mine = await candidate.browser.get("/account/applications?lang=en")
    assert "Interview" in mine.text

    action = re.search(r"/account/applications/(mapp_[0-9A-Z]+)/withdraw", mine.text)
    assert action
    res = await stack.form(
        candidate.browser,
        "/account/applications",
        f"/account/applications/{action.group(1)}/withdraw",
        {},
    )
    assert res.status_code == 303
    await stack.settle()
    detail = (await sara.get(f"/v1/applications/{cards[0]['id']}")).json()
    assert detail["status"] == "withdrawn"


async def test_guided_boards_track_real_clicks(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Frontend Developer")
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={
            "channels": [
                {"channel": "jobinja", "mode": "guided_manual"},
                {"channel": "divar", "mode": "guided_manual"},
            ]
        },
    )
    assert res.status_code == 201, res.text
    kits = {p["channel"]: p for p in res.json()["publications"]}
    for kit in kits.values():
        assert kit["status"] == "awaiting_manual"
        assert kit["manual_kit"]["text"]
        assert kit["tracking_url"].endswith(kit["tracking_code"])
    divar = kits["divar"]
    res = await sara.post(
        f"/v1/publications/{divar['id']}/mark-posted", json={"url": "https://divar.ir/v/abc123"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "published"
    for visitor in ("v1", "v2", "v2"):
        click = await stack.client.post(
            f"/v1/public/tracking/{divar['tracking_code']}/click", json={"visitor": visitor}
        )
        assert click.status_code == 200, click.text
    await stack.settle()
    posting = (await sara.get(f"/v1/publications/{divar['id']}")).json()
    assert posting["stats"]["clicks"] >= 2


async def test_inbound_email_creates_an_application(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="HR Specialist")
    sara = await stack.as_user("sara")
    address = (await sara.post(f"/v1/jobs/{job['id']}/inbound-address")).json()["address"]
    assert address.endswith("@in.resana.test")
    resume = make_resume(
        "Shirin Ahmadi", "shirin.ahmadi@example.com", None, skills=("Payroll", "Excel")
    )
    await stack.send_email(
        address,
        sender="Shirin Ahmadi <Shirin.Ahmadi@Example.com>",
        subject="Job application",
        body="Hello, my résumé is attached.",
        attachment=("shirin.docx", DOCX, resume),
    )
    await stack.settle()
    cards = [c for c in await _cards(stack, job["id"]) if c["source"]["type"] == "email"]
    assert len(cards) == 1
    assert cards[0]["intake_status"] == "complete"
    detail = (await sara.get(f"/v1/applications/{cards[0]['id']}")).json()
    assert "shirin.ahmadi@example.com" in detail["candidate"]["emails"]


async def test_zip_import_reports_rows(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Software Intern")
    sara = await stack.as_user("sara")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as bundle:
        bundle.writestr(
            "cv/omid.docx", make_resume("Omid Karami", "omid@example.com", "09127778899")
        )
        bundle.writestr("cv/neda.docx", make_resume("Neda Shafiei", "neda@example.com", None))
        bundle.writestr("cv/nobody.txt", "No contact details here\n" * 20)
        bundle.writestr("notes.png", b"\x89PNG")
    data = buf.getvalue()
    ticket = (
        await sara.post(
            "/v1/uploads",
            json={"name": "batch.zip", "content_type": "application/zip", "size": len(data)},
        )
    ).json()
    async with httpx.AsyncClient(timeout=60) as http:
        put = await http.put(
            ticket["upload_url"], content=data, headers={"Content-Type": "application/zip"}
        )
    assert put.status_code == 204, put.text
    res = await sara.post(
        "/v1/imports", json={"job_id": job["id"], "kind": "zip", "file_id": ticket["upload_id"]}
    )
    assert res.status_code == 201, res.text
    batch_id = res.json()["id"]
    await stack.settle()
    batch = (await sara.get(f"/v1/imports/{batch_id}")).json()
    assert batch["status"] == "done"
    assert batch["total"] == 4
    assert batch["failed"] == 2
    assert batch["succeeded"] == 2
    assert [(e["row"], e["file"]) for e in batch["errors"]] == [(3, "nobody.txt"), (4, "notes.png")]
    assert batch["errors"][1]["error"] == "invalid image signature"
    sources = {c["source"]["type"] for c in await _cards(stack, job["id"])}
    assert "import" in sources


@pytest.mark.ai
async def test_screening_waits_for_ai_and_recovers(stack: Stack, factory: Factory) -> None:
    from kadr_platform.providers.llm import LlmRouter

    job = await factory.open_job(title="Machine Learning Engineer")
    live = stack.platform_app.state.rt
    working = live.llm
    live.llm = LlmRouter(live.http, [])
    try:
        result = await factory.apply(
            job["id"], name="Raha Tavakoli", phone="09129990011", email="raha@example.com"
        )
        await stack.settle()
        card = next(
            c for c in await _cards(stack, job["id"]) if c["id"] == result["application_id"]
        )
        assert card["screening_status"] == "pending_ai"
        assert card["band"] is None
    finally:
        live.llm = working
    stack.workers["screening"].pending_ai.clear()
    assert await stack.workers["screening"].recover() >= 1
    retried = await stack.workers["screening"].retry_pending(datetime.now(UTC) + timedelta(hours=1))
    assert retried >= 1
    await stack.settle()
    card = next(c for c in await _cards(stack, job["id"]) if c["id"] == result["application_id"])
    assert card["screening_status"] == "done"
    assert card["band"] in ("A", "B", "C", "insufficient")


async def test_failed_parses_are_retried_and_rescreened(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Data Engineer")
    result = await factory.apply(
        job["id"], name="Kian Ahmadi", phone="09129990077", email="kian@example.com"
    )
    await stack.settle()
    app_id = result["application_id"]
    sessionmaker = stack.app.state.sessionmaker
    async with system_session(sessionmaker) as session:
        await session.execute(
            update(CandidateFile)
            .where(CandidateFile.application_id == app_id)
            .values(
                parse_status="parse_failed",
                parse_attempts=1,
                parsed_pages=[],
                parsed_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
    assert await stack.run_job("reparse_failed") >= 1
    await stack.settle()
    async with system_session(sessionmaker) as session:
        file = await session.scalar(
            select(CandidateFile).where(CandidateFile.application_id == app_id)
        )
        assert file is not None
        assert file.parse_status == "parsed"
        assert file.parse_attempts == 2
        assert file.parsed_pages
        commands = (
            await session.scalars(
                select(Outbox.payload).where(
                    Outbox.topic == INTERNAL_TOPICS["screening_requests"], Outbox.key == app_id
                )
            )
        ).all()
    assert any(b'"reparsed"' in payload for payload in commands)
    assert await stack.run_job("reparse_failed") == 0
    sara = await stack.as_user("sara")
    link = await sara.get(f"/v1/applications/{app_id}/resume")
    assert link.status_code == 200, link.text
    async with httpx.AsyncClient(timeout=30) as http:
        original = await http.get(link.json()["url"])
    assert original.status_code == 200
    assert len(original.content) > 1000
