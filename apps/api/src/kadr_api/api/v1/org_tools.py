import csv
import io
from collections import Counter
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import Select, func, select
from sqlalchemy.orm import defer

from kadr_api.api.common import (
    DateFrom,
    DateTo,
    IfMatch,
    Limit,
    etag,
    offset_page,
    parse_offset,
    total_of,
)
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, forbidden, not_found
from kadr_api.models import Application, Candidate, DsrTask, ImportBatch, Job, Referral
from kadr_api.security import (
    Authed,
    CandidatesRead,
    CandidatesWrite,
    JobsRead,
    PrivacyWrite,
    ReportsRead,
    SettingsWrite,
)
from kadr_api.services import authz, careers, privacy, reports
from kadr_api.services.allowance import checked_plan
from kadr_api.services.applications import (
    create_application,
    display_name,
    is_anonymous,
    stages_of,
)
from kadr_api.services.candidates import upsert_candidate
from kadr_api.services.org import job_title_matches, members_by_id
from kadr_common.ids import new_id, short_code
from kadr_common.import_issues import MAX_ARCHIVE_BYTES, public_issue
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1")


async def reports_ctx(principal: ReportsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def member(principal: Authed, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def admin(principal: SettingsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    return ctx


async def privacy_ctx(principal: PrivacyWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    authz.ensure_org_action(ctx, Action.PRIVACY_MANAGE)
    return ctx


async def jobs_ctx(principal: JobsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


def _require_identity(values: dict[str, str]) -> None:
    if not values.get("name") or not (values.get("phone") or values.get("email")):
        raise ProblemError(422, "validation-error", "name and a phone or email are required")


@router.get("/reports/funnel", tags=["reports"])
async def funnel(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.funnel(ctx, job_id, start, end)


@router.get("/reports/time-to-hire", tags=["reports"])
async def time_to_hire(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.time_to_hire(ctx, job_id, start, end)


@router.get("/reports/sources", tags=["reports"])
async def sources(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.sources(ctx, job_id, start, end)


@router.get("/reports/fairness", tags=["reports"])
async def fairness(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.fairness(ctx, job_id, start, end)


@router.get("/reports/stage-durations", tags=["reports"])
async def stage_durations(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    data = await reports.time_to_hire(ctx, job_id, start, end)
    return {"median_days_in_stage": data["median_days_in_stage"], "data_as_of": data["data_as_of"]}


@router.get("/reports/team-activity", tags=["reports"])
async def team_activity(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.team_activity(ctx, job_id, start, end)


@router.get("/reports/jobs", tags=["reports"])
async def jobs_report(
    ctx: Annotated[Ctx, Depends(reports_ctx)], start: DateFrom = None, end: DateTo = None
) -> dict[str, Any]:
    return await reports.jobs_report(ctx, start, end)


@router.get("/reports/offers", tags=["reports"])
async def offers(
    ctx: Annotated[Ctx, Depends(reports_ctx)],
    job_id: str | None = None,
    start: DateFrom = None,
    end: DateTo = None,
) -> dict[str, Any]:
    return await reports.offers_report(ctx, job_id, start, end)


class ExportIn(BaseModel):
    kind: str = Field(default="applications_csv", pattern="^(applications_csv)$")
    filters: dict[str, Any] = Field(default_factory=dict)


@router.post("/exports", status_code=201, tags=["exports"])
async def create_export(body: ExportIn, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    export = await privacy.export_applications_csv(ctx, body.filters)
    return {
        "id": export.id,
        "status": export.status,
        "row_count": export.row_count,
        "expires_at": export.expires_at,
        "download_url": f"/v1/exports/{export.id}/download",
    }


@router.get("/exports/{export_id}", tags=["exports"])
async def get_export(export_id: str, ctx: Annotated[Ctx, Depends(member)]) -> dict[str, Any]:
    export = await privacy.get_export(ctx, export_id)
    return {
        "id": export.id,
        "kind": export.kind,
        "status": export.status,
        "row_count": export.row_count,
        "expires_at": export.expires_at,
        "download_url": f"/v1/exports/{export.id}/download",
    }


@router.get("/exports/{export_id}/download", tags=["exports"])
async def download_export(export_id: str, ctx: Annotated[Ctx, Depends(member)]) -> Response:
    export = await privacy.get_export(ctx, export_id)
    ctx.audit("export.downloaded", export.id, {"rows": export.row_count})
    media = "text/csv; charset=utf-8" if export.kind.endswith("csv") else "application/json"
    name = f"kadr-{export.kind}-{export.id}.{'csv' if export.kind.endswith('csv') else 'json'}"
    return Response(
        export.content or b"",
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "private, no-store",
        },
    )


class LocalizedText(BaseModel):
    fa: str = Field(default="", max_length=2000)
    en: str = Field(default="", max_length=2000)


Localized = LocalizedText | Annotated[str, Field(max_length=2000)]


class ThemeIn(BaseModel):
    accent: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    logo_url: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    font: Literal["vazirmatn", "sora"] | None = None
    mode: Literal["light", "dark"] | None = None


class TeamMemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    role: Localized | None = None
    photo_url: str | None = Field(default=None, max_length=500, pattern=r"^https://")


class FaqIn(BaseModel):
    q: Localized
    a: Localized


class CareersDraftIn(BaseModel):
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9-]{3,60}$")
    theme: ThemeIn | None = None
    headline: Localized | None = None
    intro: Localized | None = None
    benefits: list[Localized] | None = Field(default=None, max_length=20)
    team: list[TeamMemberIn] | None = Field(default=None, max_length=24)
    faq: list[FaqIn] | None = Field(default=None, max_length=20)
    sections: list[Literal["intro", "benefits", "team", "jobs", "faq"]] | None = None


def site_view(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "slug": row.slug,
        "draft": row.draft,
        "published": row.published,
        "published_version": row.published_version,
        "custom_domain": row.custom_domain,
        "domain": careers.domain_instructions(row),
        "versions": [{k: v for k, v in x.items() if k != "snapshot"} for x in row.versions],
        "version": row.version,
        "suspended": row.suspended,
    }


@router.get("/careers-site", tags=["careers"])
async def get_site(response: Response, ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    row = await careers.site(ctx)
    etag(response, row.version)
    return site_view(row)


@router.put("/careers-site", tags=["careers"])
async def put_site(
    body: CareersDraftIn,
    response: Response,
    ctx: Annotated[Ctx, Depends(jobs_ctx)],
    if_match: IfMatch = None,
) -> dict[str, Any]:
    row = await careers.update_draft(ctx, body.model_dump(exclude_none=True), if_match)
    etag(response, row.version)
    return site_view(row)


@router.post("/careers-site/preview", tags=["careers"])
async def preview_site(ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    return await careers.preview_link(ctx)


class DomainIn(BaseModel):
    domain: str


@router.post("/careers-site/domains", tags=["careers"])
async def add_domain(body: DomainIn, ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    row = await careers.add_domain(ctx, body.domain)
    return careers.domain_instructions(row)


@router.get("/careers-site/domains/{domain}", tags=["careers"])
async def domain_status(domain: str, ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    row = await careers.site(ctx)
    if row.custom_domain != domain:
        raise not_found("domain")
    return careers.domain_instructions(row)


@router.delete("/careers-site/domains/{domain}", status_code=204, tags=["careers"])
async def delete_domain(domain: str, ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> Response:
    authz.ensure_org_action(ctx, Action.CAREERS_PUBLISH)
    row = await careers.site(ctx)
    if row.custom_domain == domain:
        row.custom_domain = None
        row.domain_status = "none"
    return Response(status_code=204)


@router.post("/careers-site/publish", tags=["careers"])
async def publish_site(ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    return site_view(await careers.publish(ctx))


@router.get("/careers-site/versions", tags=["careers"])
async def site_versions(ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    row = await careers.site(ctx)
    return {"items": [{k: v for k, v in x.items() if k != "snapshot"} for x in row.versions]}


@router.post("/careers-site/versions/{version}/rollback", tags=["careers"])
async def rollback_site(version: int, ctx: Annotated[Ctx, Depends(jobs_ctx)]) -> dict[str, Any]:
    return site_view(await careers.rollback(ctx, version))


class RetentionIn(BaseModel):
    rejected_months: int = 12
    pool_months: int = 24
    hired_export_days: int = 90


@router.get("/privacy/retention-policy", tags=["privacy"])
async def get_retention(ctx: Annotated[Ctx, Depends(privacy_ctx)]) -> dict[str, Any]:
    return await privacy.retention_policy(ctx)


@router.put("/privacy/retention-policy", tags=["privacy"])
async def put_retention(
    body: RetentionIn, ctx: Annotated[Ctx, Depends(privacy_ctx)]
) -> dict[str, Any]:
    return await privacy.set_retention_policy(ctx, body.model_dump())


@router.get("/privacy/dsr", tags=["privacy"])
async def dsr_list(ctx: Annotated[Ctx, Depends(privacy_ctx)]) -> dict[str, Any]:
    rows = (await ctx.session.scalars(select(DsrTask).order_by(DsrTask.created_at.desc()))).all()
    return {
        "items": [
            {
                "id": t.id,
                "kind": t.kind,
                "status": t.status,
                "due_at": t.due_at,
                "source": t.source,
                "result": t.result,
                "candidates": len(t.matched_candidate_ids),
                "created_at": t.created_at,
            }
            for t in rows
        ]
    }


@router.post("/privacy/org-export", tags=["privacy"])
async def org_export(ctx: Annotated[Ctx, Depends(privacy_ctx)]) -> dict[str, Any]:
    if authz.role(ctx) != Role.OWNER:
        raise forbidden("only the owner exports the whole organisation")
    export = await privacy.export_org_archive(ctx)
    ctx.audit("privacy.org_export", ctx.tenant)
    return {
        "id": export.id,
        "row_count": export.row_count,
        "download_url": f"/v1/exports/{export.id}/download",
    }


class WebhookIn(BaseModel):
    url: str = Field(pattern=r"^https?://")
    events: list[str] = Field(min_length=1)


@router.get("/webhooks", tags=["webhooks"])
async def webhooks(ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    try:
        return {"items": await ctx.platform.webhook_subscriptions(ctx.tenant)}
    except PlatformError as exc:
        raise ProblemError(503, "platform-unavailable") from exc


@router.post("/webhooks", status_code=201, tags=["webhooks"])
async def create_webhook(body: WebhookIn, ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    allowed = {
        "kadr.job.published",
        "kadr.job.closed",
        "kadr.application.received",
        "kadr.application.stage_changed",
        "kadr.candidate.hired",
        "kadr.offer.sent",
        "kadr.offer.answered",
        "kadr.offer.expiring",
        "kadr.offer.withdrawn",
        "kadr.offer.approval_requested",
        "kadr.job.approval_requested",
        "kadr.application.silent",
        "kadr.interview.scheduled",
        "kadr.candidate.merged",
        "kadr.candidate.deleted",
    }
    if not set(body.events) <= allowed:
        raise ProblemError(422, "validation-error", "unknown event type", allowed=sorted(allowed))
    available = (await checked_plan(ctx, "webhooks")).limits["webhooks"]
    if available is not None and available < 1:
        raise ProblemError(
            402,
            "plan-limit-reached",
            "webhooks start from the Growth plan",
            resource="webhooks",
        )
    sub = await ctx.platform.create_webhook_subscription(
        ctx.tenant, url=body.url, events=body.events
    )
    ctx.audit("webhook.created", str(sub.get("id")))
    return sub


@router.delete("/webhooks/{sub_id}", status_code=204, tags=["webhooks"])
async def delete_webhook(sub_id: str, ctx: Annotated[Ctx, Depends(admin)]) -> Response:
    await ctx.platform.delete_webhook_subscription(ctx.tenant, sub_id)
    return Response(status_code=204)


@router.post("/webhooks/{sub_id}/test", tags=["webhooks"])
async def test_webhook(sub_id: str, ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    return await ctx.platform.test_webhook_subscription(ctx.tenant, sub_id)


@router.get("/webhooks/{sub_id}/deliveries", tags=["webhooks"])
async def webhook_deliveries(sub_id: str, ctx: Annotated[Ctx, Depends(admin)]) -> dict[str, Any]:
    return {"items": await ctx.platform.webhook_deliveries(ctx.tenant, sub_id)}


class ReferralLinkIn(BaseModel):
    referrer_user_id: str


@router.post("/jobs/{job_id}/referral-links", status_code=201, tags=["referrals"])
async def referral_link(
    job_id: str, body: ReferralLinkIn, ctx: Annotated[Ctx, Depends(jobs_ctx)]
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, job_id, Action.JOB_MANAGE)
    code = short_code(8)
    row = Referral(
        id=new_id("ref"),
        tenant_id=ctx.tenant,
        job_id=job.id,
        referrer_user_id=body.referrer_user_id,
        link_code=code,
        status="link",
        source="kadr_link",
    )
    ctx.session.add(row)
    site = await careers.site(ctx)
    return {
        "id": row.id,
        "link_code": code,
        "url": f"{ctx.settings.careers_base_url}/c/{site.slug}/jobs/{job.slug}?ref={code}",
    }


class ReferralIn(BaseModel):
    job_id: str
    referrer_user_id: str
    name: str
    email: str | None = None
    phone: str | None = None
    relationship: str | None = None
    external_ref: str | None = None


@router.post("/referrals", status_code=201, tags=["referrals"])
async def create_referral(
    body: ReferralIn, ctx: Annotated[Ctx, Depends(jobs_ctx)]
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, body.job_id, Action.JOB_MANAGE)
    candidate, _ = await upsert_candidate(
        ctx,
        name=body.name,
        emails=[body.email] if body.email else [],
        phones=[body.phone] if body.phone else [],
        source="referral",
    )
    app, created = await create_application(
        ctx,
        candidate=candidate,
        job=job,
        source_type="referral",
        source_channel="referral",
        referrer_user_id=body.referrer_user_id,
        intake_status="complete",
    )
    row = Referral(
        id=new_id("ref"),
        tenant_id=ctx.tenant,
        job_id=job.id,
        referrer_user_id=body.referrer_user_id,
        candidate_id=candidate.id,
        application_id=app.id,
        relationship_=body.relationship,
        status="applied",
        source="moaref" if body.external_ref else "kadr_link",
        external_ref=body.external_ref,
    )
    ctx.session.add(row)
    if created:
        await careers.mark_received(ctx, app)
    return {
        "id": row.id,
        "application_id": app.id,
        "candidate_id": candidate.id,
        "duplicate": not created,
    }


@router.get("/referrals", tags=["referrals"])
async def referrals(
    ctx: Annotated[Ctx, Depends(jobs_ctx)], job_id: str | None = None
) -> dict[str, Any]:
    stmt = select(Referral).order_by(Referral.created_at.desc())
    if job_id:
        stmt = stmt.where(Referral.job_id == job_id)
    rows = (await ctx.session.scalars(stmt)).all()
    visible = await authz.visible_job_ids(ctx)
    rows = [r for r in rows if visible is None or r.job_id in visible]
    members = await members_by_id(ctx)
    site = await careers.site(ctx) if any(r.link_code for r in rows) else None
    jobs_by_id = {
        j.id: j
        for j in (
            await ctx.session.scalars(select(Job).where(Job.id.in_({r.job_id for r in rows})))
        ).all()
    }
    applied = Counter(
        (r.job_id, r.referrer_user_id) for r in rows if r.application_id and r.source == "kadr_link"
    )
    out = []
    for r in rows:
        app = await ctx.session.get(Application, r.application_id) if r.application_id else None
        job = jobs_by_id.get(r.job_id)
        name = None
        if app is not None:
            anon = await is_anonymous(ctx, app)
            cand = None if anon else await ctx.session.get(Candidate, app.candidate_id)
            name = display_name(app, cand, anon, ctx.locale)
        out.append(
            {
                "id": r.id,
                "job_id": r.job_id,
                "job_title": job.title if job else None,
                "referrer_user_id": r.referrer_user_id,
                "referrer_name": members[r.referrer_user_id].name
                if r.referrer_user_id in members
                else None,
                "application_id": r.application_id,
                "candidate_name": name,
                "relationship": r.relationship_,
                "status": app.status if app else r.status,
                "stage_id": app.stage_id if app else None,
                "source": r.source,
                "link_code": r.link_code,
                "url": f"{ctx.settings.careers_base_url}/c/{site.slug}/jobs/{job.slug}?ref={r.link_code}"
                if r.link_code and site and job
                else None,
                "applies": applied[(r.job_id, r.referrer_user_id)] if r.link_code else None,
                "created_at": r.created_at,
            }
        )
    return {"items": out}


class ImportIn(BaseModel):
    job_id: str
    kind: str = Field(pattern="^(csv|zip)$")
    csv_text: str | None = None
    file_id: str | None = None
    column_map: dict[str, str] = Field(default_factory=dict)
    preview: bool = False


class StaffUploadIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_type: str
    size: int = Field(gt=0, le=200 * 1024 * 1024)
    purpose: str = Field(default="import", pattern="^(import|resume|attachment)$")


@router.post("/uploads", status_code=201, tags=["imports"])
async def staff_upload(
    body: StaffUploadIn, ctx: Annotated[Ctx, Depends(jobs_ctx)]
) -> dict[str, Any]:
    if body.purpose == "import":
        authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
        if "kadr.candidates:write" not in ctx.principal.scopes:
            raise ProblemError(403, "insufficient-scope", required_scope="kadr.candidates:write")
        if body.size > MAX_ARCHIVE_BYTES:
            raise ProblemError(413, "unsupported-file", "ZIP archives must be 15 MiB or smaller.")
    elif body.size > 10 * 1024 * 1024:
        raise ProblemError(415, "unsupported-file", "files up to 10 MB are accepted")
    ticket = await ctx.platform.create_upload(
        ctx.tenant, name=body.name, content_type=body.content_type, size=body.size
    )
    return {
        "upload_id": ticket.file_id,
        "upload_url": ticket.upload_url,
        "expires_at": ticket.expires_at,
        "part_size": ticket.part_size,
    }


@router.post("/imports", status_code=201, tags=["imports"])
async def create_import(
    body: ImportIn, principal: CandidatesWrite, ctx: Annotated[Ctx, Depends(jobs_ctx)]
) -> dict[str, Any]:
    job, _ = await authz.load_job(ctx, body.job_id, Action.JOB_MANAGE)
    authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
    if body.kind == "zip":
        if not body.file_id:
            raise ProblemError(422, "validation-error", "file_id of the uploaded zip is required")
        limit = (await checked_plan(ctx, "zip_files")).limits["zip_files"]
        if limit is not None and limit < 1:
            raise ProblemError(
                402,
                "plan-limit-reached",
                "ZIP imports are unavailable on this plan.",
                resource="zip_files",
            )
        batch = ImportBatch(
            id=new_id("imp"),
            tenant_id=ctx.tenant,
            kind="zip",
            job_id=job.id,
            file_id=body.file_id,
            requested_by=ctx.principal.sub,
        )
        ctx.session.add(batch)
        ctx.command(
            "intake_items",
            job.id,
            {
                "command": "import_zip",
                "plan_limit": limit,
                "intake_limit": ctx.settings.intake_max_zip_files,
                "batch_id": batch.id,
                "job_id": job.id,
                "core_file_id": body.file_id,
            },
        )
        await ctx.session.flush()
        return import_view(batch)
    reader = csv.DictReader(io.StringIO((body.csv_text or "").lstrip("﻿")), strict=True)
    try:
        columns = list(reader.fieldnames or [])
        rows = list(reader)
    except csv.Error as exc:
        raise ProblemError(422, "validation-error", "check CSV quoting and field size") from exc
    normalized = {column.strip() for column in columns}
    if "" in normalized or len(normalized) != len(columns) or any(None in row for row in rows):
        raise ProblemError(422, "validation-error", "check CSV headings and field counts")
    mapping = body.column_map or {k: k for k in columns}
    if len(set(mapping.values())) != len(mapping) or any(k not in columns for k in mapping):
        raise ProblemError(422, "validation-error", "map each field to a distinct source column")
    if body.preview:
        return {
            "columns": columns,
            "rows": rows[:20],
            "total": len(rows),
        }
    batch = ImportBatch(
        id=new_id("imp"),
        tenant_id=ctx.tenant,
        kind="csv",
        job_id=job.id,
        column_map=mapping,
        rows=[],
        status="running",
        total=len(rows),
        requested_by=ctx.principal.sub,
    )
    ctx.session.add(batch)
    await ctx.session.flush()

    stage_map = {
        s.name: s.id for s in await stages_of(ctx, job) if s.category not in ("hired", "rejected")
    }
    errors = []
    for index, row in enumerate(rows, start=2):
        values = {target: (row.get(source) or "").strip() for source, target in mapping.items()}
        code = "missing_identity"
        try:
            _require_identity(values)
            code = "invalid_date"
            applied_at = (
                datetime.fromisoformat(values["applied_at"]) if values.get("applied_at") else None
            )
            code = "invalid_record"
            async with ctx.session.begin_nested():
                candidate, _ = await upsert_candidate(
                    ctx,
                    name=values["name"],
                    emails=[values["email"]] if values.get("email") else [],
                    phones=[values["phone"]] if values.get("phone") else [],
                    city=values.get("city") or None,
                    source="import",
                )
                stage_id = stage_map.get(values.get("stage", ""))
                app, _ = await create_application(
                    ctx,
                    candidate=candidate,
                    job=job,
                    source_type="import",
                    source_channel="csv",
                    stage_id=stage_id,
                    applied_at=applied_at,
                    intake_status="complete",
                )
                app.screening_status = "skipped"
            batch.succeeded += 1
        except ProblemError, ValueError:
            batch.failed += 1
            errors.append(public_issue({"row": index, "code": code}))
    batch.errors = errors
    batch.status = "completed"
    ctx.activity(
        "job.imported", job_id=job.id, meta={"succeeded": batch.succeeded, "failed": batch.failed}
    )
    return import_view(batch)


def import_view(
    b: ImportBatch,
    title: str | None = None,
    *,
    title_en: str | None = None,
    summary: bool = False,
    details: bool = True,
) -> dict[str, Any]:
    errors = b.errors or []
    visible = errors[:200] if summary and b.kind == "zip" else errors
    if not details:
        visible = []
    return {
        "id": b.id,
        "kind": b.kind,
        "job_id": b.job_id,
        "job_title": title,
        "job_title_en": title_en,
        "status": b.status,
        "total": b.total,
        "succeeded": b.succeeded,
        "failed": b.failed,
        "errors": [public_issue(error) for error in visible],
        "issue_count": len(errors),
        "created_at": b.created_at,
    }


def _readable_imports(ctx: Ctx) -> Select[ImportBatch, str, str | None]:
    authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
    return (
        select(ImportBatch, Job.title, Job.title_en)
        .join(Job, Job.id == ImportBatch.job_id)
        .where(
            ImportBatch.tenant_id == ctx.tenant,
            Job.tenant_id == ctx.tenant,
            authz.manageable_job_scope(ctx),
        )
    )


@router.get("/imports", tags=["imports"])
async def imports(
    principal: CandidatesRead,
    ctx: Annotated[Ctx, Depends(jobs_ctx)],
    q: Annotated[
        str | None, Query(max_length=120, description="Job title in either language")
    ] = None,
    file_type: Literal["csv", "zip"] | None = None,
    status: Literal["active", "complete", "attention"] | None = None,
    limit: Limit = 100,
    cursor: Annotated[str | None, Query(pattern=r"^[0-9]{1,9}$")] = None,
    through: Annotated[
        AwareDatetime | None,
        Query(
            description="Include entries created on or before this instant. Pass the first row's created_at while paging to exclude new arrivals."
        ),
    ] = None,
) -> dict[str, Any]:
    stmt = _readable_imports(ctx)
    if q and q.strip():
        stmt = stmt.where(job_title_matches(q))
    if file_type:
        stmt = stmt.where(ImportBatch.kind == file_type)
    if status:
        active = ImportBatch.status.in_(("queued", "pending", "running"))
        issues = (
            (ImportBatch.status == "failed")
            | (ImportBatch.failed > 0)
            | (func.jsonb_array_length(ImportBatch.errors) > 0)
        )
        if status == "active":
            stmt = stmt.where(active)
        elif status == "attention":
            stmt = stmt.where(~active, issues)
        else:
            stmt = stmt.where(~active, ~issues)
    if through is not None:
        stmt = stmt.where(ImportBatch.created_at <= through)
    offset = parse_offset(cursor)
    total = await total_of(ctx.session, stmt.with_only_columns(ImportBatch.id))
    rows = await ctx.session.execute(
        stmt.options(defer(ImportBatch.rows), defer(ImportBatch.column_map))
        .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
        .offset(offset)
        .limit(limit + 1)
    )
    items = [
        import_view(
            batch,
            title,
            title_en=title_en,
            summary=True,
            details=principal.actor_type == "user",
        )
        for batch, title, title_en in rows
    ]
    return offset_page(items, offset, limit, total)


@router.get("/imports/{batch_id}", tags=["imports"])
async def get_import(
    batch_id: str, principal: CandidatesRead, ctx: Annotated[Ctx, Depends(jobs_ctx)]
) -> dict[str, Any]:
    row = (
        await ctx.session.execute(
            _readable_imports(ctx)
            .options(defer(ImportBatch.rows), defer(ImportBatch.column_map))
            .where(ImportBatch.id == batch_id)
        )
    ).one_or_none()
    if row is None:
        raise not_found("import")
    return import_view(row[0], row[1], title_en=row[2], details=principal.actor_type == "user")
