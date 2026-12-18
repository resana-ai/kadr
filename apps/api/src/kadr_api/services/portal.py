from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select

from kadr_api.context import Ctx, tenant_ctx
from kadr_api.domain.lifecycle import PORTAL_STATUS, StageCategory
from kadr_api.domain.notifications import job_name, notice
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Application,
    Candidate,
    CandidateContact,
    CandidateFile,
    DsrTask,
    HiringTeamMember,
    Interview,
    Job,
    Location,
    Offer,
    Org,
    PortalToken,
    ReviewRequest,
    SchedulingLink,
    SelfId,
    Stage,
)
from kadr_api.services import interviews as interview_service
from kadr_api.services import offers as offer_service
from kadr_api.services.applications import reopen, withdraw
from kadr_api.services.authz import role
from kadr_api.services.candidates import (
    attach_contacts,
    contacts_of,
    delivery_contacts,
    get_candidate,
)
from kadr_api.services.crypto import seal
from kadr_api.services.messaging import message_candidate, token_hash
from kadr_common.ids import new_id
from kadr_common.jalali import format_datetime
from kadr_common.platform import PlatformError
from kadr_common.text import first_name, mask_email, mask_phone, normalize_email, normalize_phone

REVIEW_SLA = timedelta(days=7)


async def resolve(session: Any, token: str) -> tuple[PortalToken, Application]:
    row = await session.scalar(
        select(PortalToken).where(PortalToken.token_hash == token_hash(token))
    )
    if row is None or row.revoked_at is not None:
        raise ProblemError(410, "portal-link-expired")
    app = await session.get(Application, row.application_id)
    if app is None:
        raise ProblemError(410, "portal-link-expired")
    return row, app


def check_expiry(ctx: Ctx, row: PortalToken) -> None:
    if ctx.now > row.expires_at:
        raise ProblemError(410, "portal-link-expired")
    row.last_used_at = ctx.now


async def status_view(ctx: Ctx, app: Application) -> dict[str, Any]:
    job = await ctx.session.get(Job, app.job_id)
    stage = await ctx.session.get(Stage, app.stage_id)
    org = await ctx.session.get(Org, ctx.tenant)
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    if not (job is not None and stage is not None):
        raise RuntimeError("invariant violated")
    category = StageCategory(stage.category)
    simple = PORTAL_STATUS[category]
    if app.status in ("rejected", "withdrawn", "hired"):
        simple = "result"
    elif app.status == "rejection_scheduled":
        simple = "reviewing"
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.application_id == app.id, Interview.status.in_(["proposed", "scheduled"])
            )
        )
    ).all()
    upcoming = []
    for interview in interviews:
        location = (
            await ctx.session.get(Location, interview.location_id)
            if interview.location_id
            else None
        )
        upcoming.append(
            {
                "id": interview.id,
                "kind": interview.kind,
                "status": interview.status,
                "starts_at": interview.starts_at,
                "label": format_datetime(interview.starts_at, app.locale)
                if interview.starts_at
                else None,
                "meeting_url": interview.meeting_url,
                "location": {
                    "name": location.name,
                    "address": location.address,
                    "map_url": location.map_url,
                }
                if location
                else None,
                "can_reschedule": interview.reschedule_count
                < interview_service.MAX_CANDIDATE_RESCHEDULES
                and (
                    interview.starts_at is None
                    or interview.starts_at - ctx.now >= interview_service.RESCHEDULE_CUTOFF
                ),
                "reschedules_left": interview_service.MAX_CANDIDATE_RESCHEDULES
                - interview.reschedule_count,
            }
        )
    offer = await ctx.session.scalar(
        select(Offer).where(
            Offer.application_id == app.id,
            Offer.status.in_(["sent", "accepted", "declined", "expired"]),
        )
    )
    review = await ctx.session.scalar(
        select(ReviewRequest)
        .where(ReviewRequest.application_id == app.id)
        .order_by(ReviewRequest.created_at.desc())
    )
    steps = ["received", "reviewing", "interview", "offer", "result"]
    return {
        "application_id": app.id,
        "org": {
            "name": (org.name_en or org.name)
            if org and app.locale == "en"
            else (org.name if org else ""),
            "logo_url": org.logo_url if org else None,
        },
        "locale": app.locale,
        "job": {"title": job.title, "slug": job.slug},
        "candidate": {"first_name": first_name(candidate.name) if candidate else ""},
        "status": simple,
        "steps": steps,
        "step_index": steps.index(simple),
        "outcome": {"hired": "hired", "rejected": "not_selected", "withdrawn": "withdrawn"}.get(
            app.status
        )
        if simple == "result"
        else None,
        "applied_at": app.applied_at,
        "interviews": upcoming,
        "offer": {"id": offer.id, "status": offer.status, "expires_at": offer.expires_at}
        if offer
        else None,
        "review_request": {
            "status": review.status,
            "due_at": review.due_at,
            "outcome": review.outcome,
        }
        if review
        else None,
        "can_request_review": app.status == "rejected"
        and (review is None or review.status == "resolved"),
        "can_withdraw": app.status in ("active", "rejection_scheduled"),
        "ai_notice": AI_NOTICE["en" if app.locale == "en" else "fa"],
        "self_id_open": not app.self_id_submitted,
    }


async def scheduling(ctx: Ctx, app: Application) -> dict[str, Any]:
    interview = await ctx.session.scalar(
        select(Interview)
        .where(Interview.application_id == app.id, Interview.status == "proposed")
        .order_by(Interview.created_at.desc())
    )
    if interview is None:
        return {"interview": None, "slots": []}
    link = await ctx.session.scalar(
        select(SchedulingLink)
        .where(SchedulingLink.interview_id == interview.id)
        .order_by(SchedulingLink.created_at.desc())
    )
    if link is None:
        return {"interview": None, "slots": []}
    expired = ctx.now > link.expires_at
    taken = await interview_service.busy_map(
        ctx, interview.interviewers, ctx.now, ctx.now + timedelta(days=30), exclude=interview.id
    )
    gap = timedelta(minutes=15)
    free = []
    for slot in link.slots:
        start, end = datetime.fromisoformat(slot["start"]), datetime.fromisoformat(slot["end"])
        if start <= ctx.now:
            continue
        if any(
            not (end + gap <= b0 or start >= b1 + gap)
            for spans in taken.values()
            for b0, b1 in spans
        ):
            continue
        free.append({**slot, "label": format_datetime(start, app.locale)})
    return {
        "interview": {
            "id": interview.id,
            "kind": interview.kind,
            "duration_min": interview.duration_min,
            "link_id": link.id,
        },
        "expires_at": link.expires_at,
        "expired": expired,
        "slots": [] if expired else free,
        "timezone": "Asia/Tehran",
    }


async def book(ctx: Ctx, app: Application, slot_id: str) -> dict[str, Any]:
    interview = await ctx.session.scalar(
        select(Interview)
        .where(Interview.application_id == app.id, Interview.status == "proposed")
        .order_by(Interview.created_at.desc())
    )
    if interview is None:
        raise not_found("interview")
    link = await ctx.session.scalar(
        select(SchedulingLink)
        .where(SchedulingLink.interview_id == interview.id)
        .order_by(SchedulingLink.created_at.desc())
    )
    if link is None:
        raise not_found("scheduling link")
    booked = await interview_service.book(ctx, interview, link, slot_id)
    if not (booked.starts_at is not None):
        raise RuntimeError("invariant violated")
    return {
        "interview_id": booked.id,
        "starts_at": booked.starts_at,
        "label": format_datetime(booked.starts_at, app.locale),
        "ics_url": f"/v1/public/interviews/{booked.id}.ics",
    }


async def my_interview(ctx: Ctx, app: Application, interview_id: str) -> Interview:
    interview = await ctx.session.get(Interview, interview_id)
    if interview is None or interview.application_id != app.id:
        raise not_found("interview")
    return interview


AI_NOTICE = {
    "fa": "هوش مصنوعی کمک می‌کند رزومه‌ی شما خوانده و با شرایط آگهی مقایسه شود؛ تصمیم همیشه با انسان است.",
    "en": "An AI assistant helps read résumés and match them to the requirements; a person always makes the decision.",
}

DECLINE_REASONS = {
    "accepted_other_offer": ("پیشنهاد دیگری را پذیرفتم", "I accepted another offer"),
    "compensation": ("حقوق و مزایا", "Compensation and benefits"),
    "location": ("محل کار", "Work location"),
    "personal": ("دلیل شخصی", "Personal reasons"),
    "other": ("سایر", "Other"),
}


async def otp_destination(ctx: Ctx, emails: list[str], phones: list[str]) -> tuple[str, str] | None:
    if phones and await ctx.platform.channel_available("sms"):
        return phones[0], "sms"
    if emails:
        return emails[0], "email"
    if phones:
        return phones[0], "sms"
    return None


def masked(destination: str, channel: str) -> str:
    return mask_phone(destination) if channel == "sms" else mask_email(destination)


async def offer_view(ctx: Ctx, app: Application) -> dict[str, Any]:
    offer = await ctx.session.scalar(
        select(Offer)
        .where(
            Offer.application_id == app.id,
            Offer.status.in_(["sent", "accepted", "declined", "expired", "withdrawn"]),
        )
        .order_by(Offer.created_at.desc())
    )
    if offer is None:
        raise not_found("offer")
    if offer.status == "sent" and ctx.now > offer.expires_at:
        offer.status = "expired"
    comp = offer_service.compensation(ctx, offer)
    emails, phones = await delivery_contacts(ctx.session, app.candidate_id)
    destination = await otp_destination(ctx, emails, phones)
    english = app.locale == "en"
    return {
        "id": offer.id,
        "status": offer.status,
        "html": offer.rendered_html,
        "document_url": await offer_service.download_url(ctx, offer),
        "doc_hash": offer.doc_hash,
        "salary": {"amount": comp["amount"], "currency": comp["currency"]},
        "start_date": offer.start_date,
        "expires_at": offer.expires_at,
        "expires_label": format_datetime(offer.expires_at, app.locale),
        "otp_destination": masked(*destination) if destination else None,
        "decline_reasons": [
            {"code": code, "label": labels[1] if english else labels[0]}
            for code, labels in DECLINE_REASONS.items()
        ],
    }


async def request_offer_otp(ctx: Ctx, app: Application) -> dict[str, Any]:
    offer = await ctx.session.scalar(
        select(Offer).where(Offer.application_id == app.id, Offer.status == "sent")
    )
    if offer is None or ctx.now > offer.expires_at:
        raise ProblemError(410, "offer-closed")
    emails, phones = await delivery_contacts(ctx.session, app.candidate_id, required=True)
    picked = await otp_destination(ctx, emails, phones)
    if picked is None:
        raise conflict("no contact to send a verification code to")
    destination, channel = picked
    otp = await ctx.platform.send_otp(
        destination=destination,
        channel=channel,
        purpose="offer_accept",
        bind_hash=offer.doc_hash or "",
    )
    return {
        "otp_id": otp.otp_id,
        "expires_at": otp.expires_at,
        "destination": masked(destination, channel),
    }


async def accept_offer(
    ctx: Ctx,
    app: Application,
    *,
    otp_id: str,
    code: str,
    ip: str,
    onboarding_consent: bool = False,
) -> dict[str, Any]:
    offer = await ctx.session.scalar(
        select(Offer).where(Offer.application_id == app.id, Offer.status == "sent")
    )
    if offer is None:
        raise ProblemError(410, "offer-closed")
    try:
        verification = await ctx.platform.verify_otp(otp_id, code)
    except PlatformError as exc:
        raise ProblemError(400, "otp-invalid") from exc
    if not verification.verified or verification.bound_hash != offer.doc_hash:
        raise ProblemError(400, "otp-invalid", "the code does not match this offer document")
    job = await ctx.session.get(Job, app.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    await offer_service.accept(
        ctx,
        offer,
        app,
        job,
        via="portal",
        otp_ref=otp_id,
        ip=ip,
        onboarding_consent=onboarding_consent,
    )
    return {"status": "accepted", "start_date": offer.start_date}


async def decline_offer(ctx: Ctx, app: Application, reason_code: str | None) -> dict[str, Any]:
    offer = await ctx.session.scalar(
        select(Offer).where(Offer.application_id == app.id, Offer.status == "sent")
    )
    if offer is None:
        raise ProblemError(410, "offer-closed")
    job = await ctx.session.get(Job, app.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    await offer_service.decline(ctx, offer, app, job, reason_code=reason_code, via="portal")
    return {"status": "declined"}


async def candidate_withdraw(ctx: Ctx, app: Application) -> dict[str, Any]:
    job = await ctx.session.get(Job, app.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    await withdraw(ctx, app, job, by_candidate=True)
    await message_candidate(ctx, app, "withdrawn", channels=("email",))
    return {"status": "withdrawn"}


async def request_human_review(ctx: Ctx, app: Application, reason: str | None) -> dict[str, Any]:
    open_request = await ctx.session.scalar(
        select(ReviewRequest).where(
            ReviewRequest.application_id == app.id, ReviewRequest.status != "resolved"
        )
    )
    if open_request is not None:
        return {"status": open_request.status, "due_at": open_request.due_at}
    job = await ctx.session.get(Job, app.job_id)
    if not (job is not None):
        raise RuntimeError("invariant violated")
    team = (
        await ctx.session.scalars(select(HiringTeamMember).where(HiringTeamMember.job_id == job.id))
    ).all()
    decider = app.rejected_by
    candidates = [
        m.user_id
        for m in team
        if m.user_id != decider
        and m.role_in_job in ("owner_recruiter", "recruiter", "hiring_manager")
    ]
    reviewer = candidates[0] if candidates else job.owner_id
    row = ReviewRequest(
        id=new_id("rr"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        reason=(reason or "")[:2000] or None,
        status="assigned" if reviewer else "open",
        reviewer_id=reviewer,
        previous_decider_id=decider,
        due_at=ctx.now + REVIEW_SLA,
        reminders_sent=[],
    )
    ctx.session.add(row)
    ctx.notify(
        [reviewer, job.owner_id],
        "review_request",
        notice("review_requested", job=job_name(job)),
        link=f"/applications/{app.id}",
    )
    ctx.activity(
        "review_request.created",
        application_id=app.id,
        job_id=job.id,
        ref=row.id,
        actor={"type": "candidate", "id": app.candidate_id},
    )
    ctx.audit("review_request.created", app.id)
    return {"status": row.status, "due_at": row.due_at}


async def request_data(
    ctx: Ctx, app: Application, *, kind: str, otp_id: str | None, code: str | None
) -> dict[str, Any]:
    emails, phones = await delivery_contacts(ctx.session, app.candidate_id, required=True)
    if not otp_id or not code:
        picked = await otp_destination(ctx, emails, phones)
        if picked is None:
            raise conflict("no contact to send a verification code to")
        destination, channel = picked
        otp = await ctx.platform.send_otp(
            destination=destination, channel=channel, purpose=f"dsr_{kind}", bind_hash=app.id
        )
        return {
            "status": "otp_sent",
            "otp_id": otp.otp_id,
            "destination": masked(destination, channel),
        }
    try:
        check = await ctx.platform.verify_otp(otp_id, code)
    except PlatformError as exc:
        raise ProblemError(400, "otp-invalid") from exc
    if not check.verified or check.bound_hash != app.id:
        raise ProblemError(400, "otp-invalid")
    task = DsrTask(
        id=new_id("dsr"),
        tenant_id=ctx.tenant,
        kind=kind,
        subject={"emails": emails, "phones": phones, "candidate_id": app.candidate_id},
        matched_candidate_ids=[app.candidate_id],
        status="open",
        due_at=ctx.now + timedelta(hours=72),
        result={},
        source="portal",
    )
    ctx.session.add(task)
    ctx.audit("dsr.requested", app.candidate_id, {"kind": kind, "source": "portal"})
    return {"status": "received", "due_at": task.due_at, "dsr_id": task.id}


async def update_contact(ctx: Ctx, app: Application, data: dict[str, Any]) -> dict[str, Any]:
    changed = []
    for kind, raw in (("email", data.get("email")), ("phone", data.get("phone"))):
        if not raw:
            continue
        value = normalize_email(str(raw)) if kind == "email" else normalize_phone(str(raw))
        if value is None:
            raise ProblemError(422, "validation-error", f"invalid {kind}", field=kind)
        candidate = await get_candidate(ctx, app.candidate_id)
        emails, phones = await contacts_of(ctx, candidate.id)
        if value not in (emails if kind == "email" else phones):
            await attach_contacts(
                ctx,
                candidate,
                [value] if kind == "email" else [],
                [value] if kind == "phone" else [],
                claim=True,
            )
            changed.append(kind)
    if data.get("resume_upload_id"):
        f = CandidateFile(
            id=new_id("file"),
            tenant_id=ctx.tenant,
            candidate_id=app.candidate_id,
            application_id=app.id,
            core_file_id=str(data["resume_upload_id"]),
            name=str(data.get("resume_name") or "resume"),
            content_type=str(data.get("resume_type") or "application/pdf"),
            kind="resume",
            parse_status="pending",
        )
        ctx.session.add(f)
        app.resume_file_id = f.id
        app.intake_status = "pending"
        ctx.command(
            "intake_items",
            app.id,
            {
                "command": "process_file",
                "application_id": app.id,
                "file_id": f.id,
                "core_file_id": f.core_file_id,
                "source": "portal",
            },
        )
        changed.append("resume")
    ctx.activity(
        "candidate.contact_updated",
        application_id=app.id,
        job_id=app.job_id,
        actor={"type": "candidate", "id": app.candidate_id},
        meta={"changed": changed},
    )
    return {"updated": changed}


async def self_identify(ctx: Ctx, app: Application, data: dict[str, Any]) -> dict[str, Any]:
    if app.self_id_submitted:
        return {"status": "already_submitted"}
    payload = {k: str(v) for k, v in data.items() if k in ("gender", "age_band") and v}
    if not payload:
        return {"status": "skipped"}
    ctx.session.add(
        SelfId(
            id=new_id("sid"),
            tenant_id=ctx.tenant,
            application_id=app.id,
            job_id=app.job_id,
            payload=seal(ctx.tenant, payload),
            consent_ref=new_id("evt"),
            created_at=ctx.now,
        )
    )
    app.self_id_submitted = True
    return {"status": "recorded"}


async def resend_links(ctx: Ctx, contact: str) -> int:
    email = normalize_email(contact)
    phone = normalize_phone(contact)
    if not email and not phone:
        return 0
    rows = (
        await ctx.session.scalars(
            select(CandidateContact).where(
                CandidateContact.value_normalized == (email or phone),
                CandidateContact.kind == ("email" if email else "phone"),
            )
        )
    ).all()
    sent = 0
    for contact_row in rows:
        apps = (
            await ctx.session.scalars(
                select(Application).where(
                    Application.candidate_id == contact_row.candidate_id,
                    Application.tenant_id == contact_row.tenant_id,
                )
            )
        ).all()
        for app in apps[:5]:
            local = await tenant_ctx(ctx.request, ctx.session, contact_row.tenant_id, ctx.platform)
            emails, phones = await delivery_contacts(local.session, app.candidate_id)
            if contact_row.value_normalized not in (emails if email else phones):
                continue
            queued = await message_candidate(
                local, app, "portal_link", channels=("email",) if email else ("sms",)
            )
            sent += int(bool(queued))
    return sent


async def resolve_review(
    ctx: Ctx, request_id: str, *, outcome: str, resolution: str
) -> ReviewRequest:
    row = await ctx.session.get(ReviewRequest, request_id)
    if row is None:
        raise not_found("review request")
    if (
        row.reviewer_id
        and row.reviewer_id != ctx.principal.sub
        and role(ctx).value not in ("owner", "admin")
    ):
        raise ProblemError(403, "forbidden", "only the assigned reviewer resolves this request")
    row.status = "resolved"
    row.outcome = outcome
    row.resolution = resolution
    row.resolved_at = ctx.now
    app = await ctx.session.get(Application, row.application_id)
    if not (app is not None):
        raise RuntimeError("invariant violated")
    result_text = {
        "upheld": {
            "en": "After the review, the earlier decision stands.",
            "fa": "دوباره بررسی کردیم و نتیجه همان است.",
        },
        "reopened": {
            "en": "After the review, your application is back under consideration.",
            "fa": "دوباره بررسی کردیم و درخواستتان را ادامه می‌دهیم.",
        },
    }.get(outcome, resolution)
    await message_candidate(
        ctx,
        app,
        "review_result",
        channels=("email",),
        extra={
            "review": {"result": result_text},
            "reviewer": {
                "role": {
                    "en": "another member of the hiring team",
                    "fa": "یک نفر دیگر از تیم استخدام",
                }
            },
        },
    )
    ctx.activity(
        "review_request.resolved",
        application_id=app.id,
        job_id=app.job_id,
        ref=row.id,
        meta={"outcome": outcome},
    )
    ctx.audit("review_request.resolved", app.id, {"outcome": outcome})
    if outcome == "reopened" and app.status in ("rejected", "withdrawn"):
        job = await ctx.session.get(Job, app.job_id)
        if not (job is not None):
            raise RuntimeError("invariant violated")
        await reopen(
            ctx,
            app,
            job,
            None,
            {
                "en": "Hi {{candidate.first_name}}, your application is under review again.",
                "fa": "{{candidate.first_name}} عزیز، بررسی درخواست شما را ادامه می‌دهیم.",
            },
            None,
        )
    return row
