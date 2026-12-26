import asyncio
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import func, select

from kadr_api.api import internal
from kadr_api.db import tenant_session
from kadr_api.errors import ProblemError
from kadr_api.models import Application, CandidateFile, ImportBatch
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

ROUTE = "/internal/v1/intake/applications"


async def _receipt(stack: Stack, factory: Factory) -> dict[str, Any]:
    job = await factory.open_job(title="Private Archive Reader")
    batch_id = new_id("imp")
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        session.add(
            ImportBatch(
                id=batch_id,
                tenant_id=stack.org,
                job_id=job["id"],
                kind="zip",
                file_id="archive_private",
                requested_by="usr_reader",
            )
        )
    return {
        "tenant_id": stack.org,
        "job_id": job["id"],
        "source_type": "import",
        "source_channel": "zip",
        "name": "Test Reader",
        "emails": [f"{batch_id.lower()}@example.org"],
        "external_id": f"{batch_id}:first",
        "core_file_id": "core_resume_private",
        "batch_file_id": "archive_private",
        "batch_id": batch_id,
        "batch_row": 1,
        "parsed": {
            "status": "parsed",
            "pages": ["Private test résumé"],
            "fields": {"headline": {"value": "Reviewer", "confidence": 0.9}},
        },
    }


async def test_parse_failure_rolls_back_application_and_retry_commits_once(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = await _receipt(stack, factory)
    service = await stack.as_service("kadr-intake")

    async def reject(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise ProblemError(422, "validation-error")

    with monkeypatch.context() as patched:
        patched.setattr(internal, "file_parsed", reject)
        assert (await service.post(ROUTE, json=payload)).status_code == 422
    count = (
        select(func.count()).select_from(Application).where(Application.job_id == payload["job_id"])
    )
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        assert await session.scalar(count) == 0
        batch = await session.get(ImportBatch, payload["batch_id"])
        assert batch is not None
        assert batch.rows == []
        assert batch.succeeded == 0

    replies = await asyncio.gather(*(service.post(ROUTE, json=payload) for _ in range(2)))
    assert all(reply.status_code == 200 and reply.json()["parsed_inline"] for reply in replies)
    created, replayed = sorted((reply.json() for reply in replies), key=lambda x: not x["created"])
    assert created["created"]
    assert replayed["replayed"]
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        assert await session.scalar(count) == 1
        app = await session.get(Application, created["application_id"])
        assert app is not None
        assert app.intake_status == "complete"
        file = await session.get(CandidateFile, created["file_id"])
        assert file is not None
        assert file.parse_attempts == 1
        assert file.parsed_pages == ["Private test résumé"]
        batch = await session.get(ImportBatch, payload["batch_id"])
        assert batch is not None
        assert batch.rows == [{"row": 1}]
        assert batch.succeeded == 1


async def test_uncertain_ack_resolves_against_receipts_and_final_report_is_stable(
    stack: Stack, factory: Factory
) -> None:
    body = await _receipt(stack, factory)
    service = await stack.as_service()
    reviewer = await stack.as_user("sara")
    endpoint = f"/internal/v1/imports/{body['batch_id']}"
    publisher = await stack.as_service("kadr-publisher")
    assert (await publisher.post(ROUTE, json=body)).status_code == 403
    assert (await publisher.post(endpoint, json={"status": "done"})).status_code == 403
    for patch, status in [
        ({"batch_file_id": "another_archive"}, 404),
        ({"batch_row": None}, 422),
        ({"parsed": None}, 422),
        ({"parsed": {"status": "rejected"}}, 422),
        ({"resana_application_id": "market_private"}, 422),
        ({"source_channel": "other"}, 403),
    ]:
        assert (await service.post(ROUTE, json={**body, **patch})).status_code == status
    assert (await service.post(ROUTE, json=body)).status_code == 200
    report = {
        "status": "done",
        "total": 2,
        "failed": 2,
        "tenant_id": stack.org,
        "file_id": "archive_private",
        "job_id": body["job_id"],
        "errors": [
            {"row": 1, "file": "imported.txt", "code": "unconfirmed"},
            {"row": 2, "file": "private/folder/bad.png", "error": "internal diagnostic private"},
        ],
    }
    for key in ("tenant_id", "job_id", "file_id"):
        mismatch = {**report, key: "other"}
        assert (await service.post(endpoint, json=mismatch)).status_code == 404
    assert (await service.post(endpoint, json=report)).status_code == 200
    assert (await service.post(endpoint, json={"status": "failed"})).json()["status"] == "done"
    assert (await service.post(ROUTE, json=body)).json()["replayed"]
    assert (await service.post(ROUTE, json={**body, "batch_row": 2})).status_code == 409
    detail = await reviewer.get(f"/v1/imports/{body['batch_id']}")
    batch = detail.json()
    assert (batch["total"], batch["succeeded"], batch["failed"]) == (2, 1, 1)
    assert len(batch["errors"]) == batch["issue_count"] == 1
    issue = batch["errors"][0]
    assert (issue["row"], issue["file"], issue["code"]) == (2, "bad.png", "other")
    assert "diagnostic" not in detail.text
    assert "folder" not in detail.text


async def test_legacy_errors_remain_private_and_zip_detail_includes_all_rows(
    stack: Stack, factory: Factory
) -> None:
    body = await _receipt(stack, factory)
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        entry = await session.get(ImportBatch, body["batch_id"])
        assert entry is not None
        entry.status = "done"
        entry.total = entry.failed = 208
        entry.errors = [
            {"row": i, "file": "private\\scan.pdf", "error": "https://internal.invalid/private"}
            for i in range(1, 209)
        ]
    user = await stack.as_user("sara")
    summary = (await user.get("/v1/imports")).json()["items"]
    batch = next(item for item in summary if item["id"] == body["batch_id"])
    assert len(batch["errors"]) == 200
    assert batch["issue_count"] == 208
    full = (await user.get(f"/v1/imports/{body['batch_id']}")).json()
    assert len(full["errors"]) == full["issue_count"] == 208
    assert all(e["file"] == "scan.pdf" and e["code"] == "other" for e in full["errors"])
    assert "private" not in str(full["errors"])
    assert "internal.invalid" not in str(batch["errors"])
