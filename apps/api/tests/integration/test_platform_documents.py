import asyncio
import io
import os
import shutil
import signal
from pathlib import Path

import httpx
import pytest
from api_harness import Factory, Stack, free_port
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from kadr_api.db import system_session
from kadr_api.models import CandidateFile

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

FIXTURE = Path(__file__).resolve().parents[4] / "e2e" / "fixtures" / "resume.pdf"
LINES = [
    "Arash Noori",
    "Backend developer, Python and Go",
    "arash.noori@example.com",
    "Phone 0912 333 4455",
]
RTF = (
    b"{\\rtf1\\ansi\\ansicpg1256\\uc1{\\fonttbl{\\f0 Tahoma;}}\\pard "
    b"\\u1606?\\u1740?\\u1605?\\u1575? \\u1585?\\u1590?\\u1608?\\u1740?\\par "
    b"nima.rtf@example.com\\par 0912 444 5566\\par Python, PostgreSQL, Kubernetes}"
)


def scanned(fmt: str) -> bytes:
    image = Image.new("RGB", (1400, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=44)
    for i, line in enumerate(LINES):
        draw.text((60, 50 + i * 100), line, fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, fmt)
    return buffer.getvalue()


async def apply_with(
    factory: Factory, job_id: str, name: str, phone: str, data: bytes, filename: str, kind: str
) -> str:
    web = factory.visitor()
    res = await web.post(
        f"/v1/public/jobs/{job_id}/uploads",
        json={"name": filename, "content_type": kind, "size": len(data)},
    )
    assert res.status_code == 201, res.text
    ticket = res.json()
    async with httpx.AsyncClient(timeout=60) as http:
        put = await http.put(ticket["upload_url"], content=data, headers={"Content-Type": kind})
    assert put.status_code == 204, put.text
    applied = await factory.apply(
        job_id,
        name=name,
        phone=phone,
        with_resume=False,
        resume_upload_id=ticket["upload_id"],
        resume_name=filename,
        resume_type=kind,
    )
    return str(applied["application_id"])


async def parsed(stack: Stack, application_id: str) -> CandidateFile:
    async with system_session(stack.app.state.sessionmaker) as session:
        row = await session.scalar(
            select(CandidateFile).where(CandidateFile.application_id == application_id)
        )
    assert row is not None
    return row


async def test_pdf_and_rtf_resumes_are_read(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Document Intake Role")
    pdf = await apply_with(
        factory,
        job["id"],
        "Fixture Person",
        "09127778800",
        FIXTURE.read_bytes(),
        "cv.pdf",
        "application/pdf",
    )
    rtf = await apply_with(
        factory, job["id"], "Nima Razavi", "09124445566", RTF, "nima.rtf", "text/rtf"
    )
    await stack.settle()
    text = await parsed(stack, pdf)
    assert text.parse_status == "parsed"
    assert sum(len(p) for p in text.parsed_pages) > 200
    rich = await parsed(stack, rtf)
    assert rich.parse_status == "parsed"
    assert "نیما رضوی" in rich.parsed_pages[0]
    assert "nima.rtf@example.com" in rich.parsed_pages[0]
    web = factory.visitor()
    res = await web.post(
        f"/v1/public/jobs/{job['id']}/uploads",
        json={"name": "virus.exe", "content_type": "application/x-msdownload", "size": 10},
    )
    assert res.status_code == 415


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="needs the tesseract OCR engine")
async def test_scanned_and_photographed_resumes_are_read(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Scanned Intake Role")
    photo = await apply_with(
        factory, job["id"], "Arash Noori", "09123334455", scanned("PNG"), "arash.png", "image/png"
    )
    scan = await apply_with(
        factory,
        job["id"],
        "Arash Scan",
        "09123334456",
        scanned("PDF"),
        "scan.pdf",
        "application/pdf",
    )
    await stack.settle()
    for app_id in (photo, scan):
        row = await parsed(stack, app_id)
        assert row.parse_status == "parsed", row.parse_status
        joined = " ".join(row.parsed_pages)
        assert "arash.noori@example.com" in joined
        assert "Backend developer" in joined
    sara = await stack.as_user("sara")
    detail = (await sara.get(f"/v1/applications/{photo}")).json()
    assert detail["intake_status"] == "complete"


async def test_platform_worker_starts_serves_health_and_stops(stack: Stack) -> None:
    from kadr_platform.runtime import Runtime
    from kadr_platform.workers import runner

    rt = Runtime.build(stack.prt.settings)
    port = free_port()
    task = asyncio.create_task(runner.run(rt, port=port, inbound_smtp=False))
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as http:
        async with asyncio.timeout(60):
            while True:
                try:
                    ready = await http.get("/readyz")
                    if ready.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.2)
        info = ready.json()
        assert "kadr.application" in info["topics"]
        assert info["inbound_smtp"] is False
        assert (await http.get("/livez")).json() == {"status": "ok"}
        assert (await http.get("/metrics")).status_code == 200
    assert await runner.product_topics(rt) == info["topics"]
    os.kill(os.getpid(), signal.SIGTERM)
    async with asyncio.timeout(30):
        await task
