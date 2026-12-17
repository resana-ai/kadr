from kadr_api.mcp.actions import api_routes, shape
from kadr_api.mcp.catalog import ACTIONS
from kadr_api.mcp.server import TOOL_CLASSES, server

OTHER_TOOLS: dict[str, str] = {
    "GET /applications/{application_id}": "get_application",
    "GET /applications/{application_id}/debrief": "get_debrief",
    "GET /applications/{application_id}/fields": "get_application_fields",
    "GET /applications/{application_id}/interviewers": "find_interview_slots",
    "GET /automation-rules": "list_automations",
    "GET /availability": "find_interview_slots",
    "GET /departments": "get_org_structure",
    "GET /interviews": "list_interviews",
    "GET /interviews/{interview_id}/scorecards": "get_debrief",
    "GET /job-templates": "list_job_templates",
    "GET /job-templates/{template_id}": "list_job_templates",
    "GET /jobs": "list_jobs",
    "GET /jobs/{job_id}": "get_job",
    "GET /jobs/{job_id}/applications": "list_candidates",
    "GET /jobs/{job_id}/earlier-applicants": "find_earlier_applicants",
    "GET /jobs/{job_id}/pipeline": "get_job",
    "GET /locations": "get_org_structure",
    "GET /me/next-steps": "get_next_steps",
    "GET /me/tasks": "list_my_tasks",
    "GET /members": "list_members",
    "GET /offers": "list_offers",
    "GET /org": "get_org_structure",
    "GET /pipelines/{pipeline_id}": "list_company_records",
    "GET /publications/{publication_id}": "get_job_part",
    "GET /rejection-proposals": "list_approvals",
    "GET /rejection-reasons": "list_rejection_reasons",
    "GET /reports/funnel": "get_pipeline_report",
    "GET /reports/jobs": "get_jobs_overview",
    "GET /reports/offers": "get_offer_report",
    "GET /reports/sources": "get_source_report",
    "GET /reports/stage-durations": "get_pipeline_report",
    "GET /reports/team-activity": "get_team_activity",
    "GET /reports/time-to-hire": "get_pipeline_report",
    "GET /review-queue": "list_review_queue",
    "PATCH /jobs/{job_id}": "update_job",
    "POST /applications/{application_id}/move": "move_candidate",
    "POST /applications/{application_id}/notes": "add_note",
    "POST /applications/{application_id}/offers": "draft_offer",
    "POST /applications/{application_id}/reject": "reject_candidate",
    "POST /applications/{application_id}/transfer": "transfer_application",
    "POST /automation-rules": "create_automation",
    "POST /automation-rules/try": "try_automation",
    "POST /interviews": "schedule_interview",
    "POST /interviews/{interview_id}/cancel": "cancel_interview",
    "POST /jobs": "create_job",
    "POST /jobs/{job_id}/applications": "import_candidate",
    "POST /jobs/{job_id}/close": "close_job",
    "POST /jobs/{job_id}/duplicate": "duplicate_job",
    "POST /jobs/{job_id}/earlier-applicants/find": "find_earlier_applicants",
    "POST /jobs/{job_id}/pause": "pause_job",
    "POST /jobs/{job_id}/publications": "publish_job",
    "POST /jobs/{job_id}/resume": "resume_job",
    "POST /offers/{offer_id}/send": "send_offer",
    "POST /offers/{offer_id}/submit": "submit_offer",
    "POST /report-builder/run": "run_report",
}

RAW_FILE = "Raw file bytes: a tool never carries them."
DEVELOPER = "Developer settings with a secret."
CONFIRM = "The person's own yes to a prepared action."
PART = "Part of a page that another tool already answers."

NO_TOOL: dict[str, str] = {
    "DELETE /webhooks/{sub_id}": DEVELOPER,
    "GET /webhooks": DEVELOPER,
    "GET /webhooks/{sub_id}/deliveries": DEVELOPER,
    "POST /webhooks": DEVELOPER,
    "POST /webhooks/{sub_id}/test": DEVELOPER,
    "GET /action-drafts/{draft_id}": CONFIRM,
    "POST /action-drafts/{draft_id}/confirm": CONFIRM,
    "POST /action-drafts/{draft_id}/discard": CONFIRM,
    "POST /action-drafts/{draft_id}/execute": CONFIRM,
    "GET /applications/{application_id}/resume": RAW_FILE,
    "GET /exports/{export_id}": RAW_FILE,
    "GET /exports/{export_id}/download": RAW_FILE,
    "POST /candidates/{candidate_id}/files": RAW_FILE,
    "POST /imports": "It reads an uploaded file; import_applicants adds people from a list.",
    "POST /report-builder/csv": RAW_FILE,
    "POST /uploads": RAW_FILE,
    "GET /mailbox": "The mailbox is an account connection with a sign-in.",
    "PUT /mailbox": "The mailbox is an account connection with a sign-in.",
    "GET /automation-rules/options": PART,
    "GET /automation-runs": PART,
    "POST /automation-rules/{rule_id}/test": "try_automation tries a rule on past applications.",
    "GET /applications/{application_id}/shared/{activity_id}/review": (
        "The reviewer opens a consented report in its source product. "
        "Its private navigation link stays out of assistant replies."
    ),
    "GET /members/{user_id}/job-access": (
        "The organization manager reviews proposed access to specific jobs "
        "before deciding a member's role in Core."
    ),
    "POST /applications/bulk/preview": (
        "The pipeline review binds the recruiter's selected rows and versions to the "
        "confirmation on that page. An assistant proposes changes via update_many_applications."
    ),
    "GET /bulk-operations/{operation_id}": "update_many_applications returns the result itself.",
    "GET /careers-site/domains/{domain}": PART,
    "POST /careers-site/preview": "It makes a secret preview link; the page opens it.",
    "GET /custom-fields/proposed": PART,
    "GET /feeds": "Feed addresses for job boards; a setting for the site owner.",
    "GET /imports/{batch_id}": PART,
    "GET /jobs/{job_id}/companion": "Data for the browser companion.",
    "GET /jobs/{job_id}/earlier-applicants/{row_id}/draft": PART,
    "GET /me": "The signed-in person; every call already knows it.",
    "GET /me/settings": "set_my_preferences returns the preferences.",
    "GET /offers/{offer_id}/preview": "The letter as a printed page; get_offer has its terms.",
    "GET /privacy/dsr": "Privacy requests of other people; the privacy page shows them.",
    "GET /privacy/retention-policy": "list_company_records shows it with the settings.",
    "GET /report-builder/options": PART,
    "GET /settings/approvers": PART,
    "GET /stream": "Live updates of an open page.",
    "POST /candidates/lookup": "It finds a person by phone or email for the browser companion.",
    "POST /privacy/org-export": "All data of the company in one file; an owner does it on the "
    "privacy page.",
}


def covered() -> dict[str, tuple[str, str]]:
    found = {route: (tool, TOOL_CLASSES[tool]) for route, tool in OTHER_TOOLS.items()}
    for action in ACTIONS.values():
        for route in action.routes:
            found[known(route)] = (action.name, action.kind)
    return found


def known(route: str) -> str:
    method = route.split(" ", 1)[0]
    return f"{method} {api_routes()[shape(route)].path.removeprefix('/v1')}"


def document() -> str:
    tools = {t.name: t for t in server._tool_manager.list_tools()}
    lines = [
        "# What an assistant can do in Kadr",
        "",
        "Written by `python scripts/agent_actions.py` from the registry in "
        "`apps/api/src/kadr_api/mcp`. A test compares it with the API's routes, so a new action "
        "needs a tool or a reason.",
        "",
        "Classes: `read` looks. `write` changes something inside the company and can be undone. "
        "`outward` reaches another person, publishes, spends or advances a candidate, and Resana "
        "asks first. `critical` changes nothing: the assistant prepares it, and the person "
        "confirms it on the page it returns.",
        "",
        f"Tools: {len(tools)}.",
        "",
        "## Tools",
        "",
        "| Tool | Class | What it does |",
        "| --- | --- | --- |",
    ]
    for name in sorted(tools):
        first = tools[name].description.replace("\n", " ").split(". ")[0].rstrip(".")
        lines.append(f"| `{name}` | {TOOL_CLASSES[name]} | {first.replace('|', '/')}. |")
    lines += [
        "",
        "## Actions of the pages",
        "",
        "| Address | Tool | Class |",
        "| --- | --- | --- |",
    ]
    for route, (tool, kind) in sorted(covered().items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | `{tool}` | {kind} |")
    lines += ["", "## Without a tool", "", "| Address | Reason |", "| --- | --- |"]
    for route, reason in sorted(NO_TOOL.items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | {reason} |")
    return "\n".join(lines) + "\n"
