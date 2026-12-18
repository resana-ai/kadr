from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import func, or_, select

from kadr_api.context import Ctx
from kadr_api.domain.custom_fields import MAX_FIELDS, FieldSpec, clean_value, slug, supported
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateFile,
    CustomField,
    CustomFieldValue,
    Job,
)
from kadr_api.services import authz
from kadr_api.services.automation import ensure_reads_people
from kadr_api.services.redact import redact_pages
from kadr_common.ids import new_id, short_code
from kadr_common.platform import PlatformError

log = structlog.get_logger(__name__)

PROMPT = "prompts/kadr/field_reader"
MAX_LINES = 220
PER_RUN = 5


def field_view(row: CustomField) -> dict[str, Any]:
    return {
        "id": row.id,
        "key": row.key,
        "label": row.label,
        "label_en": row.label_en,
        "kind": row.kind,
        "options": row.options,
        "hint": row.hint,
        "from_resume": row.from_resume,
        "job_id": row.job_id,
        "active": row.active,
        "position": row.position,
    }


async def ensure_manage(ctx: Ctx, job_id: str | None) -> None:
    if job_id is None:
        authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    else:
        await authz.load_job(ctx, job_id, Action.JOB_MANAGE)


async def fields_for(
    ctx: Ctx, job_id: str | None, *, inactive: bool = False, only_org: bool = False
) -> list[CustomField]:
    stmt = select(CustomField).order_by(CustomField.position, CustomField.created_at)
    if not inactive:
        stmt = stmt.where(CustomField.active.is_(True))
    if only_org:
        stmt = stmt.where(CustomField.job_id.is_(None))
    elif job_id:
        stmt = stmt.where(or_(CustomField.job_id.is_(None), CustomField.job_id == job_id))
    return list((await ctx.session.scalars(stmt)).all())


async def save_field(ctx: Ctx, spec: FieldSpec, row: CustomField | None = None) -> CustomField:
    await ensure_manage(ctx, spec.job_id)
    if row is None:
        count = await ctx.session.scalar(select(func.count()).select_from(CustomField)) or 0
        if count >= MAX_FIELDS * 5:
            raise ProblemError(422, "validation-error", "too many fields")
        key = slug(spec.label_en or spec.label)
        taken = await ctx.session.scalar(select(CustomField.id).where(CustomField.key == key))
        row = CustomField(
            id=new_id("fld"),
            tenant_id=ctx.tenant,
            key=f"{key}_{short_code(4).lower()}" if taken else key,
            position=int(count),
        )
        ctx.session.add(row)
    elif spec.kind != row.kind or spec.job_id != row.job_id:
        used = await ctx.session.scalar(
            select(func.count())
            .select_from(CustomFieldValue)
            .where(CustomFieldValue.field_id == row.id, CustomFieldValue.status == "confirmed")
        )
        if used:
            raise ProblemError(
                409, "conflict", f"{used} applications already use this field; add a new one"
            )
    for key_name, value in spec.model_dump().items():
        setattr(row, key_name, value)
    ctx.audit("custom_field.saved", row.key, {"job_id": row.job_id, "kind": row.kind})
    await ctx.session.flush()
    return row


async def get_field(ctx: Ctx, field_id: str) -> CustomField:
    row = await ctx.session.get(CustomField, field_id)
    if row is None or row.tenant_id != ctx.tenant:
        raise not_found("field")
    return row


async def values_view(ctx: Ctx, app: Application) -> list[dict[str, Any]]:
    values = {
        v.field_id: v
        for v in (
            await ctx.session.scalars(
                select(CustomFieldValue).where(CustomFieldValue.application_id == app.id)
            )
        ).all()
    }
    return [
        {
            "field": field_view(f),
            "value": v.value if (v := values.get(f.id)) else None,
            "status": v.status if v else "empty",
            "source": v.source if v else None,
            "quote": v.quote if v else None,
            "page": v.page if v else None,
            "model": v.model_version if v else None,
            "decided_by": v.decided_by if v else None,
            "decided_at": v.decided_at if v else None,
        }
        for f in await fields_for(ctx, app.job_id)
    ]


async def _value_row(ctx: Ctx, app: Application, field: CustomField) -> CustomFieldValue:
    row = await ctx.session.scalar(
        select(CustomFieldValue).where(
            CustomFieldValue.application_id == app.id, CustomFieldValue.field_id == field.id
        )
    )
    if row is None:
        row = CustomFieldValue(
            id=new_id("fvl"),
            tenant_id=ctx.tenant,
            field_id=field.id,
            application_id=app.id,
            job_id=app.job_id,
        )
        ctx.session.add(row)
    return row


async def set_value(ctx: Ctx, app: Application, field: CustomField, value: Any) -> None:
    if field.job_id not in (None, app.job_id) or not field.active:
        raise not_found("field")
    try:
        clean = clean_value(field.kind, field.options, value)
    except ValueError as exc:
        raise ProblemError(422, "validation-error", str(exc), field=field.key) from exc
    row = await _value_row(ctx, app, field)
    kept = row.source == "resume" and row.value == clean and clean is not None
    row.value = clean
    row.status = "confirmed" if clean is not None else "dismissed"
    if not kept:
        row.source, row.quote, row.page = "person", None, None
        row.prompt_version, row.model_version = None, None
    row.decided_by, row.decided_at = ctx.principal.sub, ctx.now
    ctx.activity(
        "field.set", application_id=app.id, job_id=app.job_id, ref=field.id, meta={"key": field.key}
    )
    ctx.push_live("application.updated", job_id=app.job_id, application_id=app.id)


async def resume_lines(ctx: Ctx, app: Application) -> list[dict[str, Any]]:
    resume = (
        await ctx.session.get(CandidateFile, app.resume_file_id) if app.resume_file_id else None
    )
    if resume is None or not resume.parsed_pages:
        return []
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    known = [v for v in ((candidate.name, candidate.city) if candidate else ()) if v]
    out: list[dict[str, Any]] = []
    for number, page in enumerate(redact_pages([str(p) for p in resume.parsed_pages], known), 1):
        for line in page.splitlines():
            text = line.strip()
            if text and text != "▇▇▇" and len(out) < MAX_LINES:
                out.append({"n": len(out) + 1, "text": text[:400], "page": number})
    return out


async def read_resume(
    ctx: Ctx, app: Application, *, fields: list[CustomField] | None = None
) -> dict[str, Any]:
    wanted = fields if fields is not None else await fields_for(ctx, app.job_id)
    decided = set(
        (
            await ctx.session.scalars(
                select(CustomFieldValue.field_id).where(
                    CustomFieldValue.application_id == app.id,
                    CustomFieldValue.status.in_(["confirmed", "dismissed"]),
                )
            )
        ).all()
    )
    wanted = [f for f in wanted if f.from_resume and f.id not in decided]
    if not wanted:
        return {"available": True, "asked": 0, "found": 0}
    lines = await resume_lines(ctx, app)
    if not lines:
        return {"available": True, "asked": len(wanted), "found": 0, "no_resume": True}
    refs = {f"f{i}": f for i, f in enumerate(wanted, 1)}
    try:
        answer = await ctx.platform.ai(
            PROMPT,
            {
                "fields": [
                    {
                        "ref": ref,
                        "label": f.label_en or f.label,
                        "kind": f.kind,
                        "options": f.options,
                        "hint": f.hint,
                    }
                    for ref, f in refs.items()
                ],
                "lines": [{"n": x["n"], "text": x["text"]} for x in lines],
            },
            org_id=ctx.tenant,
            locale=app.locale,
        )
    except PlatformError as exc:
        log.warning("fields.reader_unavailable", application_id=app.id, status=exc.status)
        return {"available": False, "asked": len(wanted), "found": 0}
    by_line = {x["n"]: x for x in lines}
    answers = {str(a.get("ref")): a for a in answer.output.get("fields") or []}
    found = 0
    for ref, field in refs.items():
        item = answers.get(ref, {})
        line = by_line.get(item.get("line") or 0)
        value = None
        if line is not None:
            try:
                value = clean_value(field.kind, field.options, item.get("value"))
            except ValueError:
                value = None
            if value is not None and not supported(field.kind, value, line["text"]):
                value = None
        row = await _value_row(ctx, app, field)
        row.value = value
        row.status = "proposed" if value is not None else "not_found"
        row.source = "resume"
        row.quote = line["text"] if line and value is not None else None
        row.page = line["page"] if line and value is not None else None
        row.prompt_version, row.model_version = answer.prompt_version, answer.model_version
        found += value is not None
    ctx.push_live("application.updated", job_id=app.job_id, application_id=app.id)
    return {"available": True, "asked": len(wanted), "found": found}


async def read_waiting(ctx: Ctx) -> int:
    fields = [f for f in await fields_for(ctx, None) if f.from_resume]
    if not fields:
        return 0
    done = 0
    apps = (
        await ctx.session.scalars(
            select(Application)
            .join(CandidateFile, CandidateFile.id == Application.resume_file_id)
            .where(
                Application.status == "active",
                Application.applied_at >= ctx.now - timedelta(days=30),
                CandidateFile.parse_status.not_in(["pending", "parse_failed"]),
                or_(
                    *(
                        Application.id.not_in(
                            select(CustomFieldValue.application_id).where(
                                CustomFieldValue.field_id == f.id
                            )
                        )
                        & (Application.job_id == f.job_id if f.job_id else Application.id != "")
                        for f in fields
                    )
                ),
            )
            .order_by(Application.applied_at.desc())
            .limit(PER_RUN)
        )
    ).all()
    for app in apps:
        have = set(
            (
                await ctx.session.scalars(
                    select(CustomFieldValue.field_id).where(
                        CustomFieldValue.application_id == app.id
                    )
                )
            ).all()
        )
        mine = [f for f in fields if f.job_id in (None, app.job_id) and f.id not in have]
        result = await read_resume(ctx, app, fields=mine)
        if not result["available"]:
            break
        if result.get("no_resume"):
            for field in mine:
                row = await _value_row(ctx, app, field)
                row.status, row.source = "not_found", "resume"
        done += 1
    return done


async def proposed(ctx: Ctx, job_id: str | None, limit: int = 50) -> list[dict[str, Any]]:
    from kadr_api.services.applications import display_name, is_anonymous

    ensure_reads_people(ctx)
    stmt = (
        select(CustomFieldValue, CustomField, Application)
        .join(CustomField, CustomField.id == CustomFieldValue.field_id)
        .join(Application, Application.id == CustomFieldValue.application_id)
        .where(
            CustomFieldValue.status == "proposed",
            CustomField.active.is_(True),
            Application.status == "active",
        )
        .order_by(Application.applied_at.desc(), CustomField.position)
        .limit(limit)
    )
    if job_id:
        await authz.load_job(ctx, job_id)
        stmt = stmt.where(Application.job_id == job_id)
    visible = await authz.visible_job_ids(ctx)
    if visible is not None:
        stmt = stmt.where(Application.job_id.in_(visible or {"-"}))
    out = []
    for value, field, app in (await ctx.session.execute(stmt)).all():
        candidate = await ctx.session.get(Candidate, app.candidate_id)
        job = await ctx.session.get(Job, app.job_id)
        out.append(
            {
                "application_id": app.id,
                "job_id": app.job_id,
                "name": display_name(app, candidate, await is_anonymous(ctx, app), ctx.locale),
                "job_title": job.title if job else "",
                "job_title_en": job.title_en if job else None,
                "field": field_view(field),
                "value": value.value,
                "quote": value.quote,
                "page": value.page,
            }
        )
    return out


async def suggest(ctx: Ctx, sentence: str) -> dict[str, Any]:
    from kadr_api.domain import inclusive

    flags = inclusive.check(sentence)
    if flags:
        raise ProblemError(
            422, "protected-attribute", flags[0].suggestion, flags=[f.as_dict() for f in flags]
        )
    try:
        answer = await ctx.platform.ai(
            "prompts/kadr/field_writer",
            {"sentence": sentence},
            org_id=ctx.tenant,
            locale=ctx.locale,
        )
    except PlatformError as exc:
        log.warning("fields.writer_unavailable", status=exc.status)
        return {"available": False, "fields": []}
    fields = []
    for item in answer.output.get("fields") or []:
        try:
            spec = FieldSpec.model_validate(
                {k: item.get(k) for k in ("label", "label_en", "kind", "hint")}
                | {"options": item.get("options") or [], "from_resume": bool(item["from_resume"])}
            )
        except ValueError, KeyError:
            continue
        fields.append(spec.model_dump())
    return {
        "available": True,
        "fields": fields[:8],
        "prompt_version": answer.prompt_version,
        "model": answer.model_version,
    }
