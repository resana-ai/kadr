import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from kadr_api.context import PublicSession, tenant_ctx
from kadr_api.db import system_session
from kadr_api.domain.lifecycle import StageCategory
from kadr_api.domain.notifications import notice
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateFile,
    CandidateMessage,
    CareersSite,
    DsrTask,
    ImportBatch,
    Job,
    JobPosting,
    Org,
    Outbox,
)
from kadr_api.relay import ANSWERS
from kadr_api.security import Service
from kadr_api.services import (
    candidates,
    hire_records,
    publishing,
    screening,
    shared_activity,
    sourcing,
)
from kadr_api.services.applications import create_application, stage_by_category, withdraw
from kadr_api.services.careers import mark_received
from kadr_api.services.messaging import message_candidate, record_delivery
from kadr_api.services.org import org_locale
from kadr_api.services.privacy import match_subject
from kadr_common.delivery import core_says
from kadr_common.ids import new_id
from kadr_common.import_issues import public_issue
from kadr_common.onboarding import StartChange
from kadr_common.platform import PlatformError
from kadr_common.privacy_request import request_id as privacy_request_id
from kadr_common.shared_events import SharedActivity

router = APIRouter(prefix="/internal/v1", include_in_schema=False)

TAGS = {
    "parse_failed": {"en": "Résumé not parsed", "fa": "خوانده نشد"},
    "invalid_file": {"en": "Invalid file", "fa": "فایل خراب است"},
}


async def _ctx(request: Request, session: Any, tenant_id: str, principal: Any) -> Any:
    return await tenant_ctx(
        request,
        session,
        tenant_id,
        request.app.state.platform,
        replace(principal, org_id=tenant_id),
    )


@router.post("/onboarding-start")
async def onboarding_start(
    body: StartChange, principal: Service, request: Request, session: PublicSession
) -> dict[str, bool]:
    if principal.client_id != "kadr-intake":
        raise ProblemError(403, "forbidden", "Only Kadr intake can forward onboarding dates")
    ctx = await _ctx(request, session, body.tenant_id, principal)
    return {"recorded": await hire_records.apply_start(ctx, body)}


@router.post("/shared-activity")
async def shared_milestone(
    body: SharedActivity, principal: Service, request: Request, session: PublicSession
) -> dict[str, bool]:
    if principal.client_id != "kadr-intake":
        raise ProblemError(403, "forbidden", "Only Kadr intake can forward Shared activity")
    ctx = await _ctx(request, session, body.tenant_id, principal)
    return {"recorded": await shared_activity.record(ctx, body)}


@router.get("/publications/{publication_id}")
async def publication(
    publication_id: str, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    posting = await session.get(JobPosting, publication_id)
    if posting is None:
        raise not_found("publication")
    job = await session.get(Job, posting.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    ctx = await _ctx(request, session, posting.tenant_id, principal)
    return {
        "id": posting.id,
        "tenant_id": posting.tenant_id,
        "job_id": job.id,
        "channel": posting.channel,
        "mode": posting.mode,
        "connection_id": posting.connection_id,
        "status": posting.status,
        "variant_text": posting.variant_text,
        "tracking_code": posting.tracking_code,
        "tracking_url": publishing.tracking_url(ctx, posting.tracking_code),
        "scheduled_at": posting.scheduled_at,
        "external_ref": posting.external_ref,
        "label": posting.channel_label,
        "version": posting.version,
        "links": publishing.board_links(posting),
        "board": await publishing.companion_job(ctx, job, posting)
        if posting.mode == "companion"
        else None,
        "job": {
            "id": job.id,
            "title": job.title,
            "title_en": job.title_en,
            "status": job.status,
            "city": job.city,
            "remote_type": job.remote_type,
            "employment_type": job.employment_type,
            "description_fa": job.description_fa,
            "description_en": job.description_en,
            "careers_url": await publishing.careers_job_url(ctx, job),
            "resana_job_id": job.resana_job_id,
            **(
                {
                    "seniority": job.seniority,
                    **(
                        {"skills": await publishing.public_skills(ctx, job)}
                        if job.criteria_confirmed_by
                        else {}
                    ),
                    "salary": publishing.marketplace_salary(job),
                }
                if posting.mode == "resana"
                else {}
            ),
        },
    }


@router.get("/jobs/{job_id}/publications")
async def job_publications(
    job_id: str, principal: Service, session: PublicSession
) -> dict[str, Any]:
    rows = (await session.scalars(select(JobPosting).where(JobPosting.job_id == job_id))).all()
    return {
        "items": [
            {
                "id": p.id,
                "channel": p.channel,
                "mode": p.mode,
                "status": p.status,
                "connection_id": p.connection_id,
                "external_ref": p.external_ref,
                "tenant_id": p.tenant_id,
                "url": p.url,
                "label": p.channel_label,
                "links": publishing.board_links(p),
            }
            for p in rows
        ]
    }


class StatusIn(BaseModel):
    status: str | None = None
    url: str | None = None
    external_ref: str | None = None
    error: str | None = None
    stats: dict[str, int] = Field(default_factory=dict)
    resana_job_id: str | None = None
    links: dict[str, str | None] | None = None


@router.post("/publications/{publication_id}/status")
async def publication_status(
    publication_id: str,
    body: StatusIn,
    principal: Service,
    request: Request,
    session: PublicSession,
) -> dict[str, Any]:
    posting = await session.get(JobPosting, publication_id)
    if posting is None:
        raise not_found("publication")
    ctx = await _ctx(request, session, posting.tenant_id, principal)
    if posting.status == "removed" and body.status not in ("removed", None):
        return {"id": posting.id, "status": posting.status, "ignored": True}
    await publishing.apply_status_update(ctx, posting, body.model_dump(exclude_none=True))
    return {"id": posting.id, "status": posting.status}


class BoardApplicantsIn(BaseModel):
    applicants: list[dict[str, Any]] = Field(default_factory=list, max_length=200)


@router.post("/publications/{publication_id}/applicants")
async def publication_applicants(
    publication_id: str,
    body: BoardApplicantsIn,
    principal: Service,
    request: Request,
    session: PublicSession,
) -> dict[str, Any]:
    posting = await session.get(JobPosting, publication_id)
    if posting is None:
        raise not_found("publication")
    job = await session.get(Job, posting.job_id)
    if job is None:
        raise not_found("job")
    ctx = await _ctx(request, session, posting.tenant_id, principal)
    batch = await sourcing.import_applicants(
        ctx, job, posting.channel, body.applicants, posting=posting
    )
    return {
        "id": posting.id,
        "created": batch.created,
        "updated": batch.updated,
        "skipped": batch.skipped,
        "problems": batch.problems[:20],
    }


@router.get("/resana-jobs/{resana_job_id}")
async def by_resana_job(
    resana_job_id: str, principal: Service, session: PublicSession
) -> dict[str, Any]:
    job = await session.scalar(select(Job).where(Job.resana_job_id == resana_job_id))
    if job is None:
        raise not_found("job")
    return {"job_id": job.id, "tenant_id": job.tenant_id}


@router.get("/files/{file_id}")
async def file_info(file_id: str, principal: Service, session: PublicSession) -> dict[str, Any]:
    row = await session.get(CandidateFile, file_id)
    if row is None:
        raise not_found("file")
    app = await session.get(Application, row.application_id) if row.application_id else None
    if row.application_id and (
        app is None
        or app.tenant_id != row.tenant_id
        or app.candidate_id != row.candidate_id
        or app.status == "withdrawn"
        or (app.resana_application_id and app.resume_file_id != row.id)
        or (app.source_type == "resana" and not app.resana_application_id)
    ):
        raise not_found("file")
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "core_file_id": row.core_file_id,
        "resana_application_id": app.resana_application_id if app else None,
        "candidate_id": row.candidate_id,
        "application_id": row.application_id,
        "parse_status": row.parse_status,
    }


class ParsedIn(BaseModel):
    status: str
    resana_application_id: str | None = None
    pages: list[str] = Field(default_factory=list)
    fields: dict[str, Any] = Field(default_factory=dict)
    sha256: str | None = None
    size: int | None = None
    content_type: str | None = None
    rejected_reason: str | None = None


@router.post("/files/{file_id}/parsed")
async def file_parsed(
    file_id: str, body: ParsedIn, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    row = await session.get(CandidateFile, file_id)
    if row is None:
        raise not_found("file")
    ctx = await _ctx(request, session, row.tenant_id, principal)
    app = (
        await session.get(Application, row.application_id, with_for_update=True)
        if row.application_id
        else None
    )
    if row.application_id and (
        app is None
        or app.status == "withdrawn"
        or app.tenant_id != row.tenant_id
        or app.candidate_id != row.candidate_id
        or body.resana_application_id != app.resana_application_id
        or (app.resana_application_id and app.resume_file_id != row.id)
    ):
        return {"file_id": row.id, "duplicate_suggestions": [], "ignored": True}
    recovered = row.parse_attempts > 0 and body.status == "parsed"
    row.parse_status = body.status
    row.parse_attempts += 1
    row.parsed_pages = body.pages
    row.parsed_at = ctx.now
    row.sha256 = body.sha256 or row.sha256
    row.size = body.size or row.size
    row.content_type = body.content_type or row.content_type
    cand = await session.get(Candidate, row.candidate_id, with_for_update=True)
    suggestions = []
    if cand is not None and body.status == "parsed":
        sources = dict(cand.field_sources or {})
        profile = dict(cand.profile or {})
        for key, field in body.fields.items():
            value, confidence = field.get("value"), float(field.get("confidence", 0))
            if key in (
                "email",
                "phone",
                "name",
                "photo",
                "birth_date",
                "gender",
                "marital_status",
                "military_status",
            ):
                continue
            if sources.get(f"profile.{key}", {}).get("source") == "manual":
                continue
            profile[key] = value
            sources[f"profile.{key}"] = {
                "source": "parsed",
                "confidence": confidence,
                "low_confidence": confidence < 0.7,
            }
        if body.fields.get("headline") and not cand.headline:
            cand.headline = str(body.fields["headline"]["value"])[:300]
        if body.fields.get("city") and not cand.city:
            cand.city = str(body.fields["city"]["value"])
        if body.fields.get("links"):
            cand.links = sorted(set(cand.links) | set(body.fields["links"]["value"] or []))
        extra_emails = [body.fields["email"]["value"]] if body.fields.get("email") else []
        extra_phones = [body.fields["phone"]["value"]] if body.fields.get("phone") else []
        if extra_emails or extra_phones:
            previous_emails, previous_phones = await candidates.contacts_of(ctx, cand.id)
            can_add = await candidates.is_only_from(ctx, cand, row.application_id)
            await candidates.attach_contacts(
                ctx,
                cand,
                [str(e) for e in extra_emails if not previous_emails],
                [str(p) for p in extra_phones if not previous_phones],
                add=can_add,
            )
            if can_add:
                await session.flush()
                next_emails, next_phones = await candidates.contacts_of(ctx, cand.id)
                for kind, previous, current in (
                    ("email", previous_emails, next_emails),
                    ("phone", previous_phones, next_phones),
                ):
                    if previous or not current:
                        continue
                    field = body.fields[kind]
                    confidence = float(field.get("confidence", 0))
                    uncertain = (
                        row.content_type.startswith("image/")
                        or field.get("source") in ("ocr", "pdf-layout")
                        or bool(field.get("low_confidence"))
                        or not (0.7 <= confidence <= 1)
                    )
                    if uncertain:
                        sources[kind] = {
                            "source": "parsed",
                            "low_confidence": True,
                            "confidence": min(0.69, max(0.0, confidence)),
                        }
                        cand.bump()
                if row.content_type == "application/pdf":
                    await candidates.corroborate_pdf_contacts(ctx, cand, body.fields, sources)
        cand.profile = profile
        cand.field_sources = sources
        candidates.reindex(cand, body.pages)
        suggestions = [s.id for s in await candidates.suggest_probable_duplicates(ctx, cand)]
    if app is not None:
        was_pending = app.intake_status == "pending"
        app.intake_status = (
            "complete"
            if body.status == "parsed"
            else ("rejected_file" if body.status == "rejected" else "parse_failed")
        )
        if body.status == "parse_failed":
            app.tags = sorted(set(app.tags) | {TAGS["parse_failed"][await org_locale(ctx)]})
        if body.status == "rejected":
            app.tags = sorted(set(app.tags) | {TAGS["invalid_file"][await org_locale(ctx)]})
        if was_pending:
            await mark_received(ctx, app)
        elif recovered and app.status == "active":
            ctx.command(
                "screening_requests",
                app.id,
                {
                    "command": "screen",
                    "application_id": app.id,
                    "job_id": app.job_id,
                    "reason": "reparsed",
                },
            )
        ctx.activity(
            "application.parsed",
            application_id=app.id,
            job_id=app.job_id,
            actor={"type": "service", "id": "kadr-intake"},
            meta={"status": body.status},
        )
        ctx.push_live("application.updated", job_id=app.job_id, application_id=app.id)
    return {"file_id": row.id, "duplicate_suggestions": suggestions}


class IntakeApplicationIn(BaseModel):
    tenant_id: str
    job_id: str
    source_type: str
    source_channel: str | None = None
    contacts_from_ocr: bool = False
    phone_from_layout: bool = False
    email_from_layout: bool = False
    external_id: str
    name: str
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    city: str | None = None
    headline: str | None = None
    links: list[str] = Field(default_factory=list)
    core_file_id: str | None = None
    file_name: str | None = None
    content_type: str | None = None
    resana_application_id: str | None = None
    resana_user_id: str | None = None
    grant_id: str | None = None
    cover_letter: str | None = None
    batch_id: str | None = None
    batch_file_id: str | None = None
    batch_row: int | None = Field(default=None, ge=1)
    parsed: ParsedIn | None = None
    locale: str = "en"


@router.post("/intake/applications")
async def intake_application(
    body: IntakeApplicationIn, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx = await _ctx(request, session, body.tenant_id, principal)
    job = await session.get(Job, body.job_id)
    if job is None or job.tenant_id != body.tenant_id:
        raise not_found("job")
    batch = None
    if body.batch_id:
        if principal.client_id != "kadr-intake" or (body.source_type, body.source_channel) != (
            "import",
            "zip",
        ):
            raise ProblemError(403, "forbidden")
        batch = await session.get(ImportBatch, body.batch_id, with_for_update=True)
        if (
            batch is None
            or batch.kind != "zip"
            or batch.tenant_id != ctx.tenant
            or batch.job_id != job.id
            or (body.batch_file_id is not None and batch.file_id != body.batch_file_id)
        ):
            raise not_found("import")
        if body.parsed is None and (body.batch_row is not None or body.batch_file_id is not None):
            raise ProblemError(422, "validation-error")
        if body.parsed is not None:
            if (
                not body.batch_file_id
                or not body.core_file_id
                or body.batch_row is None
                or body.parsed.status != "parsed"
                or body.parsed.resana_application_id
                or body.resana_application_id
                or body.resana_user_id
                or body.grant_id
            ):
                raise ProblemError(422, "validation-error")
            if any(r.get("row") == body.batch_row for r in batch.rows):
                return {"created": False, "replayed": True, "parsed_inline": True}
        if batch.status not in ("queued", "running"):
            raise ProblemError(409, "invalid-stage-transition")
    elif body.parsed is not None or body.batch_file_id is not None or body.batch_row is not None:
        raise ProblemError(422, "validation-error")
    if body.resana_application_id:
        if principal.client_id != "kadr-intake" or body.source_type != "resana":
            raise ProblemError(403, "forbidden")
        await session.refresh(job, with_for_update=True)
        existing = await session.scalar(
            select(Application).where(
                Application.resana_application_id == body.resana_application_id
            )
        )
        if existing is not None:
            if (
                existing.job_id != job.id
                or existing.tenant_id != ctx.tenant
                or existing.grant_id != body.grant_id
            ):
                raise not_found("application")
            return {
                "application_id": existing.id,
                "candidate_id": existing.candidate_id,
                "created": False,
                "file_id": existing.resume_file_id
                if existing.status == "active" and existing.intake_status == "pending"
                else None,
            }
    cand, _ = await candidates.upsert_candidate(
        ctx,
        name=body.name,
        emails=body.emails,
        phones=body.phones,
        city=body.city,
        headline=body.headline,
        links=body.links,
        resana_user_id=body.resana_user_id,
        source=body.source_type,
        entered_by_applicant=body.source_type != "import",
        extracted_contacts=body.source_type == "import" and body.source_channel == "zip",
        phone_from_layout=body.phone_from_layout,
        email_from_layout=body.email_from_layout,
        image_contacts=body.contacts_from_ocr or body.content_type in {"image/png", "image/jpeg"},
    )
    renewed = False
    if body.resana_application_id and body.resana_user_id:
        previous = await session.scalar(
            select(Application)
            .where(
                Application.candidate_id == cand.id,
                Application.job_id == job.id,
                Application.tenant_id == ctx.tenant,
            )
            .with_for_update()
        )
        if previous is not None:
            if (
                previous.status in ("rejected", "hired")
                or (previous.grant_id and previous.grant_id == body.grant_id)
                or (previous.grant_id and not body.grant_id)
                or (previous.status == "withdrawn" and not body.grant_id)
            ):
                raise not_found("application")
            if previous.grant_id and previous.status in ("active", "rejection_scheduled"):
                await withdraw(ctx, previous, job, by_candidate=True)
            if previous.status == "withdrawn":
                initial = await stage_by_category(ctx, job, StageCategory.APPLIED)
                previous.status = "active"
                previous.stage_id = initial.id
                previous.stage_entered_at = previous.applied_at = ctx.now
                previous.withdrawn_at = previous.rejection_send_at = previous.undo_until = None
                previous.previous_stage_id = previous.rejection_message_id = None
                previous.rejection_reason_code = previous.rejected_by = None
                previous.rejection_notified = False
                previous.screening_status = "pending" if job.auto_screen else "skipped"
                previous.band = None
                previous.revealed_to = []
                previous.first_reviewed_at = None
                ctx.activity("application.reopened", application_id=previous.id, job_id=job.id)
                renewed = True
            previous.resana_application_id = body.resana_application_id
            previous.grant_id = body.grant_id
            previous.cover_letter = body.cover_letter
            previous.resume_file_id = None
            previous.intake_status = "pending" if body.core_file_id else "complete"
            previous.bump()
    posting = None
    if body.source_type == "board" and body.source_channel:
        posting = await session.scalar(
            select(JobPosting)
            .where(
                JobPosting.job_id == job.id,
                JobPosting.channel == body.source_channel,
                JobPosting.status != "removed",
            )
            .order_by(JobPosting.created_at.desc())
        )
    app, created = await create_application(
        ctx,
        candidate=cand,
        job=job,
        source_type=body.source_type,
        source_channel=body.source_channel,
        posting_id=posting.id if posting else None,
        cover_letter=body.cover_letter,
        resana_application_id=body.resana_application_id,
        grant_id=body.grant_id,
        intake_status="pending" if body.core_file_id else "complete",
        locale=body.locale if body.locale in ("fa", "en") else "en",
    )
    file_id = None
    if body.core_file_id and (created or body.resana_user_id or not app.resume_file_id):
        f = CandidateFile(
            id=new_id("file"),
            tenant_id=ctx.tenant,
            candidate_id=cand.id,
            application_id=app.id,
            core_file_id=body.core_file_id,
            name=body.file_name or "resume",
            content_type=body.content_type or "application/pdf",
            kind="resume",
            parse_status="pending",
        )
        session.add(f)
        app.resume_file_id = f.id
        app.intake_status = "pending"
        file_id = f.id
    elif created or renewed:
        await mark_received(ctx, app)
    if created and posting is not None:
        posting.applies += 1
    if batch is not None:
        if body.parsed is not None:
            if file_id:
                await session.flush()
                parsed = await file_parsed(file_id, body.parsed, principal, request, session)
                if parsed.get("ignored"):
                    raise ProblemError(409, "invalid-stage-transition")
            batch.rows = [*batch.rows, {"row": body.batch_row}]
        batch.status = "running"
        batch.succeeded += 1
    if created and body.source_type in ("resana", "email") and job.auto_ack:
        await message_candidate(ctx, app, "ack", channels=("email",))
    return {
        "application_id": app.id,
        "candidate_id": cand.id,
        "created": created,
        "file_id": file_id,
        **({"parsed_inline": True} if body.parsed is not None else {}),
    }


class BatchUpdateIn(BaseModel):
    tenant_id: str | None = None
    job_id: str | None = None
    file_id: str | None = None
    total: int | None = Field(default=None, ge=0)
    failed: int | None = Field(default=None, ge=0)
    errors: list[dict[str, Any]] | None = None
    status: str | None = None


@router.post("/imports/{batch_id}")
async def update_batch(
    batch_id: str, body: BatchUpdateIn, principal: Service, session: PublicSession
) -> dict[str, Any]:
    if principal.client_id != "kadr-intake":
        raise ProblemError(403, "forbidden")
    batch = await session.get(ImportBatch, batch_id, with_for_update=True)
    if (
        batch is None
        or batch.kind != "zip"
        or (body.tenant_id is not None and body.tenant_id != batch.tenant_id)
        or (body.job_id is not None and body.job_id != batch.job_id)
        or (body.file_id is not None and body.file_id != batch.file_id)
    ):
        raise not_found("import")
    if batch.status in {"done", "failed"}:
        return {"id": batch.id, "status": batch.status}
    if body.errors is not None:
        saved = {r.get("row") for r in batch.rows}
        issues = [public_issue(item) for item in body.errors]
        batch.errors = [item for item in issues if item["row"] not in saved]
        if body.failed is not None:
            batch.failed = max(0, body.failed - (len(issues) - len(batch.errors)))
    elif body.failed is not None:
        batch.failed = body.failed
    if body.total is not None:
        batch.total = body.total
    if body.status is not None:
        batch.status = body.status
    return {"id": batch.id, "status": batch.status}


@router.get("/applications/{application_id}/screening-input")
async def screening_input(
    application_id: str, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    app = await session.get(Application, application_id)
    if app is None or app.status != "active":
        raise not_found("application")
    ctx = await _ctx(request, session, app.tenant_id, principal)
    return await screening.screening_input(ctx, app)


@router.post("/applications/{application_id}/screening-result")
async def screening_result(
    application_id: str,
    body: dict[str, Any],
    principal: Service,
    request: Request,
    session: PublicSession,
) -> dict[str, Any]:
    app = await session.get(Application, application_id, with_for_update=True)
    if app is None:
        raise not_found("application")
    if app.status != "active":
        return {"application_id": app.id, "result_id": None, "screening_status": "skipped"}
    ctx = await _ctx(request, session, app.tenant_id, principal)
    row = await screening.store_result(ctx, app, body)
    return {
        "application_id": app.id,
        "result_id": row.id if row else None,
        "screening_status": app.screening_status,
    }


@router.get("/applications/by-resana/{resana_application_id}")
async def by_resana(
    resana_application_id: str, principal: Service, session: PublicSession
) -> dict[str, Any]:
    app = await session.scalar(
        select(Application).where(Application.resana_application_id == resana_application_id)
    )
    if app is None:
        raise not_found("application")
    return {"application_id": app.id, "tenant_id": app.tenant_id, "job_id": app.job_id}


@router.get("/applications/by-grant/{grant_id}")
async def by_grant(grant_id: str, principal: Service, session: PublicSession) -> dict[str, Any]:
    app = await session.scalar(select(Application).where(Application.grant_id == grant_id))
    if app is None:
        raise not_found("application")
    return {"application_id": app.id, "tenant_id": app.tenant_id, "job_id": app.job_id}


class WithdrawIn(BaseModel):
    reason: str | None = None
    resana_application_id: str | None = None
    grant_id: str | None = None


@router.post("/applications/{application_id}/withdrawn")
async def withdrawn(
    application_id: str,
    body: WithdrawIn,
    principal: Service,
    request: Request,
    session: PublicSession,
) -> dict[str, Any]:
    app = await session.get(Application, application_id, with_for_update=True)
    if app is None:
        raise not_found("application")
    if (body.resana_application_id and app.resana_application_id != body.resana_application_id) or (
        body.grant_id and app.grant_id != body.grant_id
    ):
        return {"application_id": app.id, "status": app.status}
    ctx = await _ctx(request, session, app.tenant_id, principal)
    job = await session.get(Job, app.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    if app.status in ("active", "rejection_scheduled"):
        await withdraw(ctx, app, job, by_candidate=True)
    return {"application_id": app.id, "status": app.status}


class InboundMessageIn(BaseModel):
    tenant_id: str
    application_id: str
    channel: str
    body: str = Field(max_length=10_000)
    comms_message_id: str


@router.post("/messages/inbound")
async def inbound_message(
    body: InboundMessageIn, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    app = await session.get(Application, body.application_id)
    if app is None or app.tenant_id != body.tenant_id:
        raise not_found("application")
    ctx = await _ctx(request, session, app.tenant_id, principal)
    existing = await session.scalar(
        select(CandidateMessage).where(CandidateMessage.comms_message_id == body.comms_message_id)
    )
    if existing:
        return {"message_id": existing.id}
    msg = CandidateMessage(
        id=new_id("msg"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        direction="in",
        kind="reply",
        channel=body.channel,
        body=body.body,
        comms_message_id=body.comms_message_id,
        status="received",
        send_at=datetime.now(UTC),
        sent_at=datetime.now(UTC),
        created_by="candidate",
    )
    session.add(msg)
    app.last_activity_at = ctx.now
    ctx.activity(
        "message.received",
        application_id=app.id,
        job_id=app.job_id,
        ref=msg.id,
        actor={"type": "candidate", "id": app.candidate_id},
    )
    ctx.notify(
        [app.owner_id or ""],
        "candidate_reply",
        notice("candidate_reply"),
        body.body[:120],
        link=f"/applications/{app.id}",
    )
    return {"message_id": msg.id}


class DeliveryIn(BaseModel):
    tenant_id: str
    comms_message_id: str
    status: str


@router.post("/messages/delivery")
async def delivery(body: DeliveryIn, principal: Service, session: PublicSession) -> dict[str, Any]:
    msg = await record_delivery(session, body.tenant_id, body.comms_message_id, body.status)
    return {"message_id": msg.id if msg else None}


class DsrIn(BaseModel):
    core_dsr_id: str
    kind: str
    subject: dict[str, Any]

    @model_validator(mode="before")
    @classmethod
    def check_request(cls, data: Any) -> Any:
        if isinstance(data, dict):
            receipt = privacy_request_id({**data, "dsr_id": data.get("core_dsr_id")})
            if receipt is None:
                raise ValueError("Data request excludes Kadr")
        return data


@router.post("/dsr")
async def dsr(
    body: DsrIn, principal: Service, request: Request, session: PublicSession
) -> dict[str, Any]:
    kinds = {
        "access": "export",
        "export": "export",
        "portability": "export",
        "delete": "delete",
        "erasure": "delete",
    }
    kind = kinds.get(body.kind)
    if kind is None:
        raise ProblemError(422, "validation-error", f"unknown DSR kind {body.kind}")
    orgs = (await session.scalars(select(Org.id))).all()
    created = []
    for tenant in orgs:
        ctx = await _ctx(request, session, tenant, principal)
        existing = await session.scalar(
            select(DsrTask).where(DsrTask.core_dsr_id == f"{body.core_dsr_id}:{tenant}")
        )
        if existing:
            continue
        matched = await match_subject(ctx, body.subject)
        if not matched:
            continue
        task = DsrTask(
            id=new_id("dsr"),
            tenant_id=tenant,
            core_dsr_id=f"{body.core_dsr_id}:{tenant}",
            kind=kind,
            subject=body.subject,
            matched_candidate_ids=matched,
            status="open",
            due_at=ctx.now + timedelta(hours=72),
            result={},
            source="core",
        )
        session.add(task)
        created.append(task.id)
    known = await session.scalar(
        select(DsrTask.id)
        .where(DsrTask.core_dsr_id.startswith(f"{body.core_dsr_id}:", autoescape=True))
        .limit(1)
    )
    if not created and known is None:
        summary = {"kind": kind, "orgs": 0, "candidates": 0}
        try:
            await request.app.state.platform.dsr_result(
                body.core_dsr_id, status="completed", summary=summary
            )
        except PlatformError as exc:
            stored = Outbox(
                id=new_id("evt"),
                tenant_id="",
                topic=ANSWERS,
                key=body.core_dsr_id[:80],
                payload=json.dumps({"status": "completed", "summary": summary}).encode(),
                refused=None if core_says(exc) == "away" else "deletion",
            )
            async with system_session(request.app.state.sessionmaker) as own:
                own.add(stored)
    return {"tasks": created}


@router.get("/tenants/{tenant_id}/careers-site")
async def tenant_careers_site(
    tenant_id: str, principal: Service, session: PublicSession
) -> dict[str, Any]:
    row = await session.scalar(select(CareersSite).where(CareersSite.tenant_id == tenant_id))
    if row is None:
        raise not_found("careers site")
    return {
        "slug": row.slug,
        "custom_domain": row.custom_domain if row.domain_status == "active" else None,
    }


@router.get("/tenants/{tenant_id}/pending-screening")
async def pending_screening(
    tenant_id: str, principal: Service, session: PublicSession, status: str = "pending_quota"
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(Application.id)
            .where(
                Application.tenant_id == tenant_id,
                Application.screening_status == status,
                Application.status == "active",
            )
            .order_by(Application.applied_at, Application.id)
            .limit(1000)
        )
    ).all()
    return {"items": list(rows), "status": status}


@router.get("/pending-screening")
async def pending_screening_all(
    principal: Service, session: PublicSession, status: str = "pending_ai", limit: int = 500
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Application.id, Application.tenant_id)
            .where(Application.screening_status == status, Application.status == "active")
            .order_by(Application.applied_at, Application.id)
            .limit(min(max(limit, 1), 1000))
        )
    ).all()
    return {
        "items": [{"application_id": app_id, "tenant_id": tenant} for app_id, tenant in rows],
        "status": status,
    }


@router.get("/publications")
async def list_publications(
    principal: Service,
    session: PublicSession,
    mode: str | None = None,
    status: str | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    stmt = select(JobPosting).order_by(JobPosting.updated_at).limit(min(max(limit, 1), 500))
    if mode:
        stmt = stmt.where(JobPosting.mode.in_(mode.split(",")))
    if status:
        stmt = stmt.where(JobPosting.status.in_(status.split(",")))
    rows = (await session.scalars(stmt)).all()
    return {
        "items": [
            {
                "id": p.id,
                "job_id": p.job_id,
                "tenant_id": p.tenant_id,
                "channel": p.channel,
                "mode": p.mode,
                "status": p.status,
                "connection_id": p.connection_id,
                "external_ref": p.external_ref,
                "scheduled_at": p.scheduled_at,
                "created_at": p.created_at,
                "links": publishing.board_links(p),
                "synced_at": (p.manual_kit or {}).get("synced_at"),
            }
            for p in rows
        ]
    }


@router.get("/jobs/{job_id}")
async def job_summary(job_id: str, principal: Service, session: PublicSession) -> dict[str, Any]:
    job = await session.get(Job, job_id)
    if job is None:
        raise not_found("job")
    return {
        "id": job.id,
        "tenant_id": job.tenant_id,
        "status": job.status,
        "headcount": job.headcount,
        "hired_count": job.hired_count,
        "title": job.title,
        "resana_job_id": job.resana_job_id,
    }
