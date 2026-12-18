import re
from datetime import date, datetime
from typing import Annotated, Any

from mcp.server.mcpserver import Context
from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from kadr_api.context import Ctx
from kadr_api.domain import money
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict
from kadr_api.mcp.holding import hold, nobody_asked
from kadr_api.mcp.server import check_pay, in_rials, run_tool, server
from kadr_api.models import Job, Stage
from kadr_api.schemas.common import Money
from kadr_api.services import applications as app_service
from kadr_api.services import authz, interviews, jobs, offers, views

CLOSE_REASONS = ("filled", "cancelled", "expired")
EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "internship")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MonthlyToman = Annotated[
    money.Toman | None,
    Field(description="Pay for one month in whole toman: 25 million toman is 25000000."),
]


@server.tool(
    name="duplicate_job",
    description=(
        "Copy a job into a new draft with the same ad text, criteria, pipeline and hiring "
        "team. Nothing is published; the copy starts with no applicants."
    ),
)
async def duplicate_job(ctx: Context, job_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        copy = await jobs.duplicate(c, job)
        return {
            "job_id": copy.id,
            "title": copy.title,
            "status": copy.status,
            "salary_in_words": views.salary_words(copy),
            "edit_url": f"{c.settings.public_base_url}/jobs/{copy.id}/edit",
        }

    return await run_tool(ctx, "duplicate_job", run)


@server.tool(
    name="pause_job",
    description=(
        "Pause an open job: its ads stop taking applicants in every channel until it is "
        "resumed. People who already applied keep their place."
    ),
)
async def pause_job(ctx: Context, job_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        job = await jobs.transition(c, job, "pause")
        return {"job_id": job.id, "status": job.status, "version": job.version}

    return await run_tool(ctx, "pause_job", run)


@server.tool(
    name="resume_job",
    description=(
        "Resume a paused job (outward: its ads go live again in the channels a person already "
        "approved)."
    ),
)
async def resume_job(ctx: Context, job_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id)
        job = await jobs.transition(c, job, "resume")
        return {"job_id": job.id, "status": job.status, "version": job.version}

    return await run_tool(ctx, "resume_job", run)


@server.tool(
    name="close_job",
    description=(
        "Close a job (outward): every ad comes down in every channel. reason: filled | "
        "cancelled | expired. Applications still open are listed by count so a person can "
        "decide what to tell them; nobody is rejected by closing."
    ),
)
async def close_job(ctx: Context, job_id: str, reason: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        if reason not in CLOSE_REASONS:
            raise ProblemError(400, "validation-error", "reason is filled, cancelled or expired")
        job, _ = await authz.load_job(c, job_id)
        still_open = await jobs.close(c, job, reason)
        return {
            "job_id": job.id,
            "status": job.status,
            "open_applications": len(still_open),
            "suggest_result_message": bool(still_open),
            "review_url": f"{c.settings.public_base_url}/jobs/{job.id}",
        }

    return await run_tool(ctx, "close_job", run)


@server.tool(
    name="transfer_application",
    description=(
        "Move an application to another job of the company, into that job's first stage. "
        "With rescreen=true the candidate is screened again against the new job's criteria."
    ),
)
async def transfer_application(
    ctx: Context, application_id: str, to_job_id: str, rescreen: bool = True
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        if to_job_id == job.id:
            raise ProblemError(409, "conflict", "the application is already in this job")
        await app_service.transfer(c, app, job, to_job_id, rescreen)
        target = await c.session.get(Job, to_job_id)
        stage = await c.session.get(Stage, app.stage_id)
        return {
            "application_id": app.id,
            "job": {"id": to_job_id, "title": target.title if target else ""},
            "stage": {"id": stage.id, "name": stage.name, "category": stage.category}
            if stage
            else None,
            "screening_status": app.screening_status,
        }

    return await run_tool(ctx, "transfer_application", run)


@server.tool(
    name="draft_offer",
    description=(
        "Draft an offer for an application that is in an offer stage. Nothing is sent: the "
        "draft waits for a person to check it, then submit_offer asks the approvers and "
        "send_offer hands the sending to a person. salary_toman is per month in whole toman "
        "(25 million toman is 25000000) and the answer repeats it in words; tell the person "
        "those words. start_date is YYYY-MM-DD."
    ),
)
async def draft_offer(
    ctx: Context,
    application_id: str,
    start_date: str,
    probation_months: int,
    salary_toman: MonthlyToman = None,
    amount: SkipJsonSchema[int | None] = None,
    currency: SkipJsonSchema[str] = "IRR",
    employment_type: str | None = None,
    benefits: str | None = None,
    expires_at: datetime | None = None,
    template_id: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, job, _ = await authz.load_application(c, application_id)
        rials = in_rials(salary_toman, amount, currency)
        if rials is None:
            raise ProblemError(422, "validation-error", "salary_toman is needed")
        unit = currency if salary_toman is None else "IRR"
        salary = Money.model_validate({"amount": rials, "currency": unit})
        if unit == "IRR":
            check_pay(c, rials // money.RIALS, None)
        if not DAY.fullmatch(start_date):
            raise ProblemError(400, "validation-error", "start_date is YYYY-MM-DD")
        try:
            date.fromisoformat(start_date)
        except ValueError as exc:
            raise ProblemError(400, "validation-error", "start_date is not a real date") from exc
        if employment_type is not None and employment_type not in EMPLOYMENT_TYPES:
            raise ProblemError(400, "validation-error", "invalid employment_type")
        if not 0 <= probation_months <= 6:
            raise ProblemError(400, "validation-error", "probation_months is 0 to 6")
        data: dict[str, Any] = {
            "template_id": template_id,
            "salary": salary.model_dump(),
            "benefits": (benefits or "")[:2000] or None,
            "start_date": start_date,
            "probation_months": probation_months,
            "expires_at": expires_at,
        }
        if employment_type:
            data["employment_type"] = employment_type
        offer = await offers.create_offer(c, app, job, data)
        return {
            "offer_id": offer.id,
            "status": offer.status,
            "salary_in_words": money.rials_in_words(rials, rials, "month")
            if unit == "IRR"
            else None,
            "expires_at": offer.expires_at.isoformat() if offer.expires_at else None,
            "review_url": f"{c.settings.public_base_url}/offers/{offer.id}",
        }

    return await run_tool(ctx, "draft_offer", run)


@server.tool(
    name="submit_offer",
    description=(
        "Send a drafted offer to the company's approvers. It becomes pending_approval, or "
        "approved at once when the company needs no approval for it. The candidate hears "
        "nothing until a person sends it."
    ),
)
async def submit_offer(ctx: Context, offer_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        offer, app, job = await offers.load(c, offer_id)
        offer = await offers.submit(c, offer, app, job)
        pending = await offers.pending_approval(c, offer)
        return {
            "offer_id": offer.id,
            "status": offer.status,
            "approvers": len(pending.approver_ids) if pending else 0,
            "review_url": f"{c.settings.public_base_url}/offers/{offer.id}",
        }

    return await run_tool(ctx, "submit_offer", run)


@server.tool(
    name="cancel_interview",
    description=(
        "Cancel an interview that is proposed or scheduled (outward: the candidate gets an "
        "email and the interviewers a notice). Use the interview id from list_interviews."
    ),
)
async def cancel_interview(
    ctx: Context, interview_id: str, reason: str | None = None
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        interview, app, job = await interviews.get_interview(c, interview_id)
        await authz.ensure_job(c, job, Action.APPLICATION_MOVE, app)
        why = (reason or "")[:500] or None
        if interview.status in ("cancelled", "completed"):
            raise conflict("interview already closed")
        if nobody_asked(c):
            return hold(
                c,
                "cancel_interview",
                ("POST", f"/interviews/{interview.id}/cancel"),
                {
                    "interview_id": interview.id,
                    "application_id": app.id,
                    **({"reason": why} if why else {}),
                },
                body={"reason": why},
                page=f"/applications/{app.id}",
            )
        await interviews.cancel(c, interview, by_candidate=False, reason=why)
        return {
            "interview_id": interview.id,
            "application_id": app.id,
            "status": interview.status,
        }

    return await run_tool(ctx, "cancel_interview", run)
