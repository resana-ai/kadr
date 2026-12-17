import hashlib
import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, false, or_, select, text

from kadr_api.api.common import Limit
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.lifecycle import JobStatus
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    Activity,
    Application,
    Candidate,
    Job,
    Offer,
    Stage,
)
from kadr_api.pagination import keyset, page_of
from kadr_api.security import Authed, Principal
from kadr_api.services import authz, careers, niroo
from kadr_api.services.applications import create_application
from kadr_api.services.candidates import (
    delivery_contacts,
    ensure_valid_contact,
    find_by_contacts,
    upsert_candidate,
)
from kadr_api.services.org import found_in
from kadr_common.text import compact_key

router = APIRouter(prefix="/v1", tags=["ecosystem"])

TRANSFERRED_IN = "application.transferred_in"
FINAL_STATUS = {"hired": "hired", "rejected": "rejected", "withdrawn": "withdrawn"}
PARTNER_PRODUCTS = frozenset({"ahanroba", "niroo", "fori", "moaref", "pazira", "core"})


def require_partner(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: Authed) -> Principal:
        if principal.actor_type != "service":
            raise ProblemError(403, "forbidden", "this endpoint is for Resana product services")
        if scope not in principal.scopes:
            raise ProblemError(403, "insufficient-scope", required_scope=scope)
        if principal.org_id is None:
            raise ProblemError(400, "org-required")
        return principal

    return dependency


TransfersWrite = Annotated[Principal, Depends(require_partner("kadr.transfers:write"))]
HandoffsRead = Annotated[Principal, Depends(require_partner("kadr.handoffs:read"))]


class TransferCandidate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, max_length=80)
    headline: str | None = Field(default=None, max_length=300)
    links: list[str] = Field(default_factory=list, max_length=10)


class TransferSource(BaseModel):
    product: str = Field(max_length=40)
    ref: str = Field(max_length=120)


class TransferIn(BaseModel):
    job_id: str
    candidate: TransferCandidate
    source: TransferSource
    consent_basis: str | None = Field(default=None, max_length=60)

    @model_validator(mode="before")
    @classmethod
    def fori_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict) or not isinstance(source := data.get("source"), dict):
            return data
        product = source.get("product")
        if not isinstance(product, str) or product.lower() != "fori":
            return data
        candidate = data.get("candidate")
        if (
            set(data) - {"job_id", "source", "consent_basis", "candidate"}
            or set(source) != {"product", "ref"}
            or not isinstance(candidate, dict)
            or set(candidate) != {"name", "phone"}
        ):
            raise ValueError("Fori transfers accept only the approved name and phone")
        return data


async def transfer_ctx(principal: TransfersWrite, ctx: Annotated[Ctx, Depends(get_ctx)]) -> Ctx:
    return ctx


async def handoff_ctx(principal: HandoffsRead, ctx: Annotated[Ctx, Depends(get_ctx)]) -> Ctx:
    return ctx


class TransferJob(BaseModel):
    id: str
    title: str
    city: str | None
    status: Literal["open", "paused"]


class TransferJobPage(BaseModel):
    items: list[TransferJob]
    next_cursor: str | None = Field(description="Repeat with the same filters, or stop when null")


class TransferReceipt(BaseModel):
    application_id: str
    candidate_id: str
    job_id: str
    duplicate: bool


@router.get("/transfers/jobs", response_model=TransferJobPage)
async def transfer_jobs(
    ctx: Annotated[Ctx, Depends(transfer_ctx)],
    q: Annotated[str | None, Query(max_length=100, description="Words in the job title")] = None,
    limit: Limit = 100,
    cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
) -> dict[str, Any]:
    stmt = select(Job).where(
        Job.status.in_((JobStatus.OPEN, JobStatus.PAUSED)), Job.confidential.is_(False)
    )
    if q and q.strip():
        stmt = stmt.where(found_in(Job.search_compact, q) if compact_key(q) else false())
    page = keyset(stmt, Job.created_at, Job.id, cursor, limit)
    jobs, following = page_of(list((await ctx.session.scalars(page)).all()), limit)
    return {
        "items": [
            {"id": j.id, "title": j.title, "city": j.city, "status": str(j.status)} for j in jobs
        ],
        "next_cursor": following,
    }


@router.post("/transfers", status_code=201, response_model=TransferReceipt)
async def receive_transfer(
    body: TransferIn, ctx: Annotated[Ctx, Depends(transfer_ctx)]
) -> dict[str, Any]:
    product = body.source.product.lower()
    if product not in PARTNER_PRODUCTS:
        raise ProblemError(422, "validation-error", "unknown source product")
    client = ctx.principal.client_id or ""
    if client != product and not client.startswith(f"{product}-"):
        raise ProblemError(403, "forbidden", "transfer source does not match the service")
    if product == "fori":
        if not re.fullmatch(r"grant:grt_[A-Za-z0-9][A-Za-z0-9_-]*", body.consent_basis or ""):
            raise ProblemError(403, "forbidden", "Fori transfers require a consent grant reference")
        if (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", body.source.ref)
            or len(body.candidate.name.strip()) < 2
            or not re.fullmatch(r"\+989[0-9]{9}", body.candidate.phone or "")
        ):
            raise ProblemError(422, "validation-error", "Invalid Fori application, name or mobile")
    if not (body.candidate.email or body.candidate.phone):
        raise ProblemError(422, "validation-error", "a phone or an email is required")
    job, _ = await authz.load_job(ctx, body.job_id, Action.JOB_MANAGE)
    if job.confidential:
        raise not_found("job")
    if job.status not in (JobStatus.OPEN, JobStatus.PAUSED):
        raise ProblemError(409, "job-not-open", "the job is not accepting candidates")
    email, phone = ensure_valid_contact(body.candidate.email, body.candidate.phone)
    emails, phones = [email] if email else [], [phone] if phone else []
    for contact in sorted(emails + phones):
        key = hashlib.sha256(f"transfer:{ctx.tenant}:{contact}".encode()).hexdigest()
        await ctx.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key}
        )
    if emails and phones and len(await find_by_contacts(ctx, emails, phones)) > 1:
        raise ProblemError(409, "contact-conflict", "review the matching contacts in Kadr")
    candidate, _ = await upsert_candidate(
        ctx,
        name=body.candidate.name,
        emails=emails,
        phones=phones,
        city=body.candidate.city,
        headline=body.candidate.headline,
        links=body.candidate.links,
        source=f"transfer:{product}",
    )
    app, created = await create_application(
        ctx,
        candidate=candidate,
        job=job,
        source_type="transfer",
        source_channel=product,
        intake_status="complete",
    )
    if created:
        await careers.mark_received(ctx, app)
    origin = {"product": product, "ref": body.source.ref, "basis": body.consent_basis}
    known = await ctx.session.scalar(
        select(Activity.id).where(
            Activity.application_id == app.id,
            Activity.kind == TRANSFERRED_IN,
            Activity.meta["product"].astext == product,
        )
    )
    if known is None:
        ctx.activity(TRANSFERRED_IN, application_id=app.id, job_id=job.id, meta=origin)
    ctx.audit(TRANSFERRED_IN, app.id, origin)
    return {
        "application_id": app.id,
        "candidate_id": candidate.id,
        "job_id": job.id,
        "duplicate": not created,
    }


@router.get("/transfers/status", summary="Where the people a partner product sent stand now")
async def transfer_status(
    ctx: Annotated[Ctx, Depends(transfer_ctx)],
    application_id: Annotated[list[str], Query(min_length=1, max_length=100)],
) -> dict[str, Any]:
    client = ctx.principal.client_id or ""
    product = next(
        (name for name in PARTNER_PRODUCTS if client == name or client.startswith(f"{name}-")), None
    )
    if product is None:
        raise ProblemError(403, "forbidden", "this service has not sent anyone to Kadr")
    sent_here = select(Activity.application_id).where(
        Activity.kind == TRANSFERRED_IN, Activity.meta["product"].astext == product
    )
    rows = (
        await ctx.session.execute(
            select(Application, Job, Stage.core_status)
            .join(Job, Job.id == Application.job_id)
            .join(Stage, Stage.id == Application.stage_id)
            .where(
                Application.id.in_(application_id),
                or_(
                    and_(
                        Application.source_type == "transfer",
                        Application.source_channel == product,
                    ),
                    Application.id.in_(sent_here),
                ),
            )
        )
    ).all()
    return {
        "items": [
            {
                "application_id": app.id,
                "job_id": app.job_id,
                "job_title": None if job.confidential else job.title,
                "status": FINAL_STATUS.get(app.status, core_status),
                "changed_at": app.withdrawn_at or app.stage_entered_at,
            }
            for app, job, core_status in rows
        ]
    }


@router.get("/handoffs/hires/{application_id}")
async def hire_handoff(
    application_id: str, ctx: Annotated[Ctx, Depends(handoff_ctx)]
) -> dict[str, Any]:
    app = await ctx.session.get(Application, application_id)
    if app is None or app.status != "hired":
        raise not_found("hire")
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    job = await ctx.session.get(Job, app.job_id)
    if candidate is None or job is None:
        raise not_found("hire")
    emails, phones = await delivery_contacts(ctx.session, candidate.id, required=True)
    offer = await ctx.session.scalar(
        select(Offer)
        .where(Offer.application_id == app.id, Offer.status == "accepted")
        .order_by(Offer.updated_at.desc())
        .limit(1)
    )
    ctx.audit("hire.handed_off", app.id, {"to": ctx.principal.client_id or "core"})
    return {
        "application_id": app.id,
        "candidate_id": candidate.id,
        "job_id": job.id,
        "name": candidate.name,
        "email": emails[0] if emails else None,
        "mobile": phones[0] if phones else None,
        "position_title": job.title,
        "start_date": app.start_date or (offer.start_date if offer else None),
        "resana_application_id": app.resana_application_id,
        "resana_user_id": candidate.resana_user_id,
    }


ImportsWrite = Annotated[Principal, Depends(require_partner("kadr.projects:import"))]


@router.post("/project-imports/niroo", summary="Import a reviewed Niroo project as a private draft")
async def receive_project(
    body: niroo.NirooProject, principal: ImportsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> niroo.ProjectReceipt:
    return await niroo.import_project(ctx, body)


@router.get(
    "/project-imports/niroo/{hire_id}", summary="How the Kadr job of a Niroo project is doing"
)
async def project_status(
    hire_id: str, principal: ImportsWrite, ctx: Annotated[Ctx, Depends(get_ctx)]
) -> niroo.ProjectStatus:
    return await niroo.project_status(ctx, hire_id)
