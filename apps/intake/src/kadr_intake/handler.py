import asyncio
import hashlib
import io
import mimetypes
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
import structlog

from kadr_common.events import CORE_TOPICS, INTERNAL_TOPICS, CloudEvent
from kadr_common.import_issues import DEFAULT_INTAKE_FILES, MESSAGES, filename, public_issue
from kadr_common.internal import InternalApiError, InternalClient, seg
from kadr_common.onboarding import ONBOARDING_TOPIC, start_change
from kadr_common.platform import (
    ParsedDocument,
    ParsedField,
    PlatformClient,
    PlatformError,
    PlatformUnavailableError,
)
from kadr_common.privacy_request import request_id as privacy_request_id
from kadr_common.shared_events import SHARED_TOPICS, shared_activity
from kadr_common.text import detect_locale, normalize_email, normalize_phone
from kadr_intake.image_resume import image_resume
from kadr_intake.resume_fields import resume_fields

log = structlog.get_logger(__name__)

TOPICS = [
    INTERNAL_TOPICS["intake_items"],
    CORE_TOPICS["application"],
    CORE_TOPICS["message"],
    CORE_TOPICS["dsr"],
    CORE_TOPICS["consent"],
    ONBOARDING_TOPIC,
    *SHARED_TOPICS,
]

RESUME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".rtf": "application/rtf",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def resume_image(suffix: str, header: bytes) -> bool:
    if suffix == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpeg", ".jpg"}:
        return header.startswith(b"\xff\xd8\xff")
    return False


def _safe_failure(
    error: PlatformError | InternalApiError | httpx.HTTPError, *, submitted: bool = False
) -> str:
    status = (
        error.response.status_code
        if isinstance(error, httpx.HTTPStatusError)
        else getattr(error, "status", None)
    )
    if status in {401, 403}:
        return MESSAGES["permission"]
    if status == 451:
        return MESSAGES["malware"]
    if status == 425:
        return MESSAGES["scan_pending"]
    return MESSAGES["unconfirmed" if submitted else "unavailable"]


class FileNotReadyError(Exception):
    pass


def fields_payload(doc: ParsedDocument) -> dict[str, Any]:
    return _fields_payload(resume_fields(doc))


def _fields_payload(fields: dict[str, ParsedField]) -> dict[str, Any]:
    return {
        key: {
            "value": field.value,
            "confidence": field.confidence,
            **(
                {"source": field.source}
                if key in {"phone", "email"} and field.source in {"pdf-layout", "ocr"}
                else {}
            ),
        }
        for key, field in fields.items()
    }


def email_from_layout(doc: ParsedDocument) -> bool:
    email = doc.fields.get("email")
    return bool(
        doc.method == "text" and email and (email.source == "pdf-layout" or email.confidence < 0.7)
    )


def phone_from_layout(doc: ParsedDocument) -> bool:
    return _phone_from_layout(doc)


def _phone_from_layout(doc: ParsedDocument, fields: dict[str, ParsedField] | None = None) -> bool:
    if doc.method != "text":
        return False
    phone = (fields if fields is not None else resume_fields(doc)).get("phone")
    return bool(phone and (phone.source == "pdf-layout" or phone.confidence < 0.7))


def contact_from(doc: ParsedDocument) -> tuple[str | None, list[str], list[str]]:
    return _contacts(resume_fields(doc))


def _contacts(fields: dict[str, ParsedField]) -> tuple[str | None, list[str], list[str]]:
    name = fields["name"].value if "name" in fields else None
    email = normalize_email(str(fields["email"].value)) if "email" in fields else None
    phone = normalize_phone(str(fields["phone"].value)) if "phone" in fields else None
    return (str(name) if name else None), [email] if email else [], [phone] if phone else []


@dataclass(frozen=True)
class PreparedResume:
    checksum: str
    stored: str
    status: str
    document: ParsedDocument
    metadata: dict[str, Any]


@dataclass
class Intake:
    platform: PlatformClient
    internal: InternalClient
    http: httpx.AsyncClient
    max_file_bytes: int = 10 * 1024 * 1024
    max_zip_files: int = DEFAULT_INTAKE_FILES
    shared_sources: dict[str, str] = field(default_factory=dict)
    zip_parallelism: int = 2

    async def __call__(self, topic: str, event: CloudEvent) -> None:
        if topic == ONBOARDING_TOPIC:
            change = start_change(event, self.shared_sources.get("pazira"))
            if change is not None:
                await self.internal.post("/onboarding-start", change.model_dump(mode="json"))
            return
        if topic in SHARED_TOPICS:
            notice = shared_activity(topic, event, self.shared_sources)
            if notice is not None:
                await self.internal.post("/shared-activity", notice.model_dump(mode="json"))
            return
        data = event.data
        tenant = event.tenantid or ""
        if topic == INTERNAL_TOPICS["intake_items"]:
            command = data.get("command")
            if command in ("process_file", "reparse"):
                await self.process_file(data["file_id"], data["core_file_id"], tenant)
            elif command == "import_zip":
                await self.import_zip(
                    tenant,
                    data["batch_id"],
                    data["job_id"],
                    data["core_file_id"],
                    plan_limit=data.get("plan_limit"),
                    intake_limit=data.get("intake_limit"),
                )
            return
        if event.type.startswith("core.message.") and data.get("product") not in (None, "kadr"):
            return
        match event.type:
            case "core.application.created":
                if tenant and topic == CORE_TOPICS["application"] and data.get("product") == "kadr":
                    await self.resana_application(data, tenant)
            case "core.application.withdrawn":
                if tenant and topic == CORE_TOPICS["application"] and data.get("product") == "kadr":
                    await self.withdrawn("resana", data["application_id"], tenant)
            case "core.consent.revoked" if tenant and topic == CORE_TOPICS["consent"]:
                product = data.get("product")
                partner = (product, data.get("purpose")) in (
                    ("jooya", "application"),
                    ("moaref", "referral"),
                    ("moaref", "moaref.referral"),
                )
                if partner or product in ("core", "kadr"):
                    await self.withdrawn("grant", data["grant_id"], tenant)
            case "core.message.received" if data.get("reply_ref"):
                text = str(data.get("body") or "") or await self.platform.message_text(
                    tenant, data["message_id"]
                )
                await self.internal.post(
                    "/messages/inbound",
                    {
                        "tenant_id": tenant,
                        "application_id": data["reply_ref"],
                        "channel": data.get("channel", "email"),
                        "body": text[:10_000],
                        "comms_message_id": data["message_id"],
                    },
                )
            case "core.message.delivered" | "core.message.failed" | "core.message.bounced":
                if tenant:
                    await self.internal.post(
                        "/messages/delivery",
                        {
                            "tenant_id": tenant,
                            "comms_message_id": data["message_id"],
                            "status": data.get("status", "delivered"),
                        },
                    )
            case "core.message.inbound_email":
                await self.inbound_email(tenant, data)
            case "core.dsr.requested" if topic == CORE_TOPICS["dsr"]:
                receipt = privacy_request_id(data)
                if receipt is None:
                    return
                await self.internal.post(
                    "/dsr",
                    {
                        "core_dsr_id": receipt,
                        "kind": data["kind"],
                        "subject": data["subject"],
                    },
                )
            case _:
                return

    async def _parse(
        self, core_file_id: str, *, tenant: str, application_id: str | None = None
    ) -> tuple[str, ParsedDocument | None, dict[str, Any]]:
        try:
            info = await self.platform.get_file(
                core_file_id, org_id=tenant, application_id=application_id
            )
        except PlatformUnavailableError:
            raise
        except PlatformError as exc:
            if exc.status != 404:
                raise
            log.warning("intake.file_missing", file=core_file_id)
            return "parse_failed", None, {}
        meta = {
            "sha256": info.sha256 or None,
            "size": info.size or None,
            "content_type": info.content_type,
        }
        if info.scan_status == "infected":
            return "rejected", None, {**meta, "rejected_reason": "malware"}
        if info.scan_status not in {"clean", "not_scanned"}:
            raise FileNotReadyError(core_file_id)
        if info.size > self.max_file_bytes:
            return "rejected", None, {**meta, "rejected_reason": "too_large"}
        try:
            doc = await self.platform.parse_document(
                core_file_id, org_id=tenant, application_id=application_id
            )
        except PlatformUnavailableError:
            raise
        except PlatformError as exc:
            log.warning("intake.parse_refused", file=core_file_id, status=exc.status)
            return "parse_failed", None, meta
        return ("parsed" if doc.status == "parsed" else "parse_failed"), doc, meta

    async def process_file(self, file_id: str, core_file_id: str, tenant: str) -> None:
        if not tenant:
            return
        try:
            binding = await self.internal.get(f"/files/{seg(file_id)}")
        except InternalApiError as exc:
            if exc.status == 404:
                return
            raise
        if binding.get("tenant_id") != tenant or binding.get("core_file_id") != core_file_id:
            return
        application_id = binding.get("resana_application_id")
        status, doc, meta = await self._parse(
            core_file_id, tenant=tenant, application_id=application_id
        )
        await self.internal.post(
            f"/files/{seg(file_id)}/parsed",
            {
                "status": status,
                "resana_application_id": application_id,
                "pages": doc.pages if doc else [],
                "fields": fields_payload(doc) if doc else {},
                **{k: v for k, v in meta.items() if v is not None},
            },
        )

    async def resana_application(self, data: dict[str, Any], tenant: str) -> None:
        try:
            job = await self.internal.get(f"/resana-jobs/{seg(data['job_id'])}")
        except InternalApiError as exc:
            if exc.status == 404:
                log.info("intake.unknown_resana_job", resana_job_id=data["job_id"])
                return
            raise
        if job["tenant_id"] != tenant:
            return
        try:
            app = await self.platform.get_resana_application(
                data["application_id"], org_id=tenant, grant_id=data.get("grant_id")
            )
        except PlatformError as exc:
            if exc.status == 404 or (
                exc.status == 403 and str(exc.body.get("type", "")).endswith("/grant_revoked")
            ):
                return
            raise
        if (
            app.get("id") != data["application_id"]
            or app.get("org_id") != tenant
            or app.get("job_id") != data["job_id"]
            or (data.get("grant_id") and app.get("grant_id") != data["grant_id"])
            or app.get("status") == "withdrawn"
        ):
            return
        applicant = app.get("applicant") or {}
        created = await self.internal.post(
            "/intake/applications",
            {
                "tenant_id": job["tenant_id"],
                "job_id": job["job_id"],
                "source_type": "resana",
                "source_channel": "resana",
                "external_id": app["id"],
                "name": applicant.get("name") or "کاندید رسانا",
                "emails": applicant.get("emails", []),
                "phones": applicant.get("phones", []),
                "core_file_id": app.get("file_id"),
                "file_name": app.get("file_name"),
                "content_type": app.get("content_type"),
                "resana_application_id": app["id"],
                "resana_user_id": app.get("user_id"),
                "grant_id": app.get("grant_id"),
                "cover_letter": app.get("cover_letter"),
                "locale": "fa" if applicant.get("locale") == "fa" else "en",
            },
            idempotency_key=f"resana:{app['id']}",
        )
        if created.get("file_id") and app.get("file_id"):
            await self.process_file(created["file_id"], app["file_id"], tenant)

    async def withdrawn(
        self, by: Literal["resana", "grant"], reference: object, tenant: str
    ) -> None:
        try:
            if by == "resana":
                found = await self.internal.get(f"/applications/by-resana/{seg(reference)}")
            else:
                found = await self.internal.get(f"/applications/by-grant/{seg(reference)}")
        except InternalApiError as exc:
            if exc.status == 404:
                return
            raise
        if found["tenant_id"] == tenant:
            expected = "resana_application_id" if by == "resana" else "grant_id"
            await self.internal.post(
                f"/applications/{seg(found['application_id'])}/withdrawn",
                {expected: str(reference)},
            )

    async def inbound_email(self, tenant: str, data: dict[str, Any]) -> None:
        sender = normalize_email(str(data.get("from") or ""))
        if not sender or not data.get("ref"):
            return
        created = await self.internal.post(
            "/intake/applications",
            {
                "tenant_id": tenant,
                "job_id": data["ref"],
                "source_type": "email",
                "source_channel": "inbound_email",
                "external_id": data["message_id"],
                "name": data.get("from_name") or sender.split("@", 1)[0],
                "emails": [sender],
                "core_file_id": data.get("file_id"),
                "file_name": data.get("file_name"),
                "content_type": data.get("content_type"),
                "cover_letter": str(data.get("body") or "")[:5000] or None,
                "locale": detect_locale(f"{data.get('subject') or ''} {data.get('body') or ''}"),
            },
            idempotency_key=f"email:{data['message_id']}",
        )
        if created.get("file_id") and data.get("file_id"):
            await self.process_file(created["file_id"], data["file_id"], tenant)

    async def _store(self, tenant: str, name: str, payload: bytes) -> str:
        suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        content_type = (
            RESUME_TYPES.get(suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream"
        )
        ticket = await self.platform.create_upload(
            tenant, name=name, content_type=content_type, size=len(payload)
        )
        res = await self.http.put(
            ticket.upload_url, content=payload, headers={"Content-Type": content_type}
        )
        res.raise_for_status()
        return ticket.file_id

    async def _prepare_resume(
        self, tenant: str, bundle: zipfile.ZipFile, entry: zipfile.ZipInfo, name: str, suffix: str
    ) -> PreparedResume | str:
        if entry.file_size > self.max_file_bytes:
            return "file is larger than 10 MB"
        try:
            payload = bundle.read(entry)
        except zipfile.BadZipFile, RuntimeError, zlib.error, EOFError, OSError:
            return "unreadable ZIP entry"
        image = RESUME_TYPES[suffix].startswith("image/")
        if image and not resume_image(suffix, payload[:8]):
            return "invalid image signature"
        try:
            stored = await self._store(tenant, name, payload)
            for delay in (0.0, 0.25, 0.5, 1.0, 2.0, 4.0):
                if delay:
                    await asyncio.sleep(delay)
                try:
                    status, doc, meta = await self._parse(stored, tenant=tenant)
                    break
                except FileNotReadyError:
                    continue
            else:
                return "malware scan pending; retry this file"
            if status != "parsed" or not doc:
                reason = meta.get("rejected_reason")
                if reason in ("malware", "too_large"):
                    return MESSAGES[str(reason)]
                return MESSAGES["unreadable"]
            if image:
                doc = await asyncio.to_thread(image_resume, doc, payload)
            return PreparedResume(
                hashlib.sha256(payload).hexdigest()[:24], stored, status, doc, meta
            )
        except (PlatformError, InternalApiError, httpx.HTTPError) as exc:
            return _safe_failure(exc)

    async def _admit_resume(
        self,
        tenant: str,
        batch_id: str,
        job_id: str,
        name: str,
        resume: PreparedResume,
        row: int,
        archive_id: str,
    ) -> str | None:
        fields = resume_fields(resume.document)
        person, emails, phones = _contacts(fields)
        if not (emails or phones):
            return MESSAGES["missing_contact"]
        parsed = {
            "status": resume.status,
            "pages": resume.document.pages,
            "fields": _fields_payload(fields),
            **{k: v for k, v in resume.metadata.items() if v is not None},
        }
        try:
            created = await self.internal.post(
                "/intake/applications",
                {
                    "tenant_id": tenant,
                    "job_id": job_id,
                    "source_type": "import",
                    "source_channel": "zip",
                    "contacts_from_ocr": resume.document.method == "ocr",
                    "phone_from_layout": _phone_from_layout(resume.document, fields),
                    "email_from_layout": email_from_layout(resume.document),
                    "external_id": f"{batch_id}:{resume.checksum}",
                    "name": person or name.rsplit(".", 1)[0],
                    "emails": emails,
                    "phones": phones,
                    "core_file_id": resume.stored,
                    "file_name": name,
                    "content_type": resume.metadata.get("content_type"),
                    "batch_id": batch_id,
                    "batch_file_id": archive_id,
                    "batch_row": row,
                    "parsed": parsed,
                },
            )
            if created.get("file_id") and not created.get("parsed_inline"):
                await self.internal.post(f"/files/{seg(created['file_id'])}/parsed", parsed)
        except InternalApiError as exc:
            if exc.status in {400, 422}:
                return MESSAGES["invalid_record"]
            return _safe_failure(exc, submitted=True)
        except (PlatformError, httpx.HTTPError) as exc:
            return _safe_failure(exc, submitted=True)
        return None

    async def import_zip(
        self,
        tenant: str,
        batch_id: str,
        job_id: str,
        core_file_id: str,
        *,
        plan_limit: int | None = None,
        intake_limit: int | None = None,
    ) -> None:
        binding = {"tenant_id": tenant, "job_id": job_id, "file_id": core_file_id}
        try:
            for delay in (0.25, 0.5, 1.0, 2.0, 4.0):
                try:
                    archive = await self.platform.download(core_file_id, org_id=tenant)
                    break
                except PlatformError as exc:
                    if exc.status != 425:
                        raise
                    await asyncio.sleep(delay)
            else:
                archive = await self.platform.download(core_file_id, org_id=tenant)
        except PlatformError as exc:
            if exc.status not in {401, 403, 404, 410, 422, 425, 451}:
                raise
            await self.internal.post(
                f"/imports/{seg(batch_id)}",
                {
                    **binding,
                    "status": "failed",
                    "errors": [public_issue({"row": 0, "error": _safe_failure(exc)})],
                },
            )
            return
        errors: list[dict[str, Any]] = []
        total = failed = 0
        try:
            bundle = zipfile.ZipFile(io.BytesIO(archive))
        except zipfile.BadZipFile:
            await self.internal.post(
                f"/imports/{seg(batch_id)}",
                {
                    **binding,
                    "status": "failed",
                    "errors": [public_issue({"row": 0, "code": "archive"})],
                },
            )
            return
        entries = [
            e
            for e in bundle.infolist()
            if not e.is_dir()
            and not e.filename.startswith("__MACOSX/")
            and filename(e.filename) not in {".DS_Store", "Thumbs.db"}
        ]
        if not entries:
            bundle.close()
            await self.internal.post(
                f"/imports/{seg(batch_id)}",
                {
                    **binding,
                    "status": "failed",
                    "errors": [public_issue({"row": 0, "code": "empty"})],
                },
            )
            return
        service_cap = self.max_zip_files
        if intake_limit is not None:
            service_cap = min(service_cap, intake_limit) if type(intake_limit) is int else 0
        issue = None
        if plan_limit is not None and (type(plan_limit) is not int or len(entries) > plan_limit):
            issue = "plan_limit"
        if (
            (intake_limit is not None or plan_limit is not None)
            and len(entries) > service_cap
            and (type(plan_limit) is not int or service_cap < plan_limit)
        ):
            issue = "service_limit"
        if issue:
            bundle.close()
            await self.internal.post(
                f"/imports/{seg(batch_id)}",
                {
                    **binding,
                    "status": "failed",
                    "total": len(entries),
                    "failed": len(entries),
                    "errors": [public_issue({"row": 0, "code": issue})],
                },
            )
            return
        readers = asyncio.Semaphore(self.zip_parallelism)
        window = self.zip_parallelism * 2 if self.zip_parallelism > 1 else 1
        pending: list[tuple[int, str, asyncio.Task[PreparedResume | str]]] = []

        async def prepare(entry: zipfile.ZipInfo, name: str, suffix: str) -> PreparedResume | str:
            if suffix not in RESUME_TYPES:
                return MESSAGES["unsupported"]
            async with readers:
                return await self._prepare_resume(tenant, bundle, entry, name, suffix)

        async def admit_next() -> None:
            nonlocal failed
            row, name, task = pending.pop(0)
            prepared = await task
            error = (
                prepared
                if isinstance(prepared, str)
                else await self._admit_resume(
                    tenant, batch_id, job_id, name, prepared, row, core_file_id
                )
            )
            if error:
                failed += 1
                errors.append(public_issue({"row": row, "file": name, "error": error}))

        with bundle:
            async with asyncio.TaskGroup() as group:
                for entry in entries[: self.max_zip_files]:
                    name = filename(entry.filename)
                    suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
                    total += 1
                    task = group.create_task(prepare(entry, name, suffix))
                    pending.append((total, name, task))
                    if len(pending) >= window:
                        await admit_next()
                while pending:
                    await admit_next()
        if len(entries) > self.max_zip_files:
            errors.append(public_issue({"row": 0, "code": "limit"}))
        await self.internal.post(
            f"/imports/{seg(batch_id)}",
            {**binding, "total": total, "failed": failed, "errors": errors, "status": "done"},
        )
