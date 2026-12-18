from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, ToolAnnotations
from pydantic import Field, ValidationError
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import select
from starlette.applications import Starlette

from kadr_api.api.common import parse_offset, total_of
from kadr_api.context import Ctx, tenant_ctx
from kadr_api.domain import money
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError
from kadr_api.mcp.holding import hold, nobody_asked
from kadr_api.mcp.once import HEADER, Once
from kadr_api.mcp.rows import Rows, RowsFrom
from kadr_api.models import (
    ActionDraft,
    Activity,
    Application,
    Candidate,
    Interview,
    Job,
    Scorecard,
    Stage,
)
from kadr_api.schemas.jobs import ChannelChoice, JobCreate, JobPatch
from kadr_api.security import Principal, principal_from_claims, verify
from kadr_api.services import applications as app_service
from kadr_api.services import (
    authz,
    collab,
    drafting,
    interviews,
    jobs,
    offers,
    publishing,
    reports,
    screening,
    views,
)
from kadr_api.services.applications import display_name, is_anonymous
from kadr_api.services.org import found_in
from kadr_common.ids import new_id

INSTRUCTIONS = (
    "Kadr is the ATS of Resana. Tools never return a candidate's phone, email, address or résumé file. "
    "Everything a person does on Kadr's pages has a tool. Critical tools (hiring, rejecting, sending or withdrawing an offer, "
    "approvals, deletions, roles and settings) change nothing: they return requires_human with a page where a person confirms. "
    "Never confirm criteria, scorecards or votes that the person did not state. "
    "Ids come from the lookup tools: get_job gives stage ids and the hiring team, list_members gives interviewer ids, "
    "list_rejection_reasons gives reason codes, get_org_structure gives departments and locations."
)

TOOL_SCOPES: dict[str, str] = {
    "search_records": "kadr.jobs:read",
    "list_jobs": "kadr.jobs:read",
    "create_job": "kadr.jobs:write",
    "update_job": "kadr.jobs:write",
    "publish_job": "kadr.publications:write",
    "list_candidates": "kadr.applications:read",
    "get_application": "kadr.applications:read",
    "move_candidate": "kadr.applications:write",
    "add_note": "kadr.applications:write",
    "propose_rejection": "kadr.applications:write",
    "reject_candidate": "kadr.applications:write",
    "send_offer": "kadr.offers:write",
    "schedule_interview": "kadr.interviews:write",
    "get_pipeline_report": "kadr.reports:read",
    "get_job": "kadr.jobs:read",
    "list_job_templates": "kadr.jobs:read",
    "get_org_structure": "kadr.jobs:read",
    "list_members": "kadr.jobs:read",
    "list_rejection_reasons": "kadr.applications:read",
    "list_review_queue": "kadr.applications:read",
    "list_my_tasks": "kadr.applications:read",
    "get_next_steps": "kadr.applications:read",
    "list_interviews": "kadr.interviews:read",
    "find_interview_slots": "kadr.interviews:read",
    "get_debrief": "kadr.interviews:read",
    "list_offers": "kadr.offers:read",
    "get_jobs_overview": "kadr.reports:read",
    "get_source_report": "kadr.reports:read",
    "get_team_activity": "kadr.reports:read",
    "get_offer_report": "kadr.reports:read",
    "duplicate_job": "kadr.jobs:write",
    "pause_job": "kadr.jobs:write",
    "resume_job": "kadr.jobs:write",
    "close_job": "kadr.jobs:write",
    "transfer_application": "kadr.applications:write",
    "draft_offer": "kadr.offers:write",
    "submit_offer": "kadr.offers:write",
    "cancel_interview": "kadr.interviews:write",
    "list_open_roles": "kadr.jobs:read",
    "import_candidate": "kadr.applications:write",
    "import_applicants": "kadr.applications:write",
    "list_automations": "kadr.jobs:read",
    "try_automation": "kadr.jobs:write",
    "find_earlier_applicants": "kadr.applications:write",
    "create_automation": "kadr.jobs:write",
    "get_application_fields": "kadr.applications:read",
    "run_report": "kadr.reports:read",
}

TOOL_CLASSES: dict[str, str] = {
    "search_records": "read",
    "list_jobs": "read",
    "create_job": "write",
    "update_job": "write",
    "publish_job": "outward",
    "list_candidates": "read",
    "get_application": "read",
    "move_candidate": "write",
    "add_note": "write",
    "propose_rejection": "write",
    "reject_candidate": "critical",
    "send_offer": "critical",
    "schedule_interview": "outward",
    "get_pipeline_report": "read",
    "get_job": "read",
    "list_job_templates": "read",
    "get_org_structure": "read",
    "list_members": "read",
    "list_rejection_reasons": "read",
    "list_review_queue": "read",
    "list_my_tasks": "read",
    "get_next_steps": "read",
    "list_interviews": "read",
    "find_interview_slots": "read",
    "get_debrief": "read",
    "list_offers": "read",
    "get_jobs_overview": "read",
    "get_source_report": "read",
    "get_team_activity": "read",
    "get_offer_report": "read",
    "duplicate_job": "write",
    "pause_job": "write",
    "resume_job": "outward",
    "close_job": "outward",
    "transfer_application": "write",
    "draft_offer": "write",
    "submit_offer": "write",
    "cancel_interview": "outward",
    "list_open_roles": "read",
    "import_candidate": "write",
    "import_applicants": "write",
    "list_automations": "read",
    "try_automation": "read",
    "find_earlier_applicants": "write",
    "create_automation": "write",
    "get_application_fields": "read",
    "run_report": "read",
}


class _State:
    app: Any = None


state = _State()


async def _caller(headers: Mapping[str, str], request: Any) -> str | None:
    auth = headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        claims = await verify(auth.split(" ", 1)[1])
        return f"{_org_for(headers, request, claims)}|{claims['sub']}"
    except ProblemError, KeyError:
        return None


class Server(MCPServer[Any]):
    once = Once()

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> Any:
        async def run() -> Any:
            result = await super(Server, self).call_tool(name, arguments, context)
            if isinstance(result, CallToolResult):
                problem = (result.structured_content or {}).get("error")
                if isinstance(problem, dict) and isinstance(problem.get("type"), str):
                    return result.model_copy(update={"is_error": True})
            return result

        kind = TOOL_CLASSES.get(name)
        request = context.request_context.request if context is not None else None
        headers = getattr(request, "headers", None) or {}
        who = await _caller(headers, request)
        if who is None or kind is None:
            return await run()
        tool = self._tool_manager.get_tool(name)
        return await self.once(
            state.app.state.calls,
            run,
            who=who,
            tool=name,
            arguments=arguments,
            key=headers.get(HEADER) if kind != "read" else None,
            output=tool.output_schema if tool is not None else None,
            approved=kind in ("outward", "critical"),
        )


server = Server("kadr", title="Kadr ATS", instructions=INSTRUCTIONS, version="0.1.0")


def _error(exc: ProblemError) -> dict[str, Any]:
    return {
        "error": {
            "type": f"https://kadr.resana.ai/problems/{exc.slug}",
            "detail": exc.detail,
            **{k: v for k, v in exc.extra.items() if k != "retry_after"},
        }
    }


def _org_for(headers: Any, request: Any, claims: dict[str, Any]) -> str:
    query = getattr(request, "query_params", {}) or {}
    org = headers.get("x-resana-org") or query.get("org") or claims.get("org_id")
    if org:
        return str(org)
    orgs = [str(o) for o in claims.get("orgs") or []]
    if len(orgs) == 1:
        return orgs[0]
    raise ProblemError(
        400,
        "org-required",
        "this account belongs to several organizations; add ?org=<org_id> to the MCP URL",
        orgs=orgs,
    )


@asynccontextmanager
async def _session(mcp_ctx: Context, tool: str) -> AsyncIterator[Ctx]:
    request = mcp_ctx.request_context.request
    headers = getattr(request, "headers", {}) or {}
    auth = headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise ProblemError(401, "unauthenticated", "MCP calls need a bearer token")
    token = auth.split(" ", 1)[1]
    claims = await verify(token)
    org = _org_for(headers, request, claims)
    principal: Principal = principal_from_claims(claims, token, org)
    app = state.app
    if principal.actor_type != "service":
        role, name = await app.state.membership(org, principal.sub)
        if role is None:
            raise ProblemError(403, "not-org-member")
        principal = principal.with_role(role, name)
    scope = TOOL_SCOPES[tool]
    if scope not in principal.scopes:
        raise ProblemError(403, "insufficient-scope", required_scope=scope)
    async with app.state.sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(None, session, org, app.state.platform, principal)
        ctx.audit(f"mcp.{tool}", org, {"class": TOOL_CLASSES[tool], "agent": principal.agent_id})
        yield ctx
    relay = getattr(app.state, "relay", None)
    if relay is not None:
        relay.wake()


def explained(exc: ProblemError | ValidationError) -> dict[str, Any]:
    if isinstance(exc, ProblemError):
        return _error(exc)
    return {
        "error": {
            "type": "https://kadr.resana.ai/problems/validation-error",
            "detail": "the arguments do not match the tool",
            "errors": [
                {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
                for e in exc.errors()
            ],
        }
    }


async def run_tool(
    mcp_ctx: Context, tool: str, fn: Callable[[Ctx], Awaitable[dict[str, Any]]]
) -> dict[str, Any]:
    try:
        async with _session(mcp_ctx, tool) as ctx:
            return await fn(ctx)
    except (ProblemError, ValidationError) as exc:
        return explained(exc)


@server.tool(
    name="search_records",
    description="Search jobs visible to this caller. Returns the total and links to open.",
)
async def search_records(
    ctx: Context,
    q: Annotated[str, Field(min_length=2, max_length=80)],
    limit: Annotated[int, Field(ge=1, le=20)] = 6,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        visible = await authz.visible_job_ids(c)
        stmt = select(Job).where(found_in(Job.search_compact, q))
        if visible is not None:
            stmt = stmt.where(Job.id.in_(visible))
        total = await total_of(c.session, stmt)
        rows = await c.session.scalars(
            stmt.order_by(Job.updated_at.desc(), Job.id.desc()).limit(limit)
        )
        base = c.settings.public_base_url.rstrip("/")
        return {
            "total": total,
            "items": [
                {
                    "id": row.id,
                    "kind": "job",
                    "title": row.title,
                    "note": row.city or "",
                    "url": f"{base}/jobs/{row.id}",
                }
                for row in rows
            ],
        }

    return await run_tool(ctx, "search_records", run)


JOB_FILTERS = ("open", "draft", "pending_approval", "paused", "closed", "filled", "all")


@server.tool(
    name="list_jobs",
    description=(
        "List visible jobs and channel stats. Defaults to open jobs only. "
        "Use status='draft' for saved drafts or status='all' to search across all stages. "
        "An empty page for one status does not rule out jobs in another."
    ),
)
async def list_jobs(
    ctx: Context,
    status: Annotated[
        str,
        Field(
            description="Job status, default open. Use draft for saved drafts.",
            json_schema_extra={"enum": list(JOB_FILTERS)},
        ),
    ] = "open",
    q: str | None = None,
    department_id: str | None = None,
    limit: int = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if status not in JOB_FILTERS:
            raise ProblemError(400, "validation-error", "invalid status")
        visible = await authz.visible_job_ids(c)
        stmt = select(Job)
        if visible is not None:
            stmt = stmt.where(Job.id.in_(visible or {"-"}))
        if status != "all":
            stmt = stmt.where(Job.status == status)
        if department_id:
            stmt = stmt.where(Job.department_id == department_id)
        if q:
            stmt = stmt.where(found_in(Job.search_compact, q))
        offset = parse_offset(cursor)
        total = await total_of(c.session, stmt)
        size = min(max(limit, 1), 50)
        rows = list(
            (
                await c.session.scalars(
                    stmt.order_by(Job.updated_at.desc(), Job.id.desc())
                    .offset(offset)
                    .limit(size + 1)
                )
            ).all()
        )
        items = await views.job_list_items(c, rows[:size])
        return {
            "items": [
                {
                    "job_id": i.id,
                    "title": i.title,
                    "status": i.status,
                    "department": i.department,
                    "location": i.location or i.city,
                    "headcount": i.headcount,
                    "hired_count": i.hired_count,
                    "counts": {
                        "total": i.counts.total,
                        "new": i.counts.new,
                        "needs_review": i.counts.needs_review,
                    },
                    "channels": [
                        {
                            "channel": ch.channel,
                            "mode": ch.mode,
                            "status": ch.status,
                            "applies": ch.applies,
                        }
                        for ch in i.channels
                    ],
                    "updated_at": i.updated_at.isoformat(),
                }
                for i in items
            ],
            "total": total,
            "next_cursor": str(offset + size) if len(rows) > size else None,
        }

    return await run_tool(ctx, "list_jobs", run)


LeastToman = Annotated[
    money.Toman | None,
    Field(description="Lowest pay in whole toman: 25 million toman is 25000000."),
]
MostToman = Annotated[
    money.Toman | None,
    Field(description="Highest pay in whole toman: 35 million toman is 35000000."),
]


def check_pay(c: Ctx, low: int | None, high: int | None, kind: str = "month") -> None:
    try:
        money.ensure_range(low, high, kind, c.settings.pay_limits_toman)
    except money.ImplausiblePayError as exc:
        raise ProblemError(422, "validation-error", str(exc)) from exc


def in_rials(toman: int | None, rials: int | None, currency: str = "IRR") -> int | None:
    if toman is not None and (rials is not None or currency != "IRR"):
        raise ProblemError(422, "validation-error", "Send the toman amount alone.")
    return rials if toman is None else toman * money.RIALS


def salary_range(
    c: Ctx, low: int | None, high: int | None, currency: str, kind: str | None = "month"
) -> dict[str, Any] | None:
    if low is None and high is None:
        return None
    if currency == "IRR" and kind:
        check_pay(
            c,
            None if low is None else low // money.RIALS,
            None if high is None else high // money.RIALS,
            kind,
        )
    return {
        "min": None if low is None else {"amount": low, "currency": currency},
        "max": None if high is None else {"amount": high, "currency": currency},
    }


@server.tool(
    name="create_job",
    description=(
        "Create a draft job (never publishes). One call is enough: title, city, salary_min_toman "
        "and salary_max_toman, and in raw_text everything else the person said about the work and the "
        "criteria. The draft is saved at once with these words; the ad text and suggested criteria "
        "are then prepared in the background and get_job shows them. "
        "The salary is per month in whole toman (25 million toman is 25000000). The answer "
        "repeats it in words; tell the person those words. "
        "remote_type: onsite | hybrid | remote; "
        "employment_type: full_time | part_time | contract | internship; languages: fa and/or en. "
        "Publishing needs a city (or location_id)."
    ),
)
async def create_job(
    ctx: Context,
    title: str,
    raw_text: str | None = None,
    template_id: str | None = None,
    department_id: str | None = None,
    location_id: str | None = None,
    remote_type: str = "onsite",
    employment_type: str = "full_time",
    headcount: int = 1,
    languages: list[str] | None = None,
    city: str | None = None,
    salary_min_toman: LeastToman = None,
    salary_max_toman: MostToman = None,
    salary_min: SkipJsonSchema[int | None] = None,
    salary_max: SkipJsonSchema[int | None] = None,
    salary_currency: SkipJsonSchema[str] = "IRR",
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        body = JobCreate.model_validate(
            {
                "title": title,
                "salary": salary_range(
                    c,
                    in_rials(salary_min_toman, salary_min, salary_currency),
                    in_rials(salary_max_toman, salary_max, salary_currency),
                    salary_currency,
                ),
                "city": city,
                "raw_text": raw_text,
                "template_id": template_id,
                "department_id": department_id,
                "location_id": location_id,
                "remote_type": remote_type,
                "employment_type": employment_type,
                "headcount": headcount,
                "languages": languages or ["fa"],
            }
        )
        job = await jobs.create_job(c, body)
        out = await views.job_out(c, job)
        return {
            "job_id": job.id,
            "status": job.status,
            "salary_in_words": views.salary_words(job),
            "saved": drafting.said(job) or "The job is saved as a draft.",
            "draft": drafting.state_of(job),
            "inclusive_flags": [
                {"span": f.span, "category": f.category, "suggestion": f.suggestion}
                for f in out.inclusive_flags
            ],
            "suggested_criteria": [
                {"text": cr.text, "kind": cr.kind} for cr in out.criteria if cr.suggested
            ],
            "edit_url": f"{c.settings.public_base_url}/jobs/{job.id}/edit",
        }

    return await run_tool(ctx, "create_job", run)


@server.tool(
    name="update_job",
    description=(
        "Change a job's title, city, monthly salary, criteria, work mode, employment type or ad "
        "text (write). Fields left out stay as they are. must_have and nice_to_have replace the "
        "job's whole list of criteria, so give both; a person or confirm_job_criteria confirms "
        "them again. The salary is in whole toman (25 million toman is 25000000); a side left out "
        "stays as it is, and the answer repeats the salary in words. Use it to fix what publish_job reports: a missing location, or "
        "inclusive-language flags (rewrite the flagged words, e.g. drop age or gender wording)."
    ),
)
async def update_job(
    ctx: Context,
    job_id: str,
    title: str | None = None,
    city: str | None = None,
    remote_type: str | None = None,
    employment_type: str | None = None,
    description_fa: str | None = None,
    description_en: str | None = None,
    salary_min_toman: LeastToman = None,
    salary_max_toman: MostToman = None,
    salary_min: SkipJsonSchema[int | None] = None,
    salary_max: SkipJsonSchema[int | None] = None,
    salary_currency: SkipJsonSchema[str] = "IRR",
    must_have: list[str] | None = None,
    nice_to_have: list[str] | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        low = in_rials(salary_min_toman, salary_min, salary_currency)
        high = in_rials(salary_max_toman, salary_max, salary_currency)
        if (low is None) != (high is None) and job.salary_currency == salary_currency:
            low = job.salary_min if low is None else low
            high = job.salary_max if high is None else high
        salary = salary_range(c, low, high, salary_currency, money.KINDS.get(job.salary_period))
        if salary is not None:
            salary |= {"period": job.salary_period, "visible": job.salary_visible}
        criteria = None
        if (must_have is None) != (nice_to_have is None):
            raise ProblemError(
                422,
                "validation-error",
                "Send both must_have and nice_to_have. Use an empty list to clear a group.",
            )
        if must_have is not None or nice_to_have is not None:
            criteria = [
                *({"text": text, "kind": "must"} for text in must_have or []),
                *({"text": text, "kind": "nice"} for text in nice_to_have or []),
            ]
        given = {
            "salary": salary,
            "criteria": criteria,
            "title": title,
            "city": city,
            "remote_type": remote_type,
            "employment_type": employment_type,
            "description_fa": description_fa,
            "description_en": description_en,
        }
        patch = JobPatch.model_validate({k: v for k, v in given.items() if v is not None})
        job = await jobs.patch_job(c, job, patch, f'"{job.version}"')
        return {
            "job_id": job.id,
            "status": job.status,
            "version": job.version,
            "salary_in_words": views.salary_words(job),
        }

    return await run_tool(ctx, "update_job", run)


@server.tool(
    name="publish_job",
    description=(
        "Publish a job (outward: waits for a person's approval). channels is a list of objects, "
        '[{"channel": "careers"}] is the company\'s own careers page '
        "(صفحه‌ی فرصت‌های شغلی شرکت); "
        '[{"channel": "resana"}] is the public Resana job board (بازار کار رسانا). '
        "Publish only to the channels the person asked for."
    ),
)
async def publish_job(
    ctx: Context, job_id: str, channels: list[dict[str, Any]], scheduled_at: datetime | None = None
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        created = await publishing.publish(
            c, job, [ChannelChoice.model_validate(ch) for ch in channels], scheduled_at=scheduled_at
        )
        return {
            "salary_in_words": views.salary_words(job) if job.salary_visible else None,
            "publications": [
                {
                    "publication_id": p.id,
                    "channel": p.channel,
                    "mode": p.mode,
                    "status": p.status,
                    "tracking_url": publishing.tracking_url(c, p.tracking_code),
                }
                for p in created
            ],
        }

    return await run_tool(ctx, "publish_job", run)


@server.tool(
    name="list_candidates",
    description="Applications of a job with stage and screening summary; no contact details.",
)
async def list_candidates(
    ctx: Context,
    job_id: str,
    stage_id: str | None = None,
    stage_category: str | None = None,
    band: str | None = None,
    needs_review: bool | None = None,
    limit: int = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        stmt = (
            select(Application, Stage, Candidate)
            .join(Stage, Stage.id == Application.stage_id)
            .join(Candidate, Candidate.id == Application.candidate_id)
            .where(
                Application.job_id == job.id,
                authz.application_scope(c),
                Candidate.deleted_at.is_(None),
            )
        )
        if stage_id:
            stmt = stmt.where(Application.stage_id == stage_id)
        if stage_category:
            stmt = stmt.where(Stage.category == stage_category)
        if band:
            stmt = stmt.where(Application.band == band)
        if needs_review is not None:
            stmt = stmt.where(Application.needs_review.is_(needs_review))
        offset, size = int(cursor or 0), min(max(limit, 1), 50)
        rows = (
            await c.session.execute(
                stmt.order_by(Application.applied_at, Application.id).offset(offset).limit(size + 1)
            )
        ).all()
        items = []
        results = await screening.for_applications(c, [app.id for app, _, _ in rows[:size]])
        for app, stage, cand in rows[:size]:
            anon = await is_anonymous(c, app, stage)
            result = results.get(app.id)
            evidence = []
            if result:
                for crit in screening.shown_criteria(result, cand, anon)[:3]:
                    quote = (
                        (crit.get("evidence") or [{}])[0].get("quote")
                        if crit.get("evidence")
                        else None
                    )
                    evidence.append(
                        {
                            "criterion": crit.get("text"),
                            "verdict": crit.get("verdict"),
                            "quote": quote,
                        }
                    )
            items.append(
                {
                    "application_id": app.id,
                    "display_name": display_name(app, cand, anon),
                    "stage": {"id": stage.id, "name": stage.name, "category": stage.category},
                    "band": app.band,
                    "top_evidence": evidence,
                    "knockout_flags": app.knockout_flags,
                    "source": {"type": app.source_type, "channel": app.source_channel},
                    "days_in_stage": (c.now - app.stage_entered_at).days,
                    "applied_at": app.applied_at.isoformat(),
                }
            )
        return {"items": items, "next_cursor": str(offset + size) if len(rows) > size else None}

    return await run_tool(ctx, "list_candidates", run)


@server.tool(
    name="get_application",
    description="One application: stage, screening with evidence, scorecard summary and a short timeline.",
)
async def get_application(
    ctx: Context,
    application_id: str,
    include: list[str] | None = None,
    rows_from: RowsFrom = 1,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, access = await authz.load_application(c, application_id)
        parts = set(include or ["screening", "scorecards", "timeline"])
        stage = await c.session.get(Stage, app.stage_id)
        anon = await is_anonymous(c, app, stage)
        cand = None if anon else await c.session.get(Candidate, app.candidate_id)
        out: dict[str, Any] = {
            "application_id": app.id,
            "job": {"id": job.id, "title": job.title},
            "stage": {"id": stage.id, "name": stage.name, "category": stage.category}
            if stage
            else None,
            "status": app.status,
            "display_name": display_name(app, cand, anon),
        }
        if "screening" in parts:
            result = await screening.current_result(c, app.id)
            out["screening"] = {
                "status": app.screening_status,
                "band": app.band,
                "criteria": [
                    {
                        "text": x.get("text"),
                        "verdict": x.get("verdict"),
                        "evidence": x.get("evidence", []),
                    }
                    for x in (result.criteria if result else [])
                ],
            }
        if "scorecards" in parts and access.allows(Action.APPLICATION_MOVE):
            ints = (
                await c.session.scalars(select(Interview).where(Interview.application_id == app.id))
            ).all()
            cards = (
                await c.session.scalars(select(Scorecard).where(Scorecard.application_id == app.id))
            ).all()
            expected = sum(len(i.interviewers) for i in ints if i.status != "cancelled")
            recs = {
                k: sum(1 for s in cards if s.recommendation == k)
                for k in ("strong_yes", "yes", "no", "strong_no")
            }
            out["scorecards_summary"] = {
                "submitted": len(cards),
                "pending": max(expected - len(cards), 0),
                "recommendations": recs,
            }
            out["interviews"] = [
                {
                    "kind": i.kind,
                    "starts_at": i.starts_at.isoformat() if i.starts_at else None,
                    "status": i.status,
                }
                for i in ints
            ]
        if "timeline" in parts:
            acts = (
                await c.session.scalars(
                    select(Activity)
                    .where(Activity.application_id == app.id)
                    .order_by(Activity.at.desc())
                )
            ).all()
            rows = Rows(rows_from, 20)
            shown = rows.cut("timeline", list(acts))
            out["timeline"] = [{"kind": a.kind, "at": a.at.isoformat()} for a in shown]
            out |= rows.told()
        return out

    return await run_tool(ctx, "get_application", run)


@server.tool(
    name="move_candidate",
    description=(
        "Move an application to another stage (not rejected/hired). Messages of stage rules become "
        "drafts. When the applicant sees the new step in Resana, the person confirms it first."
    ),
)
async def move_candidate(
    ctx: Context, application_id: str, to_stage_id: str, note: str | None = None
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        if await app_service.tells_applicant(c, app, job, to_stage_id):
            await authz.ensure_job(c, job, Action.APPLICATION_MOVE, app)
            body = {"to_stage_id": to_stage_id, "note": note}
            return hold(
                c,
                "move_candidate",
                ("POST", f"/applications/{app.id}/move"),
                {"application_id": app.id, **{k: v for k, v in body.items() if v}},
                body=body,
                page=f"/applications/{app.id}",
            )
        result = await app_service.move(c, app, job, to_stage_id, note)
        return {**result, "undo_until": result["undo_until"].isoformat()}

    return await run_tool(ctx, "move_candidate", run)


@server.tool(
    name="add_note", description="Add a note to an application (labelled as written by an agent)."
)
async def add_note(
    ctx: Context,
    application_id: str,
    body: str,
    visibility: str = "team",
    mentions: list[str] | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        note, _ = await collab.add_note(
            c,
            app,
            job,
            body=body[:5000],
            mentions=mentions or [],
            visibility=visibility if visibility in ("team", "private") else "team",
        )
        return {
            "note_id": note.id,
            "created_at": c.now.isoformat(),
            "author": {
                "type": c.principal.actor_type,
                "id": c.principal.agent_id or c.principal.sub,
            },
        }

    return await run_tool(ctx, "add_note", run)


SENSITIVE_WORDS = (
    "جنسیت",
    "سن",
    "تأهل",
    "تاهل",
    "مذهب",
    "قومیت",
    "gender",
    "age",
    "married",
    "religion",
    "pregnan",
    "ethnic",
)


@server.tool(
    name="propose_rejection",
    description="Queue a rejection proposal with reason and evidence for human review. Changes nothing else.",
)
async def propose_rejection(
    ctx: Context,
    application_id: str,
    reason_code: str,
    rationale: str,
    message_template_id: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if any(w in rationale.lower() for w in SENSITIVE_WORDS):
            raise ProblemError(
                422,
                "validation-error",
                "a rationale based on a sensitive attribute is not accepted",
            )
        app, job, _ = await authz.load_application(c, application_id)
        if app.status != "active":
            raise ProblemError(409, "invalid-stage-transition", "the application is closed")
        draft = await app_service.draft_rejection(
            c, app, job, reason_code, rationale=rationale, kind="propose_reject"
        )
        draft.payload = {**draft.payload, "template_id": message_template_id}
        return {
            "proposal_id": draft.id,
            "status": "queued_for_review",
            "review_url": f"{c.settings.public_base_url}/jobs/{job.id}/review",
        }

    return await run_tool(ctx, "propose_rejection", run)


@server.tool(
    name="reject_candidate",
    description="Critical: never executes for an agent. Returns requires_human and a draft a person confirms in kadr-web.",
)
async def reject_candidate(
    ctx: Context,
    application_id: str,
    reason_code: str,
    message_template_id: str | None = None,
    send_at: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        if app.status not in ("active",):
            raise ProblemError(409, "invalid-stage-transition", "the application is closed")
        draft = await app_service.draft_rejection(c, app, job, reason_code, rationale="")
        draft.payload = {
            **draft.payload,
            "template_id": message_template_id,
            "send_at": send_at.isoformat() if send_at else None,
        }
        return {
            "status": "requires_human",
            "draft_id": draft.id,
            "confirm_url": f"{c.settings.public_base_url}/approvals?focus={draft.id}",
        }

    return await run_tool(ctx, "reject_candidate", run)


@server.tool(
    name="send_offer",
    description="Critical: never executes for an agent. Returns requires_human and a draft for a person.",
)
async def send_offer(
    ctx: Context,
    offer_id: str,
    channels: Annotated[list[Literal["email", "sms"]], Field(min_length=1)],
    expires_at: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:

        offer, app, job = await offers.load(c, offer_id)
        await authz.ensure_job(c, job, Action.APPLICATION_MOVE, app)
        if offer.status != "approved" or offer.approved_version != offer.version:
            raise ProblemError(409, "offer-not-approved")
        draft = ActionDraft(
            id=new_id("drf"),
            tenant_id=c.tenant,
            kind="send_offer",
            subject_id=offer.id,
            job_id=job.id,
            payload={
                "channels": channels,
                "expires_at": expires_at.isoformat() if expires_at else None,
            },
            requested_by_type=c.principal.actor_type,
            requested_by_id=c.principal.agent_id or c.principal.sub,
            status="pending",
            expires_at=c.now + timedelta(days=7),
        )
        c.session.add(draft)
        c.notify(
            [offer.created_by],
            "draft_waiting",
            notice("agent_offer_waiting", job=job_name(job)),
            link=f"/approvals?focus={draft.id}",
        )
        return {
            "status": "requires_human",
            "draft_id": draft.id,
            "confirm_url": f"{c.settings.public_base_url}/approvals?focus={draft.id}",
        }

    return await run_tool(ctx, "send_offer", run)


@server.tool(
    name="schedule_interview",
    description="Create an interview and send the candidate a link to pick a time (outward).",
)
async def schedule_interview(
    ctx: Context,
    application_id: str,
    kind: str,
    interviewer_ids: list[str],
    duration_min: int,
    window: dict[str, datetime] | None = None,
    slots_count: int = 3,
    location_id: str | None = None,
    meeting_url: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        if nobody_asked(c):
            await authz.ensure_job(c, job, Action.APPLICATION_MOVE, app)
            body = {
                "application_id": app.id,
                "kind": kind,
                "interviewer_ids": interviewer_ids,
                "duration_min": duration_min,
                "window_from": (window or {}).get("from"),
                "window_to": (window or {}).get("to"),
                "slots_count": slots_count,
                "location_id": location_id,
                "meeting_url": meeting_url,
            }
            return hold(
                c,
                "schedule_interview",
                ("POST", "/interviews"),
                {k: v for k, v in body.items() if v},
                body=body,
                page=f"/applications/{app.id}",
            )
        interview, link = await interviews.create_interview(
            c,
            app,
            job,
            kind=kind,
            interviewer_ids=interviewer_ids,
            duration_min=duration_min,
            window_from=(window or {}).get("from"),
            window_to=(window or {}).get("to"),
            slots_count=slots_count,
            location_id=location_id,
            meeting_url=meeting_url,
        )
        return {
            "interview_id": interview.id,
            "status": interview.status,
            "slots": [{"start": s["start"], "end": s["end"]} for s in link.slots],
            "link_expires_at": link.expires_at.isoformat(),
        }

    return await run_tool(ctx, "schedule_interview", run)


@server.tool(
    name="get_pipeline_report",
    description="Funnel, stage durations and channel yield; aggregate only, no personal or fairness data.",
)
async def get_pipeline_report(
    ctx: Context,
    job_id: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        data = await reports.pipeline_report(c, job_id, start, end)
        return {**data, "data_as_of": data["data_as_of"].isoformat()}

    return await run_tool(ctx, "get_pipeline_report", run)


def hints(kind: str) -> ToolAnnotations:
    return ToolAnnotations(
        read_only_hint=kind == "read",
        destructive_hint=kind == "critical",
        open_world_hint=kind == "outward",
    )


def build_mcp_app(fastapi_app: Any) -> Starlette:
    state.app = fastapi_app
    for tool in server._tool_manager.list_tools():
        tool.annotations = hints(TOOL_CLASSES[tool.name])
    return server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
