from typing import Any

from mcp.server.mcpserver import Context

from kadr_api.context import Ctx
from kadr_api.domain.automations import RuleSpec
from kadr_api.domain.report_specs import ReportSpec
from kadr_api.mcp.server import run_tool, server
from kadr_api.services import authz, automation, fields, rediscovery, report_builder

RULE_HELP = (
    "trigger: stage_entered | application_received | screening_done | time_in_stage | "
    "interview_finished | offer_waiting. stage_id is needed for stage_entered and time_in_stage; "
    "after_hours for time_in_stage and offer_waiting. conditions: [{field, op, value}] with field "
    "band | knockout | source | city | tag | locale | reviewed | resume | custom.<key>. actions: "
    "send_message {template_kind or body, channels} | invite_to_schedule | notify_team {to, note} "
    "| add_tag {tag} | ask_review | assign_owner {user_id} | move_to_stage {stage_id}."
)


def _spec(
    name: str,
    trigger: str,
    actions: list[dict[str, Any]],
    job_id: str | None,
    stage_id: str | None,
    after_hours: int | None,
    conditions: list[dict[str, Any]] | None,
    match: str,
) -> RuleSpec:
    return RuleSpec.model_validate(
        {
            "name": name,
            "trigger": trigger,
            "actions": actions,
            "job_id": job_id,
            "stage_id": stage_id,
            "after_hours": after_hours,
            "conditions": conditions or [],
            "match": match,
            "approval": True,
            "enabled": False,
        }
    )


@server.tool(
    name="list_automations",
    description=(
        "The automation rules of the company, or of one job together with the company-wide ones: "
        "when each runs, on which conditions, what it does and how often it has run."
    ),
)
async def list_automations(ctx: Context, job_id: str | None = None) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return {"items": await automation.list_rules(c, job_id=job_id)}

    return await run_tool(ctx, "list_automations", run)


@server.tool(
    name="try_automation",
    description=(
        "Try a rule on the applications of the past days without sending or changing anything: "
        "how many it would have caught, for whom, and why the others were left out. " + RULE_HELP
    ),
)
async def try_automation(
    ctx: Context,
    trigger: str,
    actions: list[dict[str, Any]],
    name: str = "",
    job_id: str | None = None,
    stage_id: str | None = None,
    after_hours: int | None = None,
    conditions: list[dict[str, Any]] | None = None,
    match: str = "all",
    days: int = 90,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        spec = _spec(name, trigger, actions, job_id, stage_id, after_hours, conditions, match)
        result = await automation.try_on_past(c, spec, min(max(days, 7), 365))
        return {k: v for k, v in result.items() if k != "preview"}

    return await run_tool(ctx, "try_automation", run)


@server.tool(
    name="create_automation",
    description=(
        "Save an automation rule, switched off. A person reads it in kadr-web and turns it on; "
        "its messages wait for approval unless that person decides otherwise. " + RULE_HELP
    ),
)
async def create_automation(
    ctx: Context,
    name: str,
    trigger: str,
    actions: list[dict[str, Any]],
    job_id: str | None = None,
    stage_id: str | None = None,
    after_hours: int | None = None,
    conditions: list[dict[str, Any]] | None = None,
    match: str = "all",
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        spec = _spec(name, trigger, actions, job_id, stage_id, after_hours, conditions, match)
        row = await automation.save_rule(c, spec)
        path = f"/jobs/{row.job_id}/automation" if row.job_id else "/settings/automation"
        return {
            "rule_id": row.id,
            "enabled": row.enabled,
            "review_url": f"{c.settings.public_base_url}{path}",
        }

    return await run_tool(ctx, "create_automation", run)


@server.tool(
    name="get_application_fields",
    description=(
        "The company's own fields for one application with their values, where each came from "
        "(a person or the resume, with the quoted line) and which still wait for a person."
    ),
)
async def get_application_fields(ctx: Context, application_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        app, _, _ = await authz.load_application(c, application_id)
        return {"items": await fields.values_view(c, app)}

    return await run_tool(ctx, "get_application_fields", run)


@server.tool(
    name="run_report",
    description=(
        "Count applications the way the caller asks. measures: applications, active, interviewed, "
        "offers, hires, rejected, withdrawn, interview_rate, offer_rate, hire_rate, days_to_hire, "
        "hours_to_first_review, days_in_stage. group_by and split_by: job, department, location, "
        "source, channel, stage, status, owner, band, tag, rejection_reason, city, week, month, "
        "seniority or custom.<key>. days is how far back; filters use the automation conditions."
    ),
)
async def run_report(
    ctx: Context,
    measures: list[str],
    group_by: str = "job",
    split_by: str | None = None,
    days: int = 90,
    job_ids: list[str] | None = None,
    filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        return await report_builder.run(
            c,
            ReportSpec.model_validate(
                {
                    "measures": measures,
                    "group_by": group_by,
                    "split_by": split_by,
                    "days": days,
                    "job_ids": job_ids or [],
                    "filters": filters or [],
                }
            ),
        )

    return await run_tool(ctx, "run_report", run)


@server.tool(
    name="find_earlier_applicants",
    description=(
        "People who applied to the company before, agreed to hear about new openings, and whose "
        "resume has lines that speak to this job's confirmed criteria. Returns the quoted line for "
        "each criterion. It does not write to anyone; a person sends the invitation in Kadr."
    ),
)
async def find_earlier_applicants(ctx: Context, job_id: str) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job = await rediscovery.managed_job(c, job_id)
        result = await rediscovery.find(c, job)
        return {**result, "items": await rediscovery.listing(c, job)}

    return await run_tool(ctx, "find_earlier_applicants", run)
