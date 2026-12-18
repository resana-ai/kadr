import csv
import hashlib
import io
import json
from datetime import datetime, timedelta
from typing import Any, TypeGuard

import structlog
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import Ctx
from kadr_api.db import system_session
from kadr_api.domain.notifications import notice
from kadr_api.domain.permissions import Action, Role, Scope, scope_of
from kadr_api.domain.review import anonymous_label
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateContact,
    DsrTask,
    ExportJob,
    Job,
    Org,
    Stage,
)
from kadr_api.services import authz
from kadr_api.services.candidates import delete_candidate, export_candidate
from kadr_api.services.org import approvers, org_settings, settings_dict
from kadr_common.ids import new_id
from kadr_common.platform import PlatformClient, PlatformError
from kadr_common.text import normalize_email, normalize_phone

log = structlog.get_logger(__name__)


async def retention_policy(ctx: Ctx) -> dict[str, Any]:
    data = await settings_dict(ctx)
    value: dict[str, Any] = data.get("retention", {})
    return value


async def set_retention_policy(ctx: Ctx, policy: dict[str, int]) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.PRIVACY_MANAGE)
    months = int(policy.get("rejected_months", 12))
    pool = int(policy.get("pool_months", 24))
    hired = int(policy.get("hired_export_days", 90))
    if not 6 <= months <= 24 or not 1 <= pool <= 24 or not 30 <= hired <= 365:
        raise ProblemError(
            422, "validation-error", "retention must be 6–24 months; talent pool at most 24 months"
        )
    row = await org_settings(ctx)
    row.data = {
        **row.data,
        "retention": {"rejected_months": months, "pool_months": pool, "hired_export_days": hired},
    }
    row.bump()
    ctx.cache.pop("org_settings", None)
    ctx.audit(
        "privacy.retention_changed", ctx.tenant, {"rejected_months": months, "pool_months": pool}
    )
    return await retention_policy(ctx)


async def match_subject(ctx: Ctx, subject: dict[str, Any]) -> list[str]:
    ids: set[str] = set()
    emails = [*subject.get("emails", []), *([subject["email"]] if subject.get("email") else [])]
    phones = [*subject.get("phones", []), *([subject["phone"]] if subject.get("phone") else [])]
    for email in emails:
        value = normalize_email(email)
        if value:
            ids |= set(
                (
                    await ctx.session.scalars(
                        select(CandidateContact.candidate_id).where(
                            CandidateContact.kind == "email",
                            CandidateContact.value_normalized == value,
                            CandidateContact.claimed.is_(False),
                        )
                    )
                ).all()
            )
    for phone in phones:
        value = normalize_phone(phone)
        if value:
            ids |= set(
                (
                    await ctx.session.scalars(
                        select(CandidateContact.candidate_id).where(
                            CandidateContact.kind == "phone",
                            CandidateContact.value_normalized == value,
                            CandidateContact.claimed.is_(False),
                        )
                    )
                ).all()
            )
    account = subject.get("user_id") or subject.get("resana_user_id")
    if account:
        ids |= set(
            (
                await ctx.session.scalars(
                    select(Candidate.id).where(Candidate.resana_user_id == account)
                )
            ).all()
        )
    if subject.get("candidate_id"):
        ids.add(str(subject["candidate_id"]))
    return sorted(ids)


async def forget_claims(ctx: Ctx, subject: dict[str, Any]) -> int:
    emails = [*subject.get("emails", []), subject.get("email")]
    phones = [*subject.get("phones", []), subject.get("phone")]
    values = [normalize_email(str(e)) for e in emails if e]
    values += [normalize_phone(str(p)) for p in phones if p]
    rows = (
        await ctx.session.scalars(
            select(CandidateContact).where(
                CandidateContact.claimed.is_(True),
                CandidateContact.value_normalized.in_([v for v in values if v]),
            )
        )
    ).all()
    for row in rows:
        await ctx.session.delete(row)
    return len({row.candidate_id for row in rows})


async def run_dsr(ctx: Ctx, task: DsrTask) -> DsrTask:
    if not task.matched_candidate_ids:
        task.matched_candidate_ids = await match_subject(ctx, task.subject)
    summary: dict[str, Any] = {"candidates": len(task.matched_candidate_ids)}
    if task.kind == "export":
        bundles: list[dict[str, Any]] = []
        for cid in task.matched_candidate_ids:
            cand = await ctx.session.get(Candidate, cid)
            if cand is not None:
                bundles.append(await export_candidate(ctx, cand))
        export = ExportJob(
            id=new_id("exp"),
            tenant_id=ctx.tenant,
            kind="candidate_data",
            filters={"dsr": task.id},
            requested_by="dsr",
            status="completed",
            row_count=len(bundles),
            content=json.dumps(bundles, ensure_ascii=False, default=str).encode(),
            expires_at=ctx.now + timedelta(days=7),
        )
        ctx.session.add(export)
        summary["export_id"] = export.id
        if task.core_dsr_id:
            summary["data"] = json.loads(json.dumps(bundles, ensure_ascii=False, default=str))
    else:
        deleted = 0
        for cid in task.matched_candidate_ids:
            cand = await ctx.session.get(Candidate, cid)
            if cand is not None:
                await delete_candidate(ctx, cand, "dsr")
                deleted += 1
        summary["deleted"] = deleted
        summary["unproven_records"] = await forget_claims(ctx, task.subject)
    task.status = "completed"
    task.result = summary
    ctx.audit(
        f"dsr.{task.kind}_completed", task.id, {k: v for k, v in summary.items() if k != "data"}
    )
    return task


def core_summary(kind: str, tasks: list[DsrTask]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "kind": kind,
        "orgs": len(tasks),
        "candidates": sum(int(t.result.get("candidates", 0)) for t in tasks),
    }
    if kind == "export":
        summary["records"] = [
            {"org_id": t.tenant_id, "candidates": t.result.get("data", [])} for t in tasks
        ]
    else:
        summary["deleted"] = sum(int(t.result.get("deleted", 0)) for t in tasks)
    return summary


async def report_core_dsr(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, now: datetime
) -> int:
    async with system_session(sessionmaker) as session:
        pending = (
            await session.scalars(
                select(DsrTask).where(
                    DsrTask.core_dsr_id.is_not(None), DsrTask.reported_at.is_(None)
                )
            )
        ).all()
        groups: dict[str, list[DsrTask]] = {}
        for task in pending:
            groups.setdefault(str(task.core_dsr_id).split(":", 1)[0], []).append(task)
        reported = 0
        for core_id, tasks in groups.items():
            if any(t.status != "completed" for t in tasks):
                continue
            try:
                await platform.dsr_result(
                    core_id, status="completed", summary=core_summary(tasks[0].kind, tasks)
                )
            except PlatformError:
                log.warning("dsr.report_failed", dsr_id=core_id)
                continue
            for task in tasks:
                task.reported_at = now
                task.result = {k: v for k, v in task.result.items() if k != "data"}
            reported += 1
        return reported


async def apply_retention(ctx: Ctx) -> dict[str, int]:
    policy = await retention_policy(ctx)
    rejected_cut = ctx.now - timedelta(days=30 * int(policy.get("rejected_months", 12)))
    hired_cut = ctx.now - timedelta(days=int(policy.get("hired_export_days", 90)))
    stats = {"deleted": 0, "pool_expired": 0}
    candidates = (
        await ctx.session.scalars(select(Candidate).where(Candidate.merged_into.is_(None)))
    ).all()
    for cand in candidates:
        if cand.talent_pool_opt_in and cand.talent_pool_until and cand.talent_pool_until < ctx.now:
            cand.talent_pool_opt_in = False
            stats["pool_expired"] += 1
        apps = (
            await ctx.session.scalars(
                select(Application).where(Application.candidate_id == cand.id)
            )
        ).all()
        if not apps or any(a.status in ("active", "rejection_scheduled") for a in apps):
            continue
        jobs = [await ctx.session.get(Job, a.job_id) for a in apps]
        if any(
            j is None or j.status in ("open", "paused", "draft", "pending_approval") for j in jobs
        ):
            continue
        last_closed = max((j.closed_at for j in jobs if j and j.closed_at), default=None)
        hired = any(a.status == "hired" for a in apps)
        if cand.talent_pool_opt_in:
            continue
        expired = (hired and any(a.hired_at and a.hired_at < hired_cut for a in apps)) or (
            not hired and last_closed is not None and last_closed < rejected_cut
        )
        if expired:
            await delete_candidate(ctx, cand, "retention")
            stats["deleted"] += 1
    return stats


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


CSV_LIMIT = 10_000


def _can_export_csv(ctx: Ctx) -> bool:
    return (
        ctx.principal.is_human
        and {"kadr.applications:read", "kadr.candidates:read"} <= ctx.principal.scopes
        and scope_of(authz.role(ctx), Action.EXPORT_CANDIDATES) in (Scope.TEAM, Scope.ALL)
    )


def _ids(values: object) -> TypeGuard[list[str]]:
    return (
        isinstance(values, list)
        and len(values) <= CSV_LIMIT
        and all(isinstance(v, str) and v.strip() and len(v) <= 40 for v in values)
    )


async def _csv_rows(ctx: Ctx, job_id: str | None, ids: list[str] | None) -> list[dict[str, Any]]:
    visible = await authz.searchable_identity(ctx)
    query = (
        select(
            Application.id.label("application_id"),
            Application.job_id,
            Application.candidate_id,
            Application.anon_number,
            Application.status,
            Application.band,
            Application.source_type,
            Application.source_channel,
            Application.applied_at,
            Stage.name.label("stage"),
            Job.title.label("job"),
            visible.label("identified"),
        )
        .join_from(Application, Job, Job.id == Application.job_id)
        .join_from(Application, Stage, Stage.id == Application.stage_id)
        .where(
            Application.tenant_id == ctx.tenant,
            authz.application_scope(ctx),
        )
        .order_by(Application.applied_at, Application.id)
        .limit(CSV_LIMIT + 1)
    )
    if job_id is not None:
        query = query.where(Application.job_id == job_id)
    if ids is not None:
        query = query.where(Application.id.in_(ids))
    rows = [dict(row) for row in (await ctx.session.execute(query)).mappings()]
    if not rows or len(rows) > CSV_LIMIT:
        return rows
    identified = {row["candidate_id"] for row in rows if row["identified"]}
    candidates = await ctx.session.execute(
        select(
            Candidate.id,
            case((Candidate.id.in_(identified), Candidate.name), else_=None),
        ).where(
            Candidate.tenant_id == ctx.tenant,
            Candidate.id.in_({row["candidate_id"] for row in rows}),
            Candidate.deleted_at.is_(None),
            Candidate.merged_into.is_(None),
        )
    )
    names = {key: name for key, name in candidates}
    active = []
    for row in rows:
        cid = row["candidate_id"]
        if cid in names:
            row["candidate"] = names[cid] if row["identified"] else None
            active.append(row)
    return active


def _visibility_signature(rows: list[dict[str, Any]]) -> str:
    exposure = [
        (r["application_id"], r["job_id"], r["candidate_id"], bool(r["identified"])) for r in rows
    ]
    return hashlib.sha256(json.dumps(sorted(exposure)).encode()).hexdigest()


async def _primary_contacts(ctx: Ctx, rows: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    ids = {r["candidate_id"] for r in rows if r["identified"]}
    if not ids:
        return {}
    result = await ctx.session.execute(
        select(
            CandidateContact.candidate_id,
            CandidateContact.kind,
            CandidateContact.value_normalized,
        )
        .where(
            CandidateContact.tenant_id == ctx.tenant,
            CandidateContact.candidate_id.in_(ids),
            CandidateContact.claimed.is_(False),
            CandidateContact.kind.in_(("email", "phone")),
        )
        .order_by(CandidateContact.is_primary.desc(), CandidateContact.id)
    )
    contacts: dict[tuple[str, str], str] = {}
    for cid, kind, value in result:
        contacts.setdefault((cid, kind), value)
    return contacts


async def export_applications_csv(ctx: Ctx, filters: dict[str, Any]) -> ExportJob:
    if not _can_export_csv(ctx):
        raise ProblemError(403, "forbidden", "candidate export access required")
    job_id = filters.get("job_id")
    ids = filters.get("application_ids")
    if (
        filters.keys() - {"job_id", "application_ids"}
        or (
            "job_id" in filters
            and (not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 40)
        )
        or ("application_ids" in filters and (not ids or not _ids(ids)))
    ):
        raise ProblemError(422, "validation-error", "check the selected job and application IDs")
    if job_id is not None:
        await authz.load_job(ctx, job_id, Action.EXPORT_CANDIDATES)
    rows = await _csv_rows(ctx, job_id, ids)
    if len(rows) > CSV_LIMIT:
        raise ProblemError(422, "validation-error", "select at most 10,000 applications")
    contacts = await _primary_contacts(ctx, rows)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "application_id",
            "job",
            "candidate",
            "email",
            "phone",
            "stage",
            "status",
            "band",
            "source",
            "channel",
            "applied_at",
        ]
    )
    for row in rows:
        cid = row["candidate_id"]
        shown = row["identified"]
        writer.writerow(
            [
                csv_cell(v)
                for v in (
                    row["application_id"],
                    row["job"],
                    row["candidate"] if shown else anonymous_label(row["anon_number"], ctx.locale),
                    contacts.get((cid, "email"), "") if shown else "",
                    contacts.get((cid, "phone"), "") if shown else "",
                    row["stage"],
                    row["status"],
                    row["band"] or "",
                    row["source_type"],
                    row["source_channel"] or "",
                    row["applied_at"].isoformat(),
                )
            ]
        )
    content = ("\ufeff" + buf.getvalue()).encode()
    export = ExportJob(
        id=new_id("exp"),
        tenant_id=ctx.tenant,
        kind="applications_csv",
        filters={
            "job_id": job_id,
            "application_ids": [r["application_id"] for r in rows],
            "visibility": _visibility_signature(rows),
        },
        requested_by=ctx.principal.sub,
        status="completed",
        row_count=len(rows),
        content=content,
        expires_at=ctx.now + timedelta(hours=24),
    )
    ctx.session.add(export)
    ctx.audit("export.created", export.id, {"rows": len(rows), "kind": export.kind})
    if len(rows) > 1000:
        ctx.notify(
            await approvers(ctx, "job_approver_ids"),
            "large_export",
            notice("large_export", rows=len(rows)),
            link="/settings/privacy",
        )
    return export


async def export_org_archive(ctx: Ctx) -> ExportJob:
    org = await ctx.session.get(Org, ctx.tenant)
    jobs = (await ctx.session.scalars(select(Job).order_by(Job.created_at))).all()
    people = (
        await ctx.session.scalars(
            select(Candidate).where(Candidate.merged_into.is_(None)).order_by(Candidate.created_at)
        )
    ).all()
    archive = {
        "format": "kadr-org-archive/1",
        "exported_at": ctx.now.isoformat(),
        "org": {
            "id": ctx.tenant,
            "name": org.name if org else None,
            "slug": org.slug if org else None,
        },
        "settings": await settings_dict(ctx),
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "title_en": j.title_en,
                "status": j.status,
                "city": j.city,
                "headcount": j.headcount,
                "created_at": j.created_at.isoformat(),
                "closed_at": j.closed_at.isoformat() if j.closed_at else None,
            }
            for j in jobs
        ],
        "candidates": [await export_candidate(ctx, c) for c in people],
    }
    export = ExportJob(
        id=new_id("exp"),
        tenant_id=ctx.tenant,
        kind="org_archive",
        filters={"scope": "org"},
        requested_by=ctx.principal.sub,
        status="completed",
        row_count=len(people),
        content=json.dumps(archive, ensure_ascii=False, default=str).encode(),
        expires_at=ctx.now + timedelta(hours=24),
    )
    ctx.session.add(export)
    ctx.audit("export.created", export.id, {"rows": len(people), "kind": export.kind})
    return export


async def _can_download(ctx: Ctx, row: ExportJob) -> bool:
    if row.tenant_id != ctx.tenant or not ctx.principal.is_human:
        return False
    role = authz.role(ctx)
    if row.kind == "candidate_data":
        return (
            row.requested_by == "dsr"
            and "kadr.privacy:write" in ctx.principal.scopes
            and scope_of(role, Action.PRIVACY_MANAGE) == Scope.ALL
        )
    if row.requested_by != ctx.principal.sub:
        return False
    if row.kind == "org_archive":
        return role == Role.OWNER and "kadr.privacy:write" in ctx.principal.scopes
    if row.kind != "applications_csv" or not _can_export_csv(ctx):
        return False
    ids = row.filters.get("application_ids")
    if not _ids(ids) or len(ids) != row.row_count:
        return False
    current = await _csv_rows(ctx, row.filters.get("job_id"), ids)
    return len(current) == row.row_count and _visibility_signature(current) == row.filters.get(
        "visibility"
    )


async def get_export(ctx: Ctx, export_id: str) -> ExportJob:
    row = await ctx.session.get(ExportJob, export_id)
    if row is None or not await _can_download(ctx, row):
        raise not_found("export")
    if row.expires_at and ctx.now >= row.expires_at:
        raise ProblemError(410, "conflict", "this export has expired")
    return row
