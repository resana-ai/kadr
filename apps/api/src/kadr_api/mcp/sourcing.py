from typing import Any

from mcp.server.mcpserver import Context
from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.lifecycle import JobStatus
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError
from kadr_api.mcp.rows import Rows, RowsFrom
from kadr_api.mcp.server import run_tool, server
from kadr_api.models import Job
from kadr_api.services import authz, sourcing, views
from kadr_api.services.org import found_in

ROLE_LIMIT = 100


def _open(job: Job) -> None:
    if job.status != JobStatus.OPEN:
        raise ProblemError(409, "job-not-open", "people can be added only to an open job")


@server.tool(
    name="list_open_roles",
    description=(
        "Open jobs the caller can add people to, most recently changed first: id, title, city, "
        "department and headcount. Use it to pick the job for import_candidate or "
        "import_applicants; q narrows by title."
    ),
)
async def list_open_roles(
    ctx: Context, q: str | None = None, limit: int = 40, rows_from: RowsFrom = 1
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        visible = await authz.visible_job_ids(c)
        stmt = select(Job).where(Job.status == JobStatus.OPEN)
        if visible is not None:
            stmt = stmt.where(Job.id.in_(visible or {"-"}))
        if q:
            stmt = stmt.where(found_in(Job.search_compact, q))
        size = min(max(limit, 1), ROLE_LIMIT)
        found = (await c.session.scalars(stmt.order_by(Job.updated_at.desc(), Job.id))).all()
        rows = Rows(rows_from, size)
        listed = await views.job_list_items(c, rows.cut("items", list(found)))
        return {
            "items": [
                {
                    "id": item.id,
                    "title": item.title,
                    "city": item.city or item.location,
                    "department": item.department,
                    "headcount": item.headcount,
                }
                for item in listed
            ],
            **rows.told(),
        }

    return await run_tool(ctx, "list_open_roles", run)


@server.tool(
    name="import_candidate",
    description=(
        "Add a person found on a profile page (LinkedIn, GitHub, a portfolio) to Kadr (write). "
        "profile: {name, headline, location, summary, emails[], phones[], links[], skills[], "
        "experience[{title, company, from, to}]}; source: {provider, url} of the page. With "
        "job_id the person also joins that open job's pipeline as a sourced candidate. Nobody is "
        "added twice: a known e-mail, phone or profile URL updates the existing candidate."
    ),
)
async def import_candidate(
    ctx: Context,
    profile: dict[str, Any],
    source: dict[str, Any],
    job_id: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        provider = sourcing.board_of(source.get("provider"))
        job = None
        if job_id:
            job, _ = await authz.load_job(c, job_id, Action.JOB_MANAGE)
            _open(job)
        else:
            authz.ensure_org_action(c, Action.CANDIDATES_MERGE_IMPORT)
        person = sourcing.from_profile(profile, source.get("url"))
        placed = await sourcing.place(
            c, person, job, source_type="sourced", source_channel=provider
        )
        base = c.settings.public_base_url
        app = placed.application
        c.activity(
            "candidate.imported",
            application_id=app.id if app else None,
            job_id=job.id if job else None,
            ref=placed.candidate.id,
            meta={"provider": provider, "created": placed.candidate_created},
        )
        return {
            "candidate_id": placed.candidate.id,
            "created": placed.candidate_created,
            "url": f"{base}/candidates/{placed.candidate.id}",
            "application_id": app.id if app else None,
            "application_created": placed.application_created,
            "application_url": f"{base}/applications/{app.id}" if app else None,
        }

    return await run_tool(ctx, "import_candidate", run)


@server.tool(
    name="import_applicants",
    description=(
        "Bring the applicants a job board shows for one of the company's ads into that job "
        "(write). provider is the board (jobinja, jobvision, quera, ...); applicants is a list of "
        "{name, email, phone, profile_url, resume_url, resume_file_id, applied_at, external_id} "
        "as read from the board's page, at most 200. Applicants already brought in from that "
        "board are recognised and counted as updated, never added twice."
    ),
)
async def import_applicants(
    ctx: Context,
    job_id: str,
    provider: str,
    applicants: list[dict[str, Any]],
    url: str | None = None,
) -> dict[str, Any]:
    async def run(c: Ctx) -> dict[str, Any]:
        job, _ = await authz.load_job(c, job_id, Action.JOB_MANAGE)
        _open(job)
        batch = await sourcing.import_applicants(c, job, provider, list(applicants))
        return {
            "job_id": job.id,
            "created": batch.created,
            "updated": batch.updated,
            "skipped": batch.skipped,
            "problems": batch.problems[:20],
            "pipeline_url": f"{c.settings.public_base_url}/jobs/{job.id}/pipeline",
            "page": sourcing.link(url),
        }

    return await run_tool(ctx, "import_applicants", run)
