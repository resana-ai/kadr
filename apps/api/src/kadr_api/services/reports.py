import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.fairness import stage_pass_rates
from kadr_api.domain.lifecycle import ACTIVE_JOB_STATUSES, StageCategory
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError
from kadr_api.models import (
    Activity,
    Application,
    Interview,
    Job,
    JobPosting,
    Offer,
    Scorecard,
    SelfId,
    Stage,
)
from kadr_api.services import authz
from kadr_api.services.crypto import unseal

FUNNEL_ORDER = [
    c.value
    for c in (
        StageCategory.APPLIED,
        StageCategory.SCREEN,
        StageCategory.ASSESSMENT,
        StageCategory.INTERVIEW,
        StageCategory.OFFER,
        StageCategory.HIRED,
    )
]


async def scope_jobs(ctx: Ctx, job_id: str | None) -> list[Job]:
    r = authz.role(ctx)
    if r == Role.INTERVIEWER:
        raise ProblemError(403, "forbidden", "reports are not available for interviewers")
    if job_id:
        job, _ = await authz.load_job(ctx, job_id, Action.REPORTS_VIEW)
        return [job]
    visible = await authz.visible_job_ids(ctx)
    stmt = select(Job)
    if visible is not None:
        stmt = stmt.where(Job.id.in_(visible or {"-"}))
    return list((await ctx.session.scalars(stmt)).all())


async def _apps(ctx: Ctx, jobs: list[Job], start: datetime, end: datetime) -> list[Application]:
    ids = [j.id for j in jobs]
    return list(
        (
            await ctx.session.scalars(
                select(Application).where(
                    Application.job_id.in_(ids or ["-"]),
                    Application.applied_at >= start,
                    Application.applied_at <= end,
                )
            )
        ).all()
    )


async def reached_categories(ctx: Ctx, apps: list[Application]) -> dict[str, set[str]]:
    stage_cat = {s.id: s.category for s in (await ctx.session.scalars(select(Stage))).all()}
    reached: dict[str, set[str]] = defaultdict(set)
    for app in apps:
        reached[app.id].add(StageCategory.APPLIED.value)
        reached[app.id].add(stage_cat.get(app.stage_id, "applied"))
    moves = (
        await ctx.session.scalars(
            select(Activity).where(
                Activity.application_id.in_([a.id for a in apps] or ["-"]),
                Activity.kind.in_(["application.moved", "application.hired"]),
            )
        )
    ).all()
    for move in moves:
        if move.application_id is None:
            continue
        to = move.meta.get("to")
        if to in stage_cat:
            reached[move.application_id].add(stage_cat[to])
        if move.kind == "application.hired":
            reached[move.application_id].add(StageCategory.HIRED.value)
    for cats in reached.values():
        top = max((FUNNEL_ORDER.index(c) for c in cats if c in FUNNEL_ORDER), default=0)
        cats.update(FUNNEL_ORDER[: top + 1])
    return reached


def _window(
    start: datetime | None, end: datetime | None, now: datetime
) -> tuple[datetime, datetime]:
    end = end or now
    return start or end - timedelta(days=90), end


async def funnel(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    apps = await _apps(ctx, jobs, s, e)
    reached = await reached_categories(ctx, apps)
    counts = {c: sum(1 for cats in reached.values() if c in cats) for c in FUNNEL_ORDER}
    steps = []
    previous = None
    for cat in FUNNEL_ORDER:
        n = counts[cat]
        steps.append(
            {
                "stage_category": cat,
                "count": n,
                "conversion": round(n / previous, 4) if previous else None,
            }
        )
        previous = n
    rejected = sum(1 for a in apps if a.status == "rejected")
    return {
        "funnel": steps,
        "total": len(apps),
        "rejected": rejected,
        "withdrawn": sum(1 for a in apps if a.status == "withdrawn"),
        "from": s,
        "to": e,
        "data_as_of": ctx.now,
    }


async def time_to_hire(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    apps = await _apps(ctx, jobs, s, e)
    hired = (
        await ctx.session.scalars(
            select(Application).where(
                Application.job_id.in_([job.id for job in jobs]),
                Application.hired_at >= s,
                Application.hired_at <= e,
            )
        )
    ).all()
    tth = [(a.hired_at - a.applied_at).total_seconds() / 86400 for a in hired if a.hired_at]
    job_map = {j.id: j for j in jobs}
    ttf = [
        (a.hired_at - published).total_seconds() / 86400
        for a in hired
        if a.hired_at
        and a.job_id in job_map
        and (published := job_map[a.job_id].published_at) is not None
    ]
    first_review = [
        (a.first_reviewed_at - a.applied_at).total_seconds() / 3600
        for a in apps
        if a.first_reviewed_at
    ]
    return {
        "hires": len(hired),
        "time_to_hire_median_days": round(statistics.median(tth), 1) if tth else None,
        "time_to_fill_median_days": round(statistics.median(ttf), 1) if ttf else None,
        "time_to_first_review_median_hours": round(statistics.median(first_review), 1)
        if first_review
        else None,
        "median_days_in_stage": await stage_durations_raw(ctx, apps),
        "from": s,
        "to": e,
        "data_as_of": ctx.now,
    }


async def stage_durations_raw(ctx: Ctx, apps: list[Application]) -> dict[str, float]:
    stage_cat = {st.id: st.category for st in (await ctx.session.scalars(select(Stage))).all()}
    moves = (
        await ctx.session.scalars(
            select(Activity)
            .where(
                Activity.application_id.in_([a.id for a in apps] or ["-"]),
                Activity.kind == "application.moved",
            )
            .order_by(Activity.at)
        )
    ).all()
    by_app: dict[str, list[Activity]] = defaultdict(list)
    for m in moves:
        if m.application_id:
            by_app[m.application_id].append(m)
    durations: dict[str, list[float]] = defaultdict(list)
    for app in apps:
        cursor = app.applied_at
        for m in by_app.get(app.id, []):
            cat = stage_cat.get(str(m.meta.get("from")), "applied")
            durations[cat].append((m.at - cursor).total_seconds() / 86400)
            cursor = m.at
    return {cat: round(statistics.median(vals), 1) for cat, vals in durations.items() if vals}


async def sources(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    apps = await _apps(ctx, jobs, s, e)
    reached = await reached_categories(ctx, apps)
    postings = (
        await ctx.session.scalars(
            select(JobPosting).where(JobPosting.job_id.in_([j.id for j in jobs] or ["-"]))
        )
    ).all()
    rows: dict[str, dict[str, Any]] = {}
    for p in postings:
        key = p.channel.split(":")[0]
        row = rows.setdefault(
            key,
            {
                "channel": key,
                "label": p.channel_label,
                "clicks": 0,
                "views": 0,
                "applies": 0,
                "interviews": 0,
                "hires": 0,
                "cost": 0,
                "unknown_stats": False,
            },
        )
        row["clicks"] += p.clicks
        row["views"] += p.views
        row["cost"] += p.cost_amount or 0
        if p.mode == "guided_manual" and p.status == "awaiting_manual":
            row["unknown_stats"] = True
    for app in apps:
        key = app.source_channel or app.source_type
        if app.source_type == "referral":
            key = "referral"
        row = rows.setdefault(
            key,
            {
                "channel": key,
                "label": key,
                "clicks": 0,
                "views": 0,
                "applies": 0,
                "interviews": 0,
                "hires": 0,
                "cost": 0,
                "unknown_stats": False,
            },
        )
        row["applies"] += 1
        if StageCategory.INTERVIEW.value in reached[app.id]:
            row["interviews"] += 1
        if app.status == "hired":
            row["hires"] += 1
    total = sum(r["applies"] for r in rows.values()) or 1
    out = []
    for row in rows.values():
        row["share_of_applies"] = round(row["applies"] / total, 4)
        row["cost_per_hire"] = (
            {"amount": row["cost"] // row["hires"], "currency": "IRR"}
            if row["hires"] and row["cost"]
            else None
        )
        row["cost"] = {"amount": row["cost"], "currency": "IRR"} if row["cost"] else None
        out.append(row)
    out.sort(key=lambda r: (-r["hires"], -r["applies"]))
    return {"sources": out, "from": s, "to": e, "data_as_of": ctx.now}


async def fairness(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.REPORTS_FAIRNESS)
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    apps = await _apps(ctx, jobs, s, e)
    reached = await reached_categories(ctx, apps)
    ids = {a.id for a in apps}
    selfids = (
        await ctx.session.scalars(select(SelfId).where(SelfId.application_id.in_(ids or {"-"})))
    ).all()
    groups: dict[str, dict[str, str]] = {}
    for row in selfids:
        try:
            groups[row.application_id] = {
                k: str(v) for k, v in unseal(row.tenant_id, row.payload).items()
            }
        except ValueError:
            continue
    out: dict[str, Any] = {
        "dimensions": [],
        "min_group_size": 30,
        "responses": len(groups),
        "from": s,
        "to": e,
        "data_as_of": ctx.now,
    }
    for dimension in ("gender", "age_band"):
        stages = []
        for idx in range(1, len(FUNNEL_ORDER)):
            prev_cat, cat = FUNNEL_ORDER[idx - 1], FUNNEL_ORDER[idx]
            rows = [
                (groups[app_id][dimension], cat in reached[app_id])
                for app_id in groups
                if dimension in groups[app_id] and prev_cat in reached[app_id]
            ]
            if not rows:
                continue
            rates = stage_pass_rates(rows)
            stages.append(
                {
                    "from": prev_cat,
                    "to": cat,
                    "groups": [_asdict(r) for r in rates],
                }
            )
        out["dimensions"].append({"dimension": dimension, "stages": stages})
    ctx.audit("report.fairness_viewed", job_id or "org")
    return out


def _asdict(rate: Any) -> dict[str, Any]:
    return {
        f: getattr(rate, f)
        for f in ("group", "entered", "passed", "rate", "impact_ratio", "hidden", "alert")
    }


async def team_activity(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.job_id.in_([j.id for j in jobs] or ["-"]),
                Interview.starts_at >= s,
                Interview.starts_at <= e,
            )
        )
    ).all()
    cards = (
        await ctx.session.scalars(
            select(Scorecard).where(Scorecard.interview_id.in_([i.id for i in interviews] or ["-"]))
        )
    ).all()
    deadlines = {
        (i.id, interviewer): i.ends_at + timedelta(hours=24)
        for i in interviews
        if i.status in ("completed", "scheduled") and i.ends_at and i.ends_at < ctx.now
        for interviewer in i.interviewers
    }
    expected = len(deadlines)
    on_time = sum(
        1
        for card in cards
        if (due := deadlines.get((card.interview_id, card.interviewer_id))) is not None
        and card.submitted_at <= due
    )
    no_shows = sum(1 for i in interviews if i.status == "no_show")
    return {
        "interviews": len(interviews),
        "scorecards_submitted": len(cards),
        "scorecards_expected": expected,
        "scorecards_on_time_rate": round(on_time / expected, 4) if expected else None,
        "no_show_rate": round(no_shows / len(interviews), 4) if interviews else None,
        "from": s,
        "to": e,
        "data_as_of": ctx.now,
    }


async def offers_report(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, job_id)
    s, e = _window(start, end, ctx.now)
    rows = (
        await ctx.session.scalars(
            select(Offer).where(
                Offer.job_id.in_([j.id for j in jobs] or ["-"]),
                Offer.created_at >= s,
                Offer.created_at <= e,
            )
        )
    ).all()
    sent = [o for o in rows if o.sent_at]
    accepted = [o for o in sent if o.status == "accepted"]
    response_hours = [
        (o.responded_at - o.sent_at).total_seconds() / 3600
        for o in sent
        if o.responded_at and o.sent_at
    ]
    reasons: dict[str, int] = defaultdict(int)
    for o in sent:
        if o.status == "declined":
            reasons[o.decline_reason_code or "unspecified"] += 1
    return {
        "sent": len(sent),
        "accepted": len(accepted),
        "acceptance_rate": round(len(accepted) / len(sent), 4) if sent else None,
        "median_response_hours": round(statistics.median(response_hours), 1)
        if response_hours
        else None,
        "decline_reasons": dict(reasons),
        "from": s,
        "to": e,
        "data_as_of": ctx.now,
    }


async def jobs_report(ctx: Ctx, start: datetime | None, end: datetime | None) -> dict[str, Any]:
    jobs = await scope_jobs(ctx, None)
    s, e = _window(start, end, ctx.now)
    apps = await _apps(ctx, jobs, s, e)
    reached = await reached_categories(ctx, apps)
    by_job: dict[str, list[Application]] = defaultdict(list)
    for app in apps:
        by_job[app.job_id].append(app)
    rows: list[dict[str, Any]] = []
    for job in jobs:
        items = by_job.get(job.id, [])
        if not items and job.status not in ACTIVE_JOB_STATUSES:
            continue
        reviews = [
            (a.first_reviewed_at - a.applied_at).total_seconds() / 3600
            for a in items
            if a.first_reviewed_at
        ]
        rows.append(
            {
                "job_id": job.id,
                "title": job.title,
                "title_en": job.title_en,
                "status": job.status,
                "applications": len(items),
                "awaiting_review": sum(1 for a in items if a.needs_review and a.status == "active"),
                "interviewing": sum(1 for a in items if "interview" in reached[a.id]),
                "offers": sum(1 for a in items if "offer" in reached[a.id]),
                "hires": sum(1 for a in items if "hired" in reached[a.id]),
                "first_review_median_hours": round(statistics.median(reviews), 1)
                if reviews
                else None,
                "days_open": (ctx.now - job.published_at).days if job.published_at else None,
            }
        )
    rows.sort(key=lambda r: (-r["applications"], r["title"]))
    return {"items": rows, "from": s, "to": e, "data_as_of": ctx.now}


async def pipeline_report(
    ctx: Ctx, job_id: str | None, start: datetime | None, end: datetime | None
) -> dict[str, Any]:
    f = await funnel(ctx, job_id, start, end)
    t = await time_to_hire(ctx, job_id, start, end)
    src = await sources(ctx, job_id, start, end)
    return {
        "funnel": [
            {
                "stage_category": x["stage_category"],
                "count": x["count"],
                "conversion": x["conversion"],
            }
            for x in f["funnel"]
        ],
        "median_days_in_stage": t["median_days_in_stage"],
        "sources": [
            {
                "channel": x["channel"],
                "applies": x["applies"],
                "interviews": x["interviews"],
                "hires": x["hires"],
            }
            for x in src["sources"]
        ],
        "time_to_hire_median_days": t["time_to_hire_median_days"],
        "data_as_of": ctx.now,
    }
