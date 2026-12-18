import hashlib
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import Select, select

from kadr_api.context import Ctx
from kadr_api.domain import money
from kadr_api.domain.lifecycle import (
    ACTIVE_OFFER_STATUSES,
    OfferStatus,
    StageCategory,
    can_transition_offer,
)
from kadr_api.domain.messaging import render
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.offer_steps import needed, parse_steps
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found, requires_human
from kadr_api.models import Application, Approval, Candidate, Job, Offer, OfferTemplate, Org, Stage
from kadr_api.services import approvals, authz, hire_records
from kadr_api.services.applications import hire
from kadr_api.services.candidates import delivery_contacts
from kadr_api.services.crypto import seal, unseal
from kadr_api.services.messaging import message_candidate, tell_applicant
from kadr_api.services.org import job_title_matches, settings_dict
from kadr_api.services.pay import MONTHLY, job_range
from kadr_common.ids import new_id
from kadr_common.jalali import format_datetime, gregorian_to_jalali
from kadr_common.platform import PlatformError
from kadr_common.text import first_name, to_fa_digits

log = structlog.get_logger(__name__)

EMPLOYMENT_LABELS = {
    "en": {
        "full_time": "Full-time",
        "part_time": "Part-time",
        "contract": "Contract",
        "internship": "Internship",
    },
    "fa": {
        "full_time": "تمام‌وقت",
        "part_time": "پاره‌وقت",
        "contract": "قراردادی",
        "internship": "کارآموزی",
    },
}


def offer_labels(locale: str, offer: Offer, comp: dict[str, Any]) -> dict[str, str]:
    lang = "fa" if locale == "fa" else "en"
    start = date.fromisoformat(offer.start_date)
    toman = int(comp["amount"]) // 10
    months = int(offer.probation_months or 0)
    if lang == "fa":
        return {
            "employment_type_label": EMPLOYMENT_LABELS["fa"].get(
                offer.employment_type, offer.employment_type
            ),
            "start_date_label": gregorian_to_jalali(start).format_fa(),
            "amount_label": f"{to_fa_digits(f'{toman:,}')} تومان",
            "probation_label": f"{to_fa_digits(str(months))} ماه",
            "expires_label": format_datetime(offer.expires_at, "fa"),
        }
    return {
        "employment_type_label": EMPLOYMENT_LABELS["en"].get(
            offer.employment_type, offer.employment_type
        ),
        "start_date_label": start.strftime("%d %B %Y"),
        "amount_label": f"{toman:,} toman",
        "probation_label": f"{months} month{'s' if months != 1 else ''}",
        "expires_label": format_datetime(offer.expires_at, "en"),
    }


def compensation(ctx: Ctx, offer: Offer) -> dict[str, Any]:
    return unseal(offer.tenant_id, offer.compensation_enc)


async def can_view_amount(ctx: Ctx, job: Job, app: Application) -> bool:
    access = await authz.access_to_job(ctx, job, app)
    return access.allows(Action.OFFER_AMOUNT_VIEW)


async def create_offer(ctx: Ctx, app: Application, job: Job, data: dict[str, Any]) -> Offer:
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    stage = await ctx.session.get(Stage, app.stage_id)
    if stage is None or stage.category != StageCategory.OFFER or app.status != "active":
        raise ProblemError(
            409, "invalid-stage-transition", "move the candidate to an offer stage first"
        )
    active = await ctx.session.scalar(
        select(Offer.id).where(
            Offer.application_id == app.id, Offer.status.in_(list(ACTIVE_OFFER_STATUSES))
        )
    )
    if active:
        raise conflict("this application already has an active offer")
    settings = await settings_dict(ctx)
    template_id = data.get("template_id")
    if template_id is None:
        template_id = await ctx.session.scalar(
            select(OfferTemplate.id)
            .where(OfferTemplate.locale == (app.locale or "en"))
            .order_by(OfferTemplate.created_at)
        ) or await ctx.session.scalar(select(OfferTemplate.id).order_by(OfferTemplate.created_at))
    salary = data["salary"]
    offer = Offer(
        id=new_id("ofr"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        job_id=job.id,
        template_id=template_id,
        compensation_enc=seal(
            ctx.tenant,
            {
                "amount": int(salary["amount"]),
                "currency": salary.get("currency", "IRR"),
                "period": data.get("period", "monthly"),
            },
        ),
        benefits=data.get("benefits"),
        start_date=data["start_date"],
        employment_type=data.get("employment_type", job.employment_type),
        probation_months=int(data.get("probation_months", 3)),
        location_id=data.get("location_id") or job.location_id,
        expires_at=data.get("expires_at")
        or ctx.now + timedelta(days=int(settings.get("offer_deadline_days", 7))),
        status=OfferStatus.DRAFT,
        created_by=ctx.principal.sub,
        reminders_sent=[],
    )
    ctx.session.add(offer)
    ctx.activity("offer.created", application_id=app.id, job_id=job.id, ref=offer.id)
    ctx.audit("offer.created", offer.id)
    return offer


async def load(ctx: Ctx, offer_id: str) -> tuple[Offer, Application, Job]:
    offer = await ctx.session.get(Offer, offer_id)
    if offer is None or offer.tenant_id != ctx.tenant:
        raise not_found("offer")
    app = await ctx.session.get(Application, offer.application_id)
    job = await ctx.session.get(Job, offer.job_id)
    if not (app is not None and job is not None):
        raise RuntimeError("invariant violated")
    return offer, app, job


async def is_approver(ctx: Ctx, offer: Offer) -> bool:
    approval = await pending_approval(ctx, offer)
    return approval is not None and ctx.principal.sub in approval.approver_ids


async def pending_approval(ctx: Ctx, offer: Offer, *, lock: bool = False) -> Approval | None:
    stmt = (
        select(Approval)
        .where(Approval.subject_id == offer.id, Approval.status == "pending")
        .order_by(Approval.created_at.desc())
        .limit(1)
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return await ctx.session.scalar(stmt)


async def edit(ctx: Ctx, offer: Offer, app: Application, job: Job, data: dict[str, Any]) -> Offer:
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    if not can_transition_offer("edit", offer.status):
        raise conflict(f"cannot edit an offer in status {offer.status}")
    if "salary" in data and data["salary"] is not None:
        current = compensation(ctx, offer)
        current.update(
            {
                "amount": int(data["salary"]["amount"]),
                "currency": data["salary"].get("currency", "IRR"),
            }
        )
        offer.compensation_enc = seal(ctx.tenant, current)
    for field in (
        "benefits",
        "start_date",
        "employment_type",
        "probation_months",
        "location_id",
        "expires_at",
        "template_id",
    ):
        if field in data and data[field] is not None:
            setattr(offer, field, data[field])
    if offer.status in (OfferStatus.APPROVED, OfferStatus.PENDING_APPROVAL):
        offer.status = OfferStatus.DRAFT
        approval = await pending_approval(ctx, offer)
        if approval:
            approval.status = "cancelled"
    offer.document_id = None
    offer.document_url = None
    offer.rendered_html = None
    offer.doc_hash = None
    offer.bump()
    ctx.activity(
        "offer.edited",
        application_id=app.id,
        job_id=job.id,
        ref=offer.id,
        meta={"version": offer.version},
    )
    return offer


async def approval_steps(ctx: Ctx, offer: Offer, job: Job) -> list[dict[str, Any]]:
    steps = [
        approvals.as_payload(step)
        for step in needed(
            parse_steps((await settings_dict(ctx)).get("offer_approval_steps")),
            monthly(compensation(ctx, offer)),
            *job_range(job),
        )
    ]
    steps = steps or [{"name": None, "when": "always", "rule": "any", "configured": []}]
    return [await approvals.ready(ctx, step) for step in steps]


def monthly(comp: dict[str, Any]) -> int:
    return round(int(comp["amount"]) * MONTHLY.get(str(comp.get("period", "monthly")), 1.0))


async def ask(
    ctx: Ctx, offer: Offer, job: Job, steps: list[dict[str, Any]], index: int, requested_by: str
) -> Approval:
    step = await approvals.ready(ctx, steps[index])
    steps = [step if i == index else other for i, other in enumerate(steps)]
    approval = Approval(
        id=new_id("apv"),
        tenant_id=ctx.tenant,
        subject_type="offer",
        subject_id=offer.id,
        subject_version=offer.version,
        approver_ids=step["approver_ids"],
        rule=step["rule"],
        status="pending",
        decisions=[],
        requested_by=requested_by,
        payload={"step": index, "steps": steps},
    )
    ctx.session.add(approval)
    if step["left_out"]:
        meta = {"step": step["name"], "people": step["left_out"], "covered": step["covered"]}
        ctx.activity(
            "offer.approver_left_out",
            application_id=offer.application_id,
            job_id=job.id,
            ref=offer.id,
            meta=meta,
        )
        ctx.audit("offer.approver_left_out", offer.id, meta)
    ctx.notify(
        step["approver_ids"],
        "approval_requested",
        notice("offer_approval_requested", job=job_name(job)),
        link=f"/approvals?focus={approval.id}",
    )
    ctx.emit(
        "kadr.offer.approval_requested",
        {
            "offer_id": offer.id,
            "application_id": offer.application_id,
            "job_id": job.id,
            "approval_id": approval.id,
            "approver_ids": list(step["approver_ids"]),
        },
    )
    return approval


async def submit(ctx: Ctx, offer: Offer, app: Application, job: Job) -> Offer:
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    if not can_transition_offer("submit", offer.status):
        raise conflict(f"cannot submit an offer in status {offer.status}")
    settings = await settings_dict(ctx)
    template = (
        await ctx.session.get(OfferTemplate, offer.template_id) if offer.template_id else None
    )
    needs = bool(settings.get("offer_approval", True)) and (
        template.requires_approval if template else True
    )
    if not needs:
        offer.status = OfferStatus.APPROVED
        offer.approved_version = offer.version
        await render_document(ctx, offer, app, job)
        ctx.activity(
            "offer.approved",
            application_id=app.id,
            job_id=job.id,
            ref=offer.id,
            meta={"auto": True},
        )
        return offer
    await approvals.refresh_members(ctx)
    steps = await approval_steps(ctx, offer, job)
    await ask(ctx, offer, job, steps, 0, ctx.principal.sub)
    offer.status = OfferStatus.PENDING_APPROVAL
    ctx.activity("offer.submitted", application_id=app.id, job_id=job.id, ref=offer.id)
    return offer


async def decide(
    ctx: Ctx, offer: Offer, app: Application, job: Job, *, approve: bool, comment: str | None
) -> Offer:
    if not ctx.principal.is_human:
        raise requires_human("offer approval is a human decision")
    approval = await pending_approval(ctx, offer, lock=True)
    if approval is None or ctx.principal.sub not in approval.approver_ids:
        raise ProblemError(403, "forbidden", "you are not an approver of this offer")
    if decided_already(approval, ctx.principal.sub):
        raise conflict("you already answered this step")
    if approval.subject_version != offer.version:
        raise ProblemError(409, "offer-not-approved", "the offer changed after it was submitted")
    approval.decisions = [
        *approval.decisions,
        {
            "by": ctx.principal.sub,
            "decision": "approved" if approve else "changes_requested",
            "comment": comment,
            "at": ctx.now.isoformat(),
        },
    ]
    approval.decided_at = ctx.now
    if approve and approval.rule == "all":
        agreed = {d["by"] for d in approval.decisions if d["decision"] == "approved"}
        if set(approval.approver_ids) - agreed:
            ctx.audit("offer.step_agreed", offer.id, {"version": offer.version})
            return offer
    steps = approval.payload.get("steps") or []
    following = int(approval.payload.get("step", 0)) + 1
    if approve and following < len(steps):
        approval.status = "approved"
        await ctx.session.flush()
        await approvals.refresh_members(ctx)
        await ask(ctx, offer, job, steps, following, approval.requested_by)
        ctx.activity(
            "offer.step_approved",
            application_id=app.id,
            job_id=job.id,
            ref=offer.id,
            meta={"step": approval.payload["steps"][following - 1]["name"]},
        )
        ctx.audit("offer.step_approved", offer.id, {"version": offer.version, "step": following})
        return offer
    if approve:
        approval.status = "approved"
        offer.status = OfferStatus.APPROVED
        offer.approved_version = offer.version
        await render_document(ctx, offer, app, job)
        ctx.notify(
            [offer.created_by],
            "approval_result",
            notice("offer_approved", job=job_name(job)),
            link=f"/offers/{offer.id}",
        )
        ctx.audit("offer.approved", offer.id, {"version": offer.version})
    else:
        approval.status = "changes_requested"
        offer.status = OfferStatus.DRAFT
        ctx.notify(
            [offer.created_by],
            "approval_result",
            notice("offer_changes_requested", job=job_name(job)),
            comment or "",
            link=f"/offers/{offer.id}",
        )
    ctx.activity(
        "offer.approved" if approve else "offer.changes_requested",
        application_id=app.id,
        job_id=job.id,
        ref=offer.id,
    )
    return offer


async def render_html(ctx: Ctx, offer: Offer, app: Application, job: Job) -> str:
    template = (
        await ctx.session.get(OfferTemplate, offer.template_id) if offer.template_id else None
    )
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    org = await ctx.session.get(Org, ctx.tenant)
    comp = compensation(ctx, offer)
    locale = template.locale if template else (app.locale or "en")
    english = locale != "fa"
    context = {
        "candidate": {
            "first_name": first_name(candidate.name) if candidate else "",
            "name": candidate.name if candidate else "",
        },
        "job": {"title": (job.title_en or job.title) if english else job.title},
        "org": {"name": ((org.name_en or org.name) if english else org.name) if org else ""},
        "offer": {**offer_labels(locale, offer, comp), "benefits": offer.benefits or "—"},
    }
    body = template.body_html if template else "<article><h1>{{job.title}}</h1></article>"
    return render(body, context, strict=False)


async def render_document(ctx: Ctx, offer: Offer, app: Application, job: Job) -> None:
    html = await render_html(ctx, offer, app, job)
    offer.rendered_html = html
    try:
        doc = await ctx.platform.render_document(ctx.tenant, html=html, title=f"offer-{offer.id}")
        offer.document_id, offer.doc_hash = doc.document_id, doc.sha256
        offer.document_url = None
    except PlatformError:
        offer.document_id = None
        offer.document_url = None
        offer.doc_hash = hashlib.sha256(html.encode()).hexdigest()


async def download_url(ctx: Ctx, offer: Offer) -> str | None:
    if not offer.document_id or not offer.doc_hash or offer.tenant_id != ctx.tenant:
        return None
    try:
        return await ctx.platform.file_url(offer.document_id, ttl_seconds=900, org_id=ctx.tenant)
    except PlatformError:
        log.info("offer.pdf_unavailable", offer_id=offer.id)
        return None


async def send(
    ctx: Ctx,
    offer: Offer,
    app: Application,
    job: Job,
    *,
    channels: tuple[str, ...] = ("email", "sms"),
    expires_at: datetime | None = None,
) -> Offer:
    if not ctx.principal.is_human:
        raise requires_human("sending an offer is a human decision")
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    if offer.status != OfferStatus.APPROVED or offer.approved_version != offer.version:
        raise ProblemError(409, "offer-not-approved")
    await delivery_contacts(ctx.session, app.candidate_id, required=True)
    if offer.doc_hash is None:
        await render_document(ctx, offer, app, job)
    if expires_at:
        offer.expires_at = expires_at
    offer.status = OfferStatus.SENT
    offer.sent_at = ctx.now
    offer.bump()
    await message_candidate(ctx, app, "offer", channels=channels, portal_path="/offer")
    await tell_applicant(ctx, app, job, "applicant_offer", "/offer")
    ctx.emit(
        "kadr.offer.sent",
        {
            "offer_id": offer.id,
            "application_id": app.id,
            "expires_at": offer.expires_at.isoformat(),
        },
    )
    ctx.activity("offer.sent", application_id=app.id, job_id=job.id, ref=offer.id)
    ctx.audit("offer.sent", offer.id, {"doc_hash": offer.doc_hash})
    return offer


async def withdraw(ctx: Ctx, offer: Offer, app: Application, job: Job, reason: str | None) -> Offer:
    if not ctx.principal.is_human:
        raise requires_human("withdrawing an offer is a human decision")
    await authz.ensure_job(ctx, job, Action.OFFER_MANAGE, app)
    if not can_transition_offer("withdraw", offer.status):
        raise conflict(f"cannot withdraw an offer in status {offer.status}")
    was_sent = offer.status == OfferStatus.SENT
    offer.status = OfferStatus.WITHDRAWN
    offer.bump()
    if was_sent:
        await message_candidate(
            ctx,
            app,
            "custom",
            channels=("email",),
            subject={
                "en": "An update on your offer — {{job.title}}",
                "fa": "خبر تازه درباره‌ی پیشنهاد همکاری — {{job.title}}",
            },
            body={
                "en": "Hi {{candidate.first_name}}, the offer for {{job.title}} has been withdrawn. Please get in touch if you'd like to know more.",
                "fa": "{{candidate.first_name}} عزیز، پیشنهاد همکاری برای «{{job.title}}» پس گرفته شد. برای توضیح بیشتر با ما تماس بگیرید.",
            },
        )
        ctx.emit(
            "kadr.offer.withdrawn",
            {"offer_id": offer.id, "application_id": app.id, "job_id": job.id},
        )
    ctx.activity(
        "offer.withdrawn",
        application_id=app.id,
        job_id=job.id,
        ref=offer.id,
        meta={"reason": reason},
    )
    ctx.audit("offer.withdrawn", offer.id)
    return offer


async def accept(
    ctx: Ctx,
    offer: Offer,
    app: Application,
    job: Job,
    *,
    via: str,
    otp_ref: str | None,
    ip: str | None,
    evidence: str | None = None,
    onboarding_consent: bool = False,
) -> Offer:
    if offer.status != OfferStatus.SENT or ctx.now > offer.expires_at:
        raise ProblemError(410, "offer-closed")
    offer.status = OfferStatus.ACCEPTED
    offer.responded_at = ctx.now
    offer.acceptance = {
        "via": via,
        "otp_ref": otp_ref,
        "doc_hash": offer.doc_hash,
        "at": ctx.now.isoformat(),
        "ip": ip,
        "evidence": evidence,
        "onboarding_consent": onboarding_consent,
    }
    offer.bump()

    await hire(ctx, app, job, offer.start_date, via_offer=True)
    if onboarding_consent:
        hire_records.queue(ctx.session, app)
    ctx.notify(
        [offer.created_by, job.owner_id],
        "offer_result",
        notice("offer_accepted", job=job_name(job)),
        link=f"/offers/{offer.id}",
    )
    ctx.emit(
        "kadr.offer.answered",
        {
            "offer_id": offer.id,
            "application_id": app.id,
            "job_id": job.id,
            "answer": "accepted",
        },
    )
    ctx.activity(
        "offer.accepted",
        application_id=app.id,
        job_id=job.id,
        ref=offer.id,
        actor={"type": "candidate", "id": app.candidate_id} if via == "portal" else None,
    )
    ctx.audit("offer.accepted", offer.id, {"via": via, "doc_hash": offer.doc_hash})
    return offer


async def decline(
    ctx: Ctx, offer: Offer, app: Application, job: Job, *, reason_code: str | None, via: str
) -> Offer:
    if offer.status != OfferStatus.SENT or ctx.now > offer.expires_at:
        raise ProblemError(410, "offer-closed")
    offer.status = OfferStatus.DECLINED
    offer.responded_at = ctx.now
    offer.decline_reason_code = reason_code
    offer.bump()
    ctx.notify(
        [offer.created_by, job.owner_id],
        "offer_result",
        notice("offer_declined", job=job_name(job)),
        link=f"/offers/{offer.id}",
    )
    ctx.emit(
        "kadr.offer.answered",
        {
            "offer_id": offer.id,
            "application_id": app.id,
            "job_id": job.id,
            "answer": "declined",
        },
    )
    ctx.activity(
        "offer.declined",
        application_id=app.id,
        job_id=job.id,
        ref=offer.id,
        meta={"reason": reason_code},
    )
    return offer


def decided_already(approval: Approval, user_id: str) -> bool:
    return any(d["by"] == user_id for d in approval.decisions)


async def steps_view(
    ctx: Ctx, approval: Approval, rounds: Sequence[Approval]
) -> list[dict[str, Any]]:
    steps = approval.payload.get("steps") or []
    current = int(approval.payload.get("step", 0))
    done = {
        int(a.payload.get("step", 0)): a
        for a in reversed(rounds)
        if a.subject_version == approval.subject_version
    }
    out = []
    for i, planned in enumerate(steps):
        turn = done.get(i) if i <= current else None
        step = (
            turn.payload["steps"][i]
            if turn is not None
            else await approvals.ready(ctx, planned, strict=False)
        )
        decided = approvals.decided_by(turn) if turn is not None else set()
        out.append(
            {
                "name": step["name"],
                "when": step["when"],
                "rule": step["rule"],
                "status": turn.status if turn is not None else "waiting",
                "people": await approvals.people(
                    ctx, turn.approver_ids if turn is not None else step["approver_ids"], decided
                ),
                "left_out": await approvals.people(ctx, step["left_out"], set()),
                "covered": step["covered"],
                "decisions": turn.decisions if turn is not None else [],
            }
        )
    return out


async def queue(
    ctx: Ctx, *, statuses: Sequence[str], job_id: str | None, q: str | None
) -> Select[Offer]:
    stmt = (
        select(Offer)
        .join(Application, Offer.application_id == Application.id)
        .join(Job, Offer.job_id == Job.id)
        .join(Stage, Application.stage_id == Stage.id)
        .where(
            Offer.tenant_id == ctx.tenant,
            Application.tenant_id == ctx.tenant,
            Job.tenant_id == ctx.tenant,
            Stage.tenant_id == ctx.tenant,
            Application.job_id == Offer.job_id,
            await authz.visible_candidate_applications(ctx),
        )
        .order_by(Offer.created_at.desc(), Offer.id.desc())
    )
    if statuses:
        stmt = stmt.where(Offer.status.in_(statuses))
    if job_id is not None:
        stmt = stmt.where(Offer.job_id == job_id)
    if q and q.strip():
        stmt = stmt.where(job_title_matches(q))
    return stmt


async def views(ctx: Ctx, rows: Sequence[Offer]) -> list[dict[str, Any]]:
    if not rows:
        return []
    apps = {
        a.id: a
        for a in await ctx.session.scalars(
            select(Application).where(Application.id.in_({o.application_id for o in rows}))
        )
    }
    jobs = {
        j.id: j
        for j in await ctx.session.scalars(select(Job).where(Job.id.in_({o.job_id for o in rows})))
    }
    people = (
        await ctx.session.scalars(
            select(Candidate).where(Candidate.id.in_({a.candidate_id for a in apps.values()}))
        )
    ).all()
    rounds: dict[str, list[Approval]] = {o.id: [] for o in rows}
    for approval in await ctx.session.scalars(
        select(Approval).where(Approval.subject_id.in_(rounds)).order_by(Approval.created_at.desc())
    ):
        rounds[approval.subject_id].append(approval)
    await authz.warm(ctx, set(jobs))
    names = {c.id: c for c in people}
    return [
        await view(
            ctx,
            offer,
            app := apps[offer.application_id],
            jobs[offer.job_id],
            with_document=False,
            rounds=rounds[offer.id],
            candidate=names.get(app.candidate_id),
        )
        for offer in rows
    ]


async def view(
    ctx: Ctx,
    offer: Offer,
    app: Application,
    job: Job,
    *,
    with_document: bool = True,
    rounds: Sequence[Approval] | None = None,
    candidate: Candidate | None = None,
) -> dict[str, Any]:
    show_amount = await can_view_amount(ctx, job, app)
    candidate = candidate or await ctx.session.get(Candidate, app.candidate_id)
    if rounds is None:
        rounds = (
            await ctx.session.scalars(
                select(Approval)
                .where(Approval.subject_id == offer.id)
                .order_by(Approval.created_at.desc())
            )
        ).all()
    approval = next((a for a in rounds if a.status == "pending"), rounds[0] if rounds else None)
    comp = compensation(ctx, offer) if show_amount else None
    return {
        "id": offer.id,
        "application_id": app.id,
        "job_id": job.id,
        "job_title": job.title,
        "job_title_en": job.title_en,
        "candidate_name": candidate.name if candidate else "",
        "status": offer.status,
        "salary": {"amount": comp["amount"], "currency": comp["currency"]} if comp else None,
        "salary_in_words": money.rials_in_words(int(comp["amount"]), int(comp["amount"]), "month")
        if comp and comp["currency"] == "IRR"
        else None,
        "salary_warning": money.warning(
            int(comp["amount"]) // money.RIALS, "month", ctx.settings.pay_limits_toman
        )
        if comp and comp["currency"] == "IRR"
        else None,
        "amount_hidden": not show_amount,
        "benefits": offer.benefits,
        "start_date": offer.start_date,
        "employment_type": offer.employment_type,
        "probation_months": offer.probation_months,
        "expires_at": offer.expires_at,
        "version": offer.version,
        "approved_version": offer.approved_version,
        "document_url": await download_url(ctx, offer) if show_amount and with_document else None,
        "doc_hash": offer.doc_hash if show_amount else None,
        "sent_at": offer.sent_at,
        "responded_at": offer.responded_at,
        "decline_reason_code": offer.decline_reason_code,
        "acceptance": offer.acceptance if show_amount else None,
        "approval": {
            "id": approval.id,
            "status": approval.status,
            "approver_ids": approval.approver_ids,
            "decisions": approval.decisions,
            "can_decide": approval.status == "pending"
            and ctx.principal.sub in approval.approver_ids
            and not decided_already(approval, ctx.principal.sub),
            "steps": await steps_view(ctx, approval, rounds),
            **await approvals.state(ctx, approval),
        }
        if approval
        else None,
        "preview_html": offer.rendered_html if show_amount else None,
        "created_at": offer.created_at,
    }
