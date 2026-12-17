from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.sql import ColumnElement

from kadr_api.api.common import Limit, offset_page, parse_offset
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateContact,
    CandidateFile,
    DuplicateSuggestion,
    Job,
    Stage,
)
from kadr_api.security import CandidatesRead, CandidatesWrite
from kadr_api.services import authz, candidates
from kadr_common.ids import new_id
from kadr_common.text import normalize_email, normalize_phone

router = APIRouter(prefix="/v1", tags=["candidates"])


async def reader(principal: CandidatesRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
    return ctx


async def writer(principal: CandidatesWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
    return ctx


async def scoped_candidate(
    ctx: Ctx, candidate_id: str, *, all_applications: bool = False
) -> Candidate:
    cand = await candidates.get_candidate(ctx, candidate_id)
    permitted = await ctx.session.scalar(
        select(Candidate.id).where(
            Candidate.id == cand.id,
            await authz.candidate_scope(ctx, all_applications=all_applications),
        )
    )
    if not permitted:
        raise ProblemError(403, "not-on-hiring-team")
    return cand


async def readable_files(ctx: Ctx, cand: Candidate) -> ColumnElement[bool]:
    allowed = (
        select(Application.id)
        .join(Stage, Stage.id == Application.stage_id)
        .where(Application.candidate_id == cand.id, await authz.visible_candidate_applications(ctx))
    )
    return (CandidateFile.candidate_id == cand.id) & (
        CandidateFile.application_id.is_(None) | CandidateFile.application_id.in_(allowed)
    )


async def candidate_view(ctx: Ctx, cand: Candidate) -> dict[str, Any]:
    emails, phones = await candidates.contacts_of(ctx, cand.id, profile=cand)
    profile, sources = await candidates.profile_for_view(ctx, cand)
    rows = (
        await ctx.session.execute(
            select(Application, Job, Stage)
            .join(Job, Job.id == Application.job_id)
            .join(Stage, Stage.id == Application.stage_id)
            .where(
                Application.candidate_id == cand.id, await authz.visible_candidate_applications(ctx)
            )
        )
    ).all()
    files = (
        await ctx.session.scalars(
            select(CandidateFile)
            .where(await readable_files(ctx, cand))
            .order_by(CandidateFile.created_at.desc())
        )
    ).all()
    return {
        "id": cand.id,
        "name": cand.name,
        "name_latin": cand.name_latin,
        "headline": cand.headline,
        "city": cand.city,
        "links": cand.links,
        "emails": emails,
        "phones": phones,
        "tags": cand.tags,
        "profile": profile,
        "field_sources": sources,
        "talent_pool_opt_in": cand.talent_pool_opt_in,
        "resana_user_id": cand.resana_user_id,
        "created_at": cand.created_at,
        "updated_at": cand.updated_at,
        "applications": [
            {
                "id": a.id,
                "job_id": j.id,
                "job_title": j.title,
                "job_title_en": j.title_en,
                "stage": s.name,
                "stage_en": s.name_en,
                "stage_category": s.category,
                "status": a.status,
                "band": a.band,
                "applied_at": a.applied_at,
            }
            for a, j, s in rows
        ],
        "files": [
            {"id": f.id, "name": f.name, "parse_status": f.parse_status, "created_at": f.created_at}
            for f in files
        ],
        "version": cand.version,
    }


@router.get("/candidates")
async def search(
    ctx: Annotated[Ctx, Depends(reader)],
    q: str | None = None,
    tag: str | None = None,
    city: str | None = None,
    limit: Limit = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    offset = parse_offset(cursor)
    rows, total = await candidates.search(
        ctx, q, limit=limit + 1, offset=offset, tag=tag, city=city
    )
    counts = (
        {
            cid: count
            for cid, count in await ctx.session.execute(
                select(Application.candidate_id, func.count(Application.id))
                .join(Stage, Stage.id == Application.stage_id)
                .where(
                    Application.candidate_id.in_([c.id for c in rows]),
                    await authz.visible_candidate_applications(ctx),
                )
                .group_by(Application.candidate_id)
            )
        }
        if rows
        else {}
    )
    items = [
        {
            "id": cand.id,
            "name": cand.name,
            "name_latin": cand.name_latin,
            "headline": cand.headline,
            "city": cand.city,
            "tags": cand.tags,
            "applications": counts.get(cand.id, 0),
            "updated_at": cand.updated_at,
        }
        for cand in rows
    ]
    return offset_page(items, offset, limit, total)


@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    cand = await scoped_candidate(ctx, candidate_id)
    ctx.audit("candidate.viewed", cand.id)
    return await candidate_view(ctx, cand)


class CandidatePatch(BaseModel):
    name: str | None = None
    name_latin: str | None = None
    headline: str | None = None
    city: str | None = None
    links: list[str] | None = None
    tags: list[str] | None = None
    add_email: str | None = None
    add_phone: str | None = None
    review_contact: Literal["email", "phone"] | None = None
    review_version: int | None = None
    profile: dict[str, Any] | None = None


@router.patch("/candidates/{candidate_id}")
async def patch_candidate(
    candidate_id: str, body: CandidatePatch, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    complete = bool(body.review_contact) or "experience" in (body.profile or {})
    cand = await scoped_candidate(ctx, candidate_id, all_applications=complete)
    data = body.model_dump(exclude_unset=True)
    if body.review_contact or body.review_version is not None:
        if candidate_id != cand.id:
            raise ProblemError(409, "contact-review-stale")
        kind = body.review_contact
        if (
            not kind
            or body.review_version is None
            or set(data) != {"review_contact", "review_version", f"add_{kind}"}
        ):
            raise ProblemError(422, "validation-error")
        value = (
            normalize_email(body.add_email or "")
            if kind == "email"
            else normalize_phone(body.add_phone or "")
        )
        if not value:
            raise ProblemError(422, "validation-error", field=kind)
        await candidates.review_contact(ctx, cand, kind, value, body.review_version)
        return await candidate_view(ctx, cand)
    sources = dict(cand.field_sources or {})
    for field in ("name", "name_latin", "headline", "city", "links", "tags"):
        if field in data and data[field] is not None:
            setattr(cand, field, data[field])
            sources[field] = {"source": "manual", "confidence": 1.0, "by": ctx.principal.sub}
    if body.profile:
        cand.profile = {**cand.profile, **body.profile}
        for key in body.profile:
            sources[f"profile.{key}"] = {"source": "manual", "confidence": 1.0}
    cand.field_sources = sources

    for kind, raw, norm in (
        ("email", body.add_email, normalize_email),
        ("phone", body.add_phone, normalize_phone),
    ):
        if raw:
            value = norm(raw)
            if value is None:
                raise ProblemError(422, "validation-error", f"invalid {kind}")
            taken = await ctx.session.scalar(
                select(CandidateContact.candidate_id).where(
                    CandidateContact.kind == kind,
                    CandidateContact.value_normalized == value,
                    CandidateContact.claimed.is_(False),
                )
            )
            if taken and taken != cand.id:
                await candidates.suggest(ctx, cand.id, taken, [f"same_{kind}"], 0.99)
            elif not taken:
                ctx.session.add(
                    CandidateContact(
                        id=new_id("ot"),
                        tenant_id=ctx.tenant,
                        candidate_id=cand.id,
                        kind=kind,
                        value_normalized=value,
                        is_primary=False,
                    )
                )
    candidates.reindex(cand)
    cand.bump()
    ctx.audit("candidate.updated", cand.id, {"fields": sorted(data)})
    return await candidate_view(ctx, cand)


class FileIn(BaseModel):
    name: str
    content_type: str
    size: int = Field(gt=0, le=10 * 1024 * 1024)
    application_id: str | None = None


@router.post("/candidates/{candidate_id}/files", status_code=201)
async def add_file(
    candidate_id: str, body: FileIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    cand = await scoped_candidate(ctx, candidate_id)
    if body.application_id is not None:
        app_id = await ctx.session.scalar(
            select(Application.id)
            .join(Stage, Stage.id == Application.stage_id)
            .where(
                Application.id == body.application_id,
                Application.candidate_id == cand.id,
                await authz.visible_candidate_applications(ctx),
            )
        )
        if not app_id:
            raise not_found("application")
    ticket = await ctx.platform.create_upload(
        ctx.tenant, name=body.name, content_type=body.content_type, size=body.size
    )
    row = CandidateFile(
        id=new_id("file"),
        tenant_id=ctx.tenant,
        candidate_id=cand.id,
        application_id=body.application_id,
        core_file_id=ticket.file_id,
        name=body.name,
        content_type=body.content_type,
        size=body.size,
        kind="resume",
        parse_status="pending",
    )
    ctx.session.add(row)
    return {
        "file_id": row.id,
        "upload_url": ticket.upload_url,
        "upload_id": ticket.file_id,
        "expires_at": ticket.expires_at,
    }


@router.post("/candidates/{candidate_id}/reparse")
async def reparse(candidate_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    cand = await scoped_candidate(ctx, candidate_id)
    latest = await ctx.session.scalar(
        select(CandidateFile)
        .where(await readable_files(ctx, cand))
        .order_by(CandidateFile.created_at.desc())
    )
    if latest is None:
        raise not_found("file")
    latest.parse_status = "pending"
    ctx.command(
        "intake_items",
        latest.application_id or cand.id,
        {
            "command": "reparse",
            "application_id": latest.application_id,
            "file_id": latest.id,
            "core_file_id": latest.core_file_id,
            "source": "reparse",
        },
    )
    return {"file_id": latest.id, "parse_status": "pending"}


class LookupIn(BaseModel):
    email: str | None = None
    phone: str | None = None


@router.post("/candidates/lookup")
async def lookup(body: LookupIn, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    emails = [e for e in [normalize_email(body.email or "")] if e]
    phones = [p for p in [normalize_phone(body.phone or "")] if p]
    found = await candidates.find_by_contacts(ctx, emails, phones)
    if not found or not await ctx.session.scalar(
        select(Candidate.id).where(Candidate.id == found[0].id, await authz.candidate_scope(ctx))
    ):
        return {"candidate_id": None, "applications": []}
    cand = found[0]
    rows = (
        await ctx.session.execute(
            select(Application, Stage)
            .join(Stage, Stage.id == Application.stage_id)
            .where(
                Application.candidate_id == cand.id,
                Application.status == "active",
                await authz.visible_candidate_applications(ctx),
            )
        )
    ).all()
    return {
        "candidate_id": cand.id,
        "applications": [{"job_id": a.job_id, "stage_category": s.category} for a, s in rows],
    }


@router.get("/duplicates")
async def duplicates(ctx: Annotated[Ctx, Depends(reader)], status: str = "open") -> dict[str, Any]:
    rows = (
        await ctx.session.scalars(
            select(DuplicateSuggestion)
            .where(DuplicateSuggestion.status == status)
            .order_by(DuplicateSuggestion.confidence.desc())
        )
    ).all()
    ids = {i for r in rows for i in (r.candidate_a, r.candidate_b)}
    cands = {
        c.id: c
        for c in (
            await ctx.session.scalars(
                select(Candidate).where(
                    Candidate.id.in_(ids or {"-"}),
                    await authz.candidate_scope(ctx, all_applications=True),
                )
            )
        ).all()
    }
    items = []
    for r in rows:
        a, b = cands.get(r.candidate_a), cands.get(r.candidate_b)
        if a is None or b is None:
            continue
        items.append(
            {
                "id": r.id,
                "signals": r.signals,
                "confidence": r.confidence,
                "status": r.status,
                "created_at": r.created_at,
                "a": {"id": a.id, "name": a.name, "city": a.city, "headline": a.headline},
                "b": {"id": b.id, "name": b.name, "city": b.city, "headline": b.headline},
            }
        )
    return {"items": items}


@router.post("/duplicates/{suggestion_id}/dismiss")
async def dismiss(suggestion_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    pair = await ctx.session.get(DuplicateSuggestion, suggestion_id)
    if pair is None:
        raise not_found("duplicate suggestion")
    await scoped_candidate(ctx, pair.candidate_a, all_applications=True)
    await scoped_candidate(ctx, pair.candidate_b, all_applications=True)
    row = await candidates.dismiss_duplicate(ctx, suggestion_id)
    return {"id": row.id, "status": row.status}


class MergeIn(BaseModel):
    other_candidate_id: str


@router.post("/candidates/{candidate_id}/merge")
async def merge(
    candidate_id: str, body: MergeIn, ctx: Annotated[Ctx, Depends(writer)]
) -> dict[str, Any]:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human", "merges are confirmed by a person")
    await scoped_candidate(ctx, candidate_id, all_applications=True)
    await scoped_candidate(ctx, body.other_candidate_id, all_applications=True)
    record = await candidates.merge(ctx, candidate_id, body.other_candidate_id)
    return {
        "merge_id": record.id,
        "kept": record.kept_id,
        "merged": record.merged_id,
        "undo_until": record.merged_at.isoformat(),
    }


@router.post("/candidates/{candidate_id}/unmerge")
async def unmerge(candidate_id: str, ctx: Annotated[Ctx, Depends(writer)]) -> dict[str, Any]:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human", "merges are confirmed by a person")
    await scoped_candidate(ctx, candidate_id, all_applications=True)
    record = await candidates.unmerge(ctx, candidate_id)
    return {"merge_id": record.id, "restored": record.merged_id}


@router.post("/candidates/{candidate_id}/data-export")
async def data_export(candidate_id: str, ctx: Annotated[Ctx, Depends(reader)]) -> dict[str, Any]:
    if authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise ProblemError(403, "forbidden", "only admins export a candidate's data")
    cand = await candidates.get_candidate(ctx, candidate_id)
    ctx.audit("candidate.exported", cand.id)
    return await candidates.export_candidate(ctx, cand)


@router.delete("/candidates/{candidate_id}")
async def delete(
    candidate_id: str, request: Request, ctx: Annotated[Ctx, Depends(writer)]
) -> Response:
    if authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise ProblemError(403, "forbidden", "only admins delete candidates")
    reason = request.query_params.get("reason") or "manual"
    cand = await candidates.get_candidate(ctx, candidate_id)
    counts = await candidates.delete_candidate(
        ctx, cand, "manual" if reason == "manual" else reason
    )
    return JSONResponse({"deleted": candidate_id, **counts})
