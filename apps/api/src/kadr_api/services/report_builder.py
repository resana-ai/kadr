import csv
import io
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from pydantic import ValidationError
from sqlalchemy import or_, select

from kadr_api.context import Ctx
from kadr_api.domain import automations as rules
from kadr_api.domain import inclusive
from kadr_api.domain.report_specs import (
    AVERAGES,
    FIXED_GROUPS,
    RATES,
    TIME_GROUPS,
    ReportSpec,
    csv_cell,
)
from kadr_api.errors import ProblemError, forbidden, not_found
from kadr_api.models import (
    Application,
    CustomField,
    Department,
    Job,
    Location,
    Member,
    RejectionReason,
    SavedReport,
    Stage,
)
from kadr_api.services.automation import facts_for
from kadr_api.services.org import settings_dict
from kadr_api.services.reports import reached_categories, scope_jobs
from kadr_common.ids import new_id
from kadr_common.platform import PlatformError

log = structlog.get_logger(__name__)

PROMPT = "prompts/kadr/report_writer"
MAX_ROWS = 100
NONE = "-"


async def field_keys(ctx: Ctx) -> dict[str, CustomField]:
    return {
        f"custom.{f.key}": f
        for f in (
            await ctx.session.scalars(
                select(CustomField).where(CustomField.active.is_(True)).order_by(CustomField.label)
            )
        ).all()
    }


async def checked(ctx: Ctx, spec: ReportSpec) -> ReportSpec:
    known = await field_keys(ctx)
    used = [spec.group_by, spec.split_by, spec.field, *(c.field for c in spec.filters)]
    for name in used:
        if name and name.startswith("custom.") and name not in known:
            raise ProblemError(422, "validation-error", f"unknown field {name}")
    if spec.field and known[spec.field].kind != "number":
        raise ProblemError(422, "validation-error", "only a number field can be averaged")
    return spec


async def _labels(ctx: Ctx, jobs: list[Job]) -> dict[str, dict[str, dict[str, str]]]:
    def pair(fa: str, en: str | None) -> dict[str, str]:
        return {"fa": fa, "en": en or fa}

    names: dict[str, dict[str, dict[str, str]]] = {
        "job": {j.id: pair(j.title, j.title_en) for j in jobs}
    }
    names["department"] = {
        d.id: pair(d.name, None) for d in (await ctx.session.scalars(select(Department))).all()
    }
    names["location"] = {
        x.id: pair(x.name, None) for x in (await ctx.session.scalars(select(Location))).all()
    }
    names["owner"] = {
        m.user_id: pair(m.name, None) for m in (await ctx.session.scalars(select(Member))).all()
    }
    names["rejection_reason"] = {
        r.code: pair(r.label_fa, r.label_en)
        for r in (await ctx.session.scalars(select(RejectionReason))).all()
    }
    return names


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


def measure(
    name: str,
    apps: list[Application],
    reached: dict[str, set[str]],
    facts: dict[str, dict[str, Any]],
    now: datetime,
    field: str | None = None,
) -> float | int | None:
    def got(category: str) -> int:
        return sum(1 for a in apps if category in reached[a.id])

    match name:
        case "applications":
            return len(apps)
        case "active":
            return sum(1 for a in apps if a.status == "active")
        case "interviewed":
            return got("interview")
        case "offers":
            return got("offer")
        case "hires":
            return sum(1 for a in apps if a.status == "hired")
        case "rejected":
            return sum(1 for a in apps if a.status == "rejected")
        case "withdrawn":
            return sum(1 for a in apps if a.status == "withdrawn")
        case "interview_rate":
            return _rate(got("interview"), len(apps))
        case "offer_rate":
            return _rate(got("offer"), len(apps))
        case "hire_rate":
            return _rate(sum(1 for a in apps if a.status == "hired"), len(apps))
        case "days_to_hire":
            return _median(
                [(a.hired_at - a.applied_at).total_seconds() / 86400 for a in apps if a.hired_at]
            )
        case "hours_to_first_review":
            return _median(
                [
                    (a.first_reviewed_at - a.applied_at).total_seconds() / 3600
                    for a in apps
                    if a.first_reviewed_at
                ]
            )
        case "days_in_stage":
            return _median(
                [
                    (now - a.stage_entered_at).total_seconds() / 86400
                    for a in apps
                    if a.status == "active"
                ]
            )
        case _:
            numbers = [
                float(v)
                for a in apps
                if isinstance(v := facts[a.id].get(field or ""), (int, float))
                and not isinstance(v, bool)
            ]
            return round(statistics.fmean(numbers), 2) if numbers else None


async def run(ctx: Ctx, spec: ReportSpec) -> dict[str, Any]:
    spec = await checked(ctx, spec)
    jobs = await scope_jobs(ctx, None)
    if spec.job_ids:
        jobs = [j for j in jobs if j.id in spec.job_ids]
    by_job = {j.id: j for j in jobs}
    start = ctx.now - timedelta(days=spec.days)
    apps = list(
        (
            await ctx.session.scalars(
                select(Application).where(
                    Application.job_id.in_(list(by_job) or ["-"]),
                    Application.applied_at >= start,
                    Application.applied_at <= ctx.now,
                )
            )
        ).all()
    )
    facts = await facts_for(ctx, apps)
    apps = [a for a in apps if rules.evaluate(spec.filters, facts[a.id], spec.match)[0]]
    reached = await reached_categories(ctx, apps)
    stages = {s.id: s for s in (await ctx.session.scalars(select(Stage))).all()}
    labels = await _labels(ctx, jobs)
    zone = ZoneInfo(str((await settings_dict(ctx)).get("timezone") or "Asia/Tehran"))
    stage_order: dict[str, int] = {}

    def keys(app: Application, group: str) -> list[str]:
        job = by_job[app.job_id]
        if group.startswith("custom."):
            value = facts[app.id].get(group)
            if value is None:
                return [NONE]
            return ["yes" if value is True else "no" if value is False else str(value)]
        if group == "stage":
            stage = stages[app.stage_id]
            stage_order[stage.name] = min(stage_order.get(stage.name, 99), stage.position)
            labels.setdefault("stage", {})[stage.name] = {
                "fa": stage.name,
                "en": stage.name_en or stage.name,
            }
            return [stage.name]
        if group == "month":
            return [app.applied_at.astimezone(zone).strftime("%Y-%m-01")]
        if group == "week":
            day = app.applied_at.astimezone(zone).date()
            return [(day - timedelta(days=(day.weekday() + 2) % 7)).isoformat()]
        if group == "tag":
            return list(app.tags) or [NONE]
        value = {
            "job": app.job_id,
            "department": job.department_id,
            "location": job.location_id,
            "seniority": job.seniority,
            "source": app.source_type,
            "channel": app.source_channel,
            "status": app.status,
            "owner": app.owner_id,
            "band": app.band,
            "rejection_reason": app.rejection_reason_code,
            "city": facts[app.id].get("city"),
        }[group]
        return [str(value) if value else NONE]

    def named(group: str, key: str) -> dict[str, Any]:
        found = labels.get(group, {}).get(key)
        return {"key": key, "label": found} if found else {"key": key, "label": None}

    groups: dict[str, list[Application]] = defaultdict(list)
    for app in apps:
        for key in keys(app, spec.group_by):
            groups[key].append(app)
    splits: list[str] = []
    rows = []
    for key, members in groups.items():
        row: dict[str, Any] = {
            **named(spec.group_by, key),
            "values": {
                m: measure(m, members, reached, facts, ctx.now, spec.field) for m in spec.measures
            },
            "count": len(members),
        }
        if spec.split_by:
            parts: dict[str, list[Application]] = defaultdict(list)
            for app in members:
                for part in keys(app, spec.split_by):
                    parts[part].append(app)
            splits.extend(p for p in parts if p not in splits)
            row["split"] = {
                p: measure(spec.measures[0], group, reached, facts, ctx.now, spec.field)
                for p, group in parts.items()
            }
        rows.append(row)
    first = spec.measures[0]
    if spec.group_by in TIME_GROUPS:
        rows.sort(key=lambda r: r["key"])
    elif spec.group_by == "stage":
        rows.sort(key=lambda r: stage_order.get(r["key"], 99))
    else:
        rows.sort(key=lambda r: (r["values"][first] is None, -(r["values"][first] or 0), r["key"]))
    split_order = sorted(splits, key=lambda s: stage_order.get(s, 0) if stage_order else s)
    return {
        "spec": spec.model_dump(),
        "rows": rows[:MAX_ROWS],
        "more_rows": max(len(rows) - MAX_ROWS, 0),
        "splits": [named(spec.split_by, s) for s in split_order] if spec.split_by else [],
        "totals": {m: measure(m, apps, reached, facts, ctx.now, spec.field) for m in spec.measures},
        "applications": len(apps),
        "units": {
            m: "rate" if m in RATES else "average" if m in AVERAGES else "count"
            for m in spec.measures
        },
        "counted_twice": "tag" in (spec.group_by, spec.split_by),
        "from": start,
        "to": ctx.now,
        "data_as_of": ctx.now,
    }


def to_csv(result: dict[str, Any], locale: str) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    spec = result["spec"]

    def label(item: dict[str, Any]) -> str:
        named = item["label"]
        return str(named[locale] if named else "" if item["key"] == NONE else item["key"])

    head = result["splits"] if spec["split_by"] else None
    writer.writerow(
        [csv_cell(spec["group_by"]), *([label(s) for s in head] if head else spec["measures"])]
    )
    for row in result["rows"]:
        values = (
            [row["split"].get(s["key"]) for s in head] if head else list(row["values"].values())
        )
        writer.writerow([csv_cell(label(row)), *("" if v is None else v for v in values)])
    return "\ufeff" + buffer.getvalue()


def report_view(row: SavedReport, me: str) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "spec": row.spec,
        "shared": row.shared,
        "mine": row.owner_id == me,
        "sentence": row.sentence,
        "updated_at": row.updated_at,
    }


async def list_reports(ctx: Ctx) -> list[dict[str, Any]]:
    me = ctx.principal.sub
    rows = (
        await ctx.session.scalars(
            select(SavedReport)
            .where(or_(SavedReport.owner_id == me, SavedReport.shared.is_(True)))
            .order_by(SavedReport.name)
        )
    ).all()
    return [report_view(r, me) for r in rows]


async def get_report(ctx: Ctx, report_id: str, *, edit: bool = False) -> SavedReport:
    row = await ctx.session.get(SavedReport, report_id)
    me = ctx.principal.sub
    if row is None or row.tenant_id != ctx.tenant or (row.owner_id != me and not row.shared):
        raise not_found("report")
    if edit and row.owner_id != me:
        raise forbidden("only the person who made this report can change it")
    return row


async def save_report(
    ctx: Ctx,
    *,
    name: str,
    spec: ReportSpec,
    shared: bool,
    sentence: str | None,
    row: SavedReport | None = None,
) -> SavedReport:
    spec = await checked(ctx, spec)
    if row is None:
        row = SavedReport(
            id=new_id("rpt"), tenant_id=ctx.tenant, owner_id=ctx.principal.sub, updated_at=ctx.now
        )
        ctx.session.add(row)
    row.name, row.spec, row.shared, row.sentence = name, spec.model_dump(), shared, sentence
    await ctx.session.flush()
    return row


async def write_from_sentence(ctx: Ctx, sentence: str) -> dict[str, Any]:
    flags = inclusive.check(sentence)
    if flags:
        raise ProblemError(
            422, "protected-attribute", flags[0].suggestion, flags=[f.as_dict() for f in flags]
        )
    known = await field_keys(ctx)
    jobs = [j for j in await scope_jobs(ctx, None) if j.status in ("open", "paused", "filled")][:60]
    refs = {f"j{i}": j for i, j in enumerate(jobs, 1)}
    try:
        answer = await ctx.platform.ai(
            PROMPT,
            {
                "sentence": sentence,
                "groups": list(FIXED_GROUPS),
                "fields": [
                    {"key": key, "label": f.label_en or f.label, "kind": f.kind}
                    for key, f in known.items()
                ],
                "jobs": [{"ref": r, "title": j.title_en or j.title} for r, j in refs.items()],
            },
            org_id=ctx.tenant,
            locale=ctx.locale,
        )
    except PlatformError as exc:
        log.warning("reports.writer_unavailable", status=exc.status)
        return {"available": False, "spec": None, "problems": [], "left_out": []}
    out = answer.output
    base = {
        "available": True,
        "name": str(out.get("name") or "")[:200],
        "left_out": [str(x)[:300] for x in out.get("left_out") or []][:5],
        "prompt_version": answer.prompt_version,
        "model": answer.model_version,
    }
    try:
        filters = []
        for item in out.get("filters") or []:
            value: Any = item.get("value")
            if item.get("field") in rules.YES_NO:
                value = str(value).strip().lower() in ("true", "yes", "1")
            elif item.get("op") in ("at_least", "at_most"):
                value = float(str(value))
            filters.append({"field": item.get("field"), "op": item.get("op"), "value": value})
        spec = await checked(
            ctx,
            ReportSpec.model_validate(
                {
                    "measures": out.get("measures"),
                    "group_by": out.get("group_by"),
                    "split_by": out.get("split_by") or None,
                    "filters": filters,
                    "job_ids": [refs[r].id for r in out.get("jobs") or [] if r in refs],
                    "days": min(max(int(out.get("days") or 90), 7), 1095),
                    "field": out.get("field") or None,
                }
            ),
        )
    except ValidationError as exc:
        problems = [str(e["msg"]).removeprefix("Value error, ") for e in exc.errors()]
        return {**base, "spec": None, "problems": problems[:5]}
    except (ProblemError, ValueError, TypeError) as exc:
        detail = exc.detail if isinstance(exc, ProblemError) else None
        return {**base, "spec": None, "problems": [detail or "one of the filters is not valid"]}
    return {**base, "spec": spec.model_dump(), "problems": []}
