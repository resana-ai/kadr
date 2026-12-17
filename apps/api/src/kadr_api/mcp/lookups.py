from datetime import datetime
from typing import Annotated, Any

from mcp.server.mcpserver import Context
from pydantic import Field
from pydantic_core import to_jsonable_python
from sqlalchemy import select

from kadr_api.api.common import total_of
from kadr_api.context import Ctx
from kadr_api.errors import ProblemError
from kadr_api.mcp.rows import Rows, RowsFrom
from kadr_api.mcp.server import run_tool, server
from kadr_api.models import (
    Application,
    Candidate,
    Department,
    Job,
    JobTemplate,
    Location,
    Offer,
    RejectionReason,
    Scorecard,
    Stage,
)
from kadr_api.services import (
    advice,
    authz,
    drafting,
    inbox,
    interviews,
    offers,
    reports,
    screening,
    views,
)
from kadr_api.services import applications as app_service
from kadr_api.services.applications import display_name, is_anonymous
from kadr_api.services.org import members_by_id

TEXT_LIMIT = 6000
OFFER_STATUSES = (
    "draft",
    "pending_approval",
    "approved",
    "sent",
    "accepted",
    "declined",
    "withdrawn",
    "expired",
)


def plain(value: Any) -> Any:
    return to_jsonable_python(value)


async def _shown_name(c: Ctx, app: Application) -> str:
    stage = await c.session.get(Stage, app.stage_id)
    anon = await is_anonymous(c, app, stage)
    candidate = None if anon else await c.session.get(Candidate, app.candidate_id)
    return display_name(app, candidate, anon)


@server.tool(
    name="get_job",
    description=(
        "One job in full: the ad text, the screening criteria, the pipeline stages with their "
        "ids (move_candidate needs a stage id), the hiring team with user ids "
        "(schedule_interview needs interviewer ids) and where the ad is published."
    ),
)
async def get_job(ctx: Context, job_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        out = await views.job_out(c, job)
        stages = await app_service.stages_of(c, job)
        counts = await app_service.stage_counts(c, job.id)
        return {
            "job_id": job.id,
            "title": out.title,
            "title_en": out.title_en,
            "status": out.status,
            "department": out.department,
            "location": out.location or out.city,
            "remote_type": out.remote_type,
            "employment_type": out.employment_type,
            "salary_in_words": out.salary_in_words,
            "headcount": out.headcount,
            "hired_count": out.hired_count,
            "description_fa": out.description_fa[:TEXT_LIMIT],
            "description_en": (out.description_en or "")[:TEXT_LIMIT] or None,
            "criteria": [
                {"id": cr.id, "text": cr.text, "kind": cr.kind}
                for cr in out.criteria
                if not cr.suggested
            ],
            "suggested_criteria": [
                {"id": cr.id, "text": cr.text, "kind": cr.kind}
                for cr in out.criteria
                if cr.suggested
            ],
            "draft": drafting.state_of(job),
            "draft_note": drafting.said(job),
            "criteria_confirmed": out.criteria_confirmed_at is not None,
            "knockouts": [{"id": k.id, "question": k.question} for k in out.knockouts],
            "stages": [
                {
                    "stage_id": s.id,
                    "name": s.name,
                    "category": s.category,
                    "applications": counts.get(s.id, 0),
                }
                for s in stages
            ],
            "team": [
                {"user_id": t.user_id, "name": t.name, "role_in_job": t.role_in_job}
                for t in out.team
            ],
            "channels": [
                {"channel": ch.channel, "mode": ch.mode, "status": ch.status, "applies": ch.applies}
                for ch in out.channels
            ],
            "unresolved_flags": [
                {"span": f.span, "category": f.category, "suggestion": f.suggestion}
                for f in out.unresolved_flags
            ],
            "careers_url": out.careers_url,
            "closed_reason": out.closed_reason,
            "version": out.version,
        }

    return await run_tool(ctx, "get_job", run)


@server.tool(
    name="list_job_templates",
    description=(
        "The company's job templates: pass a template id to create_job to start from its ad "
        "text, criteria, pipeline and default hiring team."
    ),
)
async def list_job_templates(ctx: Context) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        rows = (await c.session.scalars(select(JobTemplate).order_by(JobTemplate.name))).all()
        return {
            "items": [
                {
                    "template_id": row.id,
                    "name": row.name,
                    "title": row.title,
                    "department_id": row.department_id,
                    "employment_type": row.employment_type,
                    "remote_type": row.remote_type,
                    "criteria": len(row.criteria or []),
                    "knockouts": len(row.knockouts or []),
                }
                for row in rows
            ]
        }

    return await run_tool(ctx, "list_job_templates", run)


@server.tool(
    name="get_org_structure",
    description=(
        "The departments and office locations a job can belong to, with the ids create_job and "
        "list_jobs take."
    ),
)
async def get_org_structure(ctx: Context) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        departments = (
            await c.session.scalars(
                select(Department).where(Department.active.is_(True)).order_by(Department.name)
            )
        ).all()
        locations = (
            await c.session.scalars(
                select(Location).where(Location.active.is_(True)).order_by(Location.name)
            )
        ).all()
        return {
            "departments": [
                {"department_id": d.id, "name": d.name, "parent_id": d.parent_id}
                for d in departments
            ],
            "locations": [{"location_id": x.id, "name": x.name, "city": x.city} for x in locations],
        }

    return await run_tool(ctx, "get_org_structure", run)


@server.tool(
    name="list_members",
    description=(
        "The people of the company in Kadr with their user ids and roles (owner, admin, "
        "recruiter, hiring_manager, interviewer, viewer). Use the ids as interviewer_ids or "
        "as mentions in a note."
    ),
)
async def list_members(ctx: Context, role: str | None = None) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        rows = await members_by_id(c)
        return {
            "items": sorted(
                (
                    {"user_id": m.user_id, "name": m.name, "role": m.role}
                    for m in rows.values()
                    if m.active and (role is None or m.role == role)
                ),
                key=lambda item: item["name"],
            )
        }

    return await run_tool(ctx, "list_members", run)


@server.tool(
    name="list_rejection_reasons",
    description=(
        "The company's rejection reasons. propose_rejection and reject_candidate take one of "
        "these codes; candidate_facing says whether the reason may be told to the candidate."
    ),
)
async def list_rejection_reasons(ctx: Context) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        rows = (
            await c.session.scalars(
                select(RejectionReason)
                .where(RejectionReason.active.is_(True))
                .order_by(RejectionReason.position)
            )
        ).all()
        return {
            "items": [
                {
                    "code": r.code,
                    "label_fa": r.label_fa,
                    "label_en": r.label_en,
                    "candidate_facing": r.candidate_facing,
                }
                for r in rows
            ]
        }

    return await run_tool(ctx, "list_rejection_reasons", run)


@server.tool(
    name="list_review_queue",
    description=(
        "Applications waiting for a person's first read, across the caller's jobs or for one "
        "job: how long each has waited, the screening band with its evidence, and any "
        "rejection proposal an agent queued. sort: oldest | newest | band. "
        "Use q for an application number or a visible candidate name. Hidden names never match."
    ),
)
async def list_review_queue(
    ctx: Context,
    job_id: str | None = None,
    sort: str = "oldest",
    limit: int = 20,
    rows_from: RowsFrom = 1,
    q: Annotated[str | None, Field(max_length=100)] = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if sort not in ("oldest", "newest", "band"):
            raise ProblemError(400, "validation-error", "sort is oldest, newest or band")
        if job_id:
            await authz.load_job(c, job_id)
        rows = Rows(rows_from, min(max(limit, 1), 50))
        waiting = await screening.review_queue(
            c, job_id=job_id, sort=sort, limit=rows.most, rows_from=rows.first, q=q
        )
        rows.record("items", waiting["items"], waiting["total"])
        return {
            "items": [
                {
                    "application_id": row["application_id"],
                    "job_id": row["job_id"],
                    "job_title": row["job_title"],
                    "display_name": row["display_name"],
                    "band": row["band"],
                    "waiting_hours": row["waiting_hours"],
                    "knockout_flags": len(row["knockout_flags"]),
                    "top_evidence": row["top_evidence"],
                    "source": row["source"],
                    "proposal": row["proposal"],
                }
                for row in waiting["items"]
            ],
            **rows.told(),
        }

    return await run_tool(ctx, "list_review_queue", run)


@server.tool(
    name="list_my_tasks",
    description=(
        "What is waiting for the person the agent works for: applications to review, "
        "scorecards they still owe, their next interviews, approvals and agent drafts waiting "
        "for them, and applications nobody touched for a week."
    ),
)
async def list_my_tasks(ctx: Context) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        tasks = await inbox.my_tasks(c)
        return dict(
            plain(
                {
                    "reviews_waiting": tasks["reviews_waiting"],
                    "scorecards_pending": tasks["scorecards_pending"],
                    "upcoming_interviews": tasks["upcoming_interviews"],
                    "upcoming_interviews_total": tasks["upcoming_interviews_total"],
                    "approvals_waiting": tasks["approvals_waiting"],
                    "drafts_waiting": tasks["drafts_waiting"],
                    "stale_applications": tasks["stale_applications"],
                    "human_review_requests": tasks["human_review_requests"],
                }
            )
        )

    return await run_tool(ctx, "list_my_tasks", run)


@server.tool(
    name="get_next_steps",
    description=(
        "Up to four things the person the agent works for could do next, found by fixed rules "
        "in their own jobs: each has its kind, the job, the person, the date or count behind it "
        "and the page that does it. Optionally for one job or one application."
    ),
)
async def get_next_steps(
    ctx: Context, job_id: str | None = None, application_id: str | None = None
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        found = await advice.next_steps(c, job_id=job_id, application_id=application_id)
        base = c.settings.public_base_url
        found["items"] = [
            {**{k: v for k, v in s.items() if k != "href"}, "url": f"{base}{s['href']}"}
            for s in found["items"]
        ]
        return dict(plain(found))

    return await run_tool(ctx, "get_next_steps", run)


@server.tool(
    name="list_interviews",
    description=(
        "Interviews in the caller's jobs: kind, status (proposed, scheduled, completed, "
        "cancelled, no_show), time, interviewers and how many scorecards are in. Filter by "
        "job, status or a time window; mine=true keeps the caller's own interviews."
    ),
)
async def list_interviews(
    ctx: Context,
    job_id: str | None = None,
    status: str | None = None,
    mine: bool = False,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 30,
    rows_from: RowsFrom = 1,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        rows = await interviews.list_interviews(
            c, mine=mine, job_id=job_id, status=status, start=start, end=end
        )
        view = Rows(rows_from, min(max(limit, 1), 100))
        rows = view.cut("items", list(rows))
        members = await members_by_id(c)
        cards: dict[str, int] = {}
        if rows:
            for interview_id in (
                await c.session.scalars(
                    select(Scorecard.interview_id).where(
                        Scorecard.interview_id.in_([r.id for r in rows])
                    )
                )
            ).all():
                cards[interview_id] = cards.get(interview_id, 0) + 1
        items = []
        for row in rows:
            app = await c.session.get(Application, row.application_id)
            job = await c.session.get(Job, row.job_id)
            items.append(
                {
                    "interview_id": row.id,
                    "application_id": row.application_id,
                    "job_id": row.job_id,
                    "job_title": job.title if job else "",
                    "display_name": await _shown_name(c, app) if app else "",
                    "kind": row.kind,
                    "status": row.status,
                    "starts_at": row.starts_at.isoformat() if row.starts_at else None,
                    "ends_at": row.ends_at.isoformat() if row.ends_at else None,
                    "duration_min": row.duration_min,
                    "interviewers": [
                        {"user_id": u, "name": members[u].name if u in members else u}
                        for u in row.interviewers
                    ],
                    "scorecards": {
                        "submitted": cards.get(row.id, 0),
                        "expected": len(row.interviewers),
                    },
                }
            )
        return {"items": items, **view.told()}

    return await run_tool(ctx, "list_interviews", run)


@server.tool(
    name="find_interview_slots",
    description=(
        "Times when every listed interviewer is free, from their calendars and the interviews "
        "already booked, inside working hours and outside holidays. Use it before "
        "schedule_interview to see whether a window is realistic."
    ),
)
async def find_interview_slots(
    ctx: Context,
    interviewer_ids: list[str],
    duration_min: int = 60,
    start: datetime | None = None,
    end: datetime | None = None,
    count: int = 5,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if not interviewer_ids or len(interviewer_ids) > 8:
            raise ProblemError(400, "validation-error", "give one to eight interviewer ids")
        if not 15 <= duration_min <= 180:
            raise ProblemError(400, "validation-error", "duration_min is 15 to 180")
        slots = await interviews.availability(
            c,
            interviewer_ids=interviewer_ids,
            duration_min=duration_min,
            start=start,
            end=end,
            count=min(max(count, 1), 5),
        )
        return {"items": plain(slots)}

    return await run_tool(ctx, "find_interview_slots", run)


@server.tool(
    name="get_debrief",
    description=(
        "The debrief of one application after its interviews: each interviewer's "
        "recommendation, the ratings per attribute, the team's votes and a short summary that "
        "cites the scorecards it rests on. For people who may move the candidate."
    ),
)
async def get_debrief(ctx: Context, application_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        data = await interviews.debrief(c, app, job, patience=15)
        return dict(
            plain(
                {
                    "application_id": app.id,
                    "job": {"id": job.id, "title": job.title},
                    "display_name": await _shown_name(c, app),
                    "interviews": [
                        {
                            "id": i["id"],
                            "kind": i["kind"],
                            "status": i["status"],
                            "starts_at": i["starts_at"],
                        }
                        for i in data["interviews"]
                    ],
                    "recommendations": data["recommendations"],
                    "matrix": [
                        {
                            "attribute": row["attribute"],
                            "ratings": [
                                {"interviewer": r["interviewer"], "rating": r["rating"]}
                                for r in row["ratings"]
                            ],
                        }
                        for row in data["matrix"]
                    ],
                    "votes": [{"name": v["name"], "vote": v["vote"]} for v in data["votes"]],
                    "scorecards": data["scorecards"],
                    "summary": data["summary"],
                    "summary_missing": None
                    if data["summary"]["available"] or not data["scorecards"]
                    else "The AI summary did not arrive in time; the rest is complete.",
                }
            )
        )

    return await run_tool(ctx, "get_debrief", run)


@server.tool(
    name="list_offers",
    description=(
        "Offers in the caller's jobs with their status (draft, pending_approval, approved, "
        "sent, accepted, declined, withdrawn, expired), start date and deadline. The amount "
        "appears only for people allowed to see it. ready_to_send marks the offers send_offer "
        "accepts. Use q to search job titles in Persian or English. Results exclude applications "
        "under anonymous review. Use rows_from to continue with the same filters."
    ),
)
async def list_offers(
    ctx: Context,
    status: str | None = None,
    job_id: str | None = None,
    limit: int = 20,
    rows_from: RowsFrom = 1,
    q: Annotated[str | None, Field(max_length=120)] = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if status is not None and status not in OFFER_STATUSES:
            raise ProblemError(400, "validation-error", "invalid status")
        if job_id:
            await authz.load_job(c, job_id)
        rows = Rows(rows_from, min(max(limit, 1), 50))
        if rows.first > 1_000_000_000:
            raise ProblemError(400, "validation-error", "invalid starting row")
        stmt = await offers.queue(c, statuses=[status] if status else [], job_id=job_id, q=q)
        total = await total_of(c.session, stmt.with_only_columns(Offer.id))
        page = list((await c.session.scalars(stmt.offset(rows.first - 1).limit(rows.most))).all())
        items = []
        for seen in await offers.views(c, page):
            approval = seen["approval"]
            items.append(
                {
                    "offer_id": seen["id"],
                    "application_id": seen["application_id"],
                    "job_id": seen["job_id"],
                    "job_title": seen["job_title"],
                    "display_name": seen["candidate_name"],
                    "status": seen["status"],
                    "salary": seen["salary"],
                    "salary_in_words": seen["salary_in_words"],
                    "amount_hidden": seen["amount_hidden"],
                    "start_date": seen["start_date"],
                    "employment_type": seen["employment_type"],
                    "expires_at": plain(seen["expires_at"]),
                    "sent_at": plain(seen["sent_at"]),
                    "responded_at": plain(seen["responded_at"]),
                    "approval": approval["status"] if approval else None,
                    "ready_to_send": seen["status"] == "approved"
                    and seen["approved_version"] == seen["version"],
                }
            )
        rows.record("items", items, total)
        return {"items": items, "total": total, **rows.told()}

    return await run_tool(ctx, "list_offers", run)


@server.tool(
    name="get_jobs_overview",
    description=(
        "A table of the caller's jobs over a period: applications, how many wait for review, "
        "how many reached interview, offer and hire, the median hours to a first review and "
        "the days each job has been open. The place to see which job needs attention."
    ),
)
async def get_jobs_overview(
    ctx: Context, start: datetime | None = None, end: datetime | None = None
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return dict(plain(await reports.jobs_report(c, start, end)))

    return await run_tool(ctx, "get_jobs_overview", run)


@server.tool(
    name="get_source_report",
    description=(
        "Where applicants come from: per channel the clicks, views, applications, interviews, "
        "hires, declared cost and cost per hire. Aggregate only."
    ),
)
async def get_source_report(
    ctx: Context,
    job_id: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return dict(plain(await reports.sources(c, job_id, start, end)))

    return await run_tool(ctx, "get_source_report", run)


@server.tool(
    name="get_team_activity",
    description=(
        "How the hiring team keeps up: interviews held, scorecards submitted against those "
        "expected, the share submitted within a day and the no-show rate. Aggregate only."
    ),
)
async def get_team_activity(
    ctx: Context,
    job_id: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return dict(plain(await reports.team_activity(c, job_id, start, end)))

    return await run_tool(ctx, "get_team_activity", run)


@server.tool(
    name="get_offer_report",
    description=(
        "How offers end: sent, accepted, the acceptance rate, the median hours to an answer "
        "and the reasons people gave for declining. Aggregate only, no amounts."
    ),
)
async def get_offer_report(
    ctx: Context,
    job_id: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return dict(plain(await reports.offers_report(c, job_id, start, end)))

    return await run_tool(ctx, "get_offer_report", run)
