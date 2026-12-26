import asyncio
import io
import zipfile
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from kadr_common.platform import ParsedDocument, ParsedField, PlatformError
from kadr_intake.handler import FileNotReadyError, Intake


def archive(*names: str) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as bundle:
        for name in names:
            bundle.writestr(name, name.encode())
    return data.getvalue()


@pytest.mark.anyio
async def test_prepare_two_files_while_serializing_admission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive("a.txt", "b.txt", "c.txt", "d.txt")
    internal.post.return_value = {"file_id": None}
    worker = Intake(platform, internal, AsyncMock())
    monkeypatch.setattr(worker, "_store", AsyncMock(side_effect=lambda _, name, data: name))
    active = peak = 0
    parsed = []

    async def parse(stored: str, **kwargs: Any) -> tuple[str, ParsedDocument, dict[str, Any]]:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.04 if stored == "a.txt" else 0.005)
        parsed.append(stored)
        active -= 1
        doc = ParsedDocument(
            document_id=stored,
            status="parsed",
            fields={"email": ParsedField(value=stored + "@example.org", confidence=1)},
        )
        return "parsed", doc, {"content_type": "text/plain"}

    monkeypatch.setattr(worker, "_parse", parse)
    await worker.import_zip("org", "batch", "job", "file")
    assert peak == 2
    assert parsed[0] == "b.txt"
    saved = [item.args[1]["file_name"] for item in internal.post.await_args_list[:-1]]
    assert saved == ["a.txt", "b.txt", "c.txt", "d.txt"]
    assert internal.post.await_args_list[-1].args[1]["failed"] == 0


@pytest.mark.anyio
async def test_slow_first_entry_keeps_two_readers_busy_and_bounds_prefetch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    names = [f"{i}.txt" for i in range(7)]
    platform.download.return_value = archive(*names)
    internal.post.return_value = {"file_id": None}
    worker = Intake(platform, internal, AsyncMock(), zip_parallelism=2)
    monkeypatch.setattr(worker, "_store", AsyncMock(side_effect=lambda _, name, data: name))
    started: list[str] = []
    fourth = asyncio.Event()
    release = asyncio.Event()

    async def parse(stored: str, **kwargs: Any) -> tuple[str, ParsedDocument, dict[str, Any]]:
        started.append(stored)
        if stored == "0.txt":
            await release.wait()
        if stored == "3.txt":
            fourth.set()
        doc = ParsedDocument(
            document_id=stored,
            status="parsed",
            fields={"email": ParsedField(value=stored + "@example.org", confidence=1)},
        )
        return "parsed", doc, {"content_type": "text/plain"}

    monkeypatch.setattr(worker, "_parse", parse)
    ingest = asyncio.create_task(worker.import_zip("org", "batch", "job", "file"))
    try:
        await asyncio.wait_for(fourth.wait(), timeout=1)
        await asyncio.sleep(0)
        assert started == names[:4]
        internal.post.assert_not_awaited()
    finally:
        release.set()
        await ingest
    saved = [item.args[1]["file_name"] for item in internal.post.await_args_list[:-1]]
    assert saved == names


@pytest.mark.anyio
async def test_pending_scan_reuses_existing_file_without_importing_infected_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive("unsafe.txt")
    worker = Intake(platform, internal, AsyncMock())
    store = AsyncMock(return_value="stored")
    parse = AsyncMock(
        side_effect=[
            FileNotReadyError("stored"),
            ("rejected", None, {"rejected_reason": "malware"}),
        ]
    )
    monkeypatch.setattr(worker, "_store", store)
    monkeypatch.setattr(worker, "_parse", parse)
    await worker.import_zip("org", "batch", "job", "file")
    assert store.await_count == 1
    assert parse.await_count == 2
    assert all(call.args[0] == "stored" for call in parse.await_args_list)
    internal.post.assert_awaited_once()
    target, receipt = internal.post.await_args.args
    assert target == "/imports/batch"
    assert receipt["failed"] == receipt["total"] == 1
    assert receipt["errors"][0]["error"] == "malware"


@pytest.mark.anyio
async def test_parsed_payload_and_row_receipt_share_one_admission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive("directory/good.txt", "directory/timeout.txt")
    internal.post.side_effect = [
        {"file_id": "row_one", "parsed_inline": True},
        httpx.ReadTimeout("private response"),
        {},
    ]
    worker = Intake(platform, internal, AsyncMock())
    doc = ParsedDocument(
        document_id="file",
        pages=["Fresh résumé"],
        status="parsed",
        fields={"email": ParsedField(value="reader@example.org", confidence=1)},
    )
    monkeypatch.setattr(worker, "_store", AsyncMock(return_value="file"))
    monkeypatch.setattr(worker, "_parse", AsyncMock(return_value=("parsed", doc, {})))
    await worker.import_zip("org", "batch", "job", "archive")
    first, second, report = internal.post.await_args_list
    assert first.args[0] == second.args[0] == "/intake/applications"
    entry = first.args[1]
    assert entry["batch_row"] == 1
    assert entry["batch_file_id"] == "archive"
    assert entry["file_name"] == "good.txt"
    assert entry["parsed"]["pages"] == ["Fresh résumé"]
    assert entry["parsed"]["fields"]["email"]["value"] == "reader@example.org"
    assert second.args[1]["batch_row"] == 2
    status = report.args[1]
    assert (status["tenant_id"], status["job_id"], status["file_id"]) == ("org", "job", "archive")
    assert status["failed"] == 1
    assert status["errors"][0]["code"] == "unconfirmed"
    assert "private response" not in str(status)


@pytest.mark.anyio
async def test_unreadable_archives_have_safe_actionable_reasons() -> None:
    for content, expected in [
        (b"not a zip", "archive"),
        (archive("__MACOSX/archive.txt", "nested/.DS_Store", "Thumbs.db"), "empty"),
        (PlatformError(403, "private response"), "permission"),
    ]:
        platform, internal = AsyncMock(), AsyncMock()
        if isinstance(content, PlatformError):
            platform.download.side_effect = content
        else:
            platform.download.return_value = content
        await Intake(platform, internal, AsyncMock()).import_zip("org", "batch", "job", "file")
        internal.post.assert_awaited_once()
        report = internal.post.await_args.args[1]
        assert report["status"] == "failed"
        assert report["errors"][0]["code"] == expected
        assert "private response" not in str(report)


@pytest.mark.anyio
async def test_transient_archive_download_keeps_worker_retryable() -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.side_effect = PlatformError(503, "temporary")
    with pytest.raises(PlatformError):
        await Intake(platform, internal, AsyncMock()).import_zip("org", "batch", "job", "file")
    internal.post.assert_not_awaited()


@pytest.mark.anyio
async def test_full_error_list_and_limit_are_distinct_from_ignored_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive(
        "__MACOSX/sidecar.txt",
        "directory/bad\u202e.txt",
        "directory/notes.png",
        *[f"file-{n}.exe" for n in range(204)],
    )
    worker = Intake(platform, internal, AsyncMock(), max_zip_files=205)
    store = AsyncMock(side_effect=httpx.ConnectError("https://private.invalid/?token=example"))
    monkeypatch.setattr(worker, "_store", store)
    await worker.import_zip("org", "batch", "job", "archive")
    store.assert_awaited_once()
    internal.post.assert_awaited_once()
    report = internal.post.await_args.args[1]
    assert report["total"] == report["failed"] == 205
    issues = report["errors"]
    assert len(issues) == 206
    assert issues[-1]["code"] == "limit"
    assert issues[0]["file"] == "bad.txt"
    assert issues[0]["code"] == "unavailable"
    assert "private" not in str(report)
    assert "directory" not in str(report)
    assert issues[1]["code"] == "signature"
    assert issues[204]["row"] == 205
    assert issues[204]["code"] == "unsupported"


@pytest.mark.anyio
async def test_archive_scan_waits_before_opening_and_reports_a_block_permanently() -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.side_effect = [PlatformError(425, "pending"), PlatformError(451, "infected")]
    await Intake(platform, internal, AsyncMock()).import_zip("org", "batch", "job", "archive")
    assert platform.download.await_count == 2
    platform.download.assert_awaited_with("archive", org_id="org")
    internal.post.assert_awaited_once()
    status = internal.post.await_args.args[1]
    assert status["status"] == "failed"
    assert status["errors"][0]["code"] == "malware"


@pytest.mark.anyio
async def test_plan_limited_archive_never_admits_a_partial_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive(
        "first.pdf", "second.pdf", "__MACOSX/junk.pdf", ".DS_Store"
    )
    worker = Intake(platform, internal, AsyncMock())
    prepare = AsyncMock()
    monkeypatch.setattr(worker, "_store", prepare)
    await worker.import_zip("org", "batch", "job", "file", plan_limit=1)
    prepare.assert_not_awaited()
    internal.post.assert_awaited_once()
    path, report = internal.post.await_args.args
    assert path == "/imports/batch"
    assert report["status"] == "failed"
    assert report["total"] == report["failed"] == 2
    assert report["errors"][0]["code"] == "plan_limit"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("worker_limit", "api_limit", "plan_limit", "expected"),
    [
        (1, 5, 4, "service_limit"),
        (4, 1, 3, "service_limit"),
        (4, 1, None, "service_limit"),
        (4, 5, 1, "plan_limit"),
        (1, 1, 1, "plan_limit"),
        (1, 5, 2, "service_limit"),
    ],
)
async def test_new_zip_rejects_the_complete_batch_at_the_lower_limit(
    monkeypatch: pytest.MonkeyPatch,
    worker_limit: int,
    api_limit: int,
    plan_limit: int | None,
    expected: str,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive("a.txt", "b.txt", "c.txt", "__MACOSX/notes.txt")
    worker = Intake(platform, internal, AsyncMock(), max_zip_files=worker_limit)
    prepare = AsyncMock(return_value="unreadable")
    monkeypatch.setattr(worker, "_prepare_resume", prepare)
    await worker.import_zip(
        "org", "batch", "job", "file", plan_limit=plan_limit, intake_limit=api_limit
    )
    prepare.assert_not_awaited()
    internal.post.assert_awaited_once()
    report = internal.post.await_args.args[1]
    assert report["status"] == "failed"
    assert report["total"] == report["failed"] == 3
    assert report["errors"][0]["code"] == expected


@pytest.mark.anyio
async def test_zip_at_the_lower_limit_checks_all_visible_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    platform, internal = AsyncMock(), AsyncMock()
    platform.download.return_value = archive("a.txt", "b.txt", "__MACOSX/notes.txt", ".DS_Store")
    worker = Intake(platform, internal, AsyncMock(), max_zip_files=4)
    prepare = AsyncMock(return_value="unreadable")
    monkeypatch.setattr(worker, "_prepare_resume", prepare)
    await worker.import_zip("org", "batch", "job", "file", plan_limit=2, intake_limit=3)
    assert prepare.await_count == 2
    report = internal.post.await_args.args[1]
    assert report["status"] == "done"
    assert report["total"] == 2
