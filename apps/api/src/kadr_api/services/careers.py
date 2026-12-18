import hashlib
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from kadr_api.context import Ctx
from kadr_api.domain.lifecycle import JobStatus, PostingMode, PostingStatus
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Application,
    ApplicationForm,
    CandidateContact,
    CandidateFile,
    CareersSite,
    Department,
    Job,
    JobPosting,
    Location,
    Org,
    Referral,
    TrackingClick,
)
from kadr_api.services import authz, captcha
from kadr_api.services.allowance import checked_plan
from kadr_api.services.applications import create_application
from kadr_api.services.candidates import upsert_candidate
from kadr_api.services.messaging import message_candidate, token_hash, usable_channels
from kadr_api.services.org import settings_dict
from kadr_common.ids import new_id, new_token
from kadr_common.platform import PlatformError
from kadr_common.text import normalize_email, normalize_phone

MAX_RESUME_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/rtf",
    "text/rtf",
    "text/plain",
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
}
PHONE_DAILY_LIMIT = 3


async def site(ctx: Ctx) -> CareersSite:
    row = await ctx.session.scalar(select(CareersSite).where(CareersSite.tenant_id == ctx.tenant))
    if row is None:
        raise not_found("careers site")
    return row


async def claim(ctx: Ctx, row: CareersSite, field: str, value: str, message: str) -> None:
    try:
        async with ctx.session.begin_nested():
            setattr(row, field, value)
            await ctx.session.flush()
    except IntegrityError as exc:
        raise conflict(message) from exc


async def update_draft(ctx: Ctx, data: dict[str, Any], if_match: str | None) -> CareersSite:
    authz.ensure_org_action(ctx, Action.CAREERS_DRAFT)
    row = await site(ctx)
    if if_match is not None and if_match.strip('"') != str(row.version):
        raise ProblemError(412, "version-conflict", current_version=row.version)
    if "slug" in data and data["slug"] and data["slug"] != row.slug:
        authz.ensure_org_action(ctx, Action.CAREERS_PUBLISH)
        await claim(ctx, row, "slug", str(data["slug"]), "this address is taken")
    draft = {**row.draft, **{k: v for k, v in data.items() if k != "slug"}}
    row.draft = draft
    row.bump()
    ctx.activity("careers.draft_saved")
    return row


async def publish(ctx: Ctx) -> CareersSite:
    authz.ensure_org_action(ctx, Action.CAREERS_PUBLISH)
    row = await site(ctx)
    row.published_version += 1
    row.published = dict(row.draft)
    row.versions = [
        *row.versions[-19:],
        {
            "version": row.published_version,
            "snapshot": row.published,
            "at": ctx.now.isoformat(),
            "by": ctx.principal.sub,
        },
    ]
    row.bump()
    ctx.audit("careers.published", row.id, {"version": row.published_version})
    return row


async def rollback(ctx: Ctx, version: int) -> CareersSite:
    authz.ensure_org_action(ctx, Action.CAREERS_PUBLISH)
    row = await site(ctx)
    snap = next((v for v in row.versions if v["version"] == version), None)
    if snap is None:
        raise not_found("version")
    row.published_version += 1
    row.published = dict(snap["snapshot"])
    row.draft = dict(snap["snapshot"])
    row.versions = [
        *row.versions[-19:],
        {
            "version": row.published_version,
            "snapshot": row.published,
            "at": ctx.now.isoformat(),
            "by": ctx.principal.sub,
            "rollback_of": version,
        },
    ]
    row.bump()
    return row


async def preview_link(ctx: Ctx) -> dict[str, Any]:
    authz.ensure_org_action(ctx, Action.CAREERS_DRAFT)
    row = await site(ctx)
    token = new_token(18)
    row.preview_token_hash = token_hash(token)
    row.preview_expires_at = ctx.now + timedelta(hours=24)
    return {
        "url": f"{ctx.settings.careers_base_url}/c/{row.slug}?preview={token}",
        "expires_at": row.preview_expires_at,
    }


async def add_domain(ctx: Ctx, domain: str) -> CareersSite:
    authz.ensure_org_action(ctx, Action.CAREERS_PUBLISH)
    row = await site(ctx)
    clean = domain.strip().lower().rstrip(".")
    if "." not in clean or "/" in clean:
        raise ProblemError(422, "validation-error", "invalid domain")
    allowed_domains = (await checked_plan(ctx, "custom_domain")).limits["custom_domain"]
    if allowed_domains is not None and allowed_domains < 1:
        raise ProblemError(
            402,
            "plan-limit-reached",
            "custom domains start from the Team plan",
            resource="custom_domain",
        )
    await claim(ctx, row, "custom_domain", clean, "domain already connected to another site")
    row.domain_status = "pending_dns"
    row.bump()
    return row


def domain_instructions(row: CareersSite) -> dict[str, Any]:
    if not row.custom_domain:
        return {}
    proof = hashlib.sha256(f"{row.id}:{row.custom_domain}".encode()).hexdigest()[:24]
    return {
        "domain": row.custom_domain,
        "status": row.domain_status,
        "records": [
            {"type": "CNAME", "name": row.custom_domain, "value": "careers.kadr.resana.ai"},
            {
                "type": "TXT",
                "name": f"_kadr-verify.{row.custom_domain}",
                "value": f"kadr-verify={proof}",
            },
        ],
        "tls": "automatic after DNS verification (ACME)",
    }


async def resolve_site(ctx_session: Any, slug: str | None, host: str | None) -> CareersSite:
    stmt = select(CareersSite)
    if host:
        stmt = stmt.where(
            CareersSite.custom_domain == host.lower(), CareersSite.domain_status == "active"
        )
    else:
        stmt = stmt.where(CareersSite.slug == slug)
    row: CareersSite | None = await ctx_session.scalar(stmt)
    if row is None or row.suspended:
        raise not_found("careers site")
    return row


def site_payload(row: CareersSite, org: Org | None, *, preview: bool = False) -> dict[str, Any]:
    config = row.draft if preview else (row.published or row.draft)
    return {
        "slug": row.slug,
        "org": {
            "name": org.name if org else row.slug,
            "name_en": org.name_en if org else None,
            "logo_url": (config.get("theme") or {}).get("logo_url")
            or (org.logo_url if org else None),
            "verified": bool(org and org.verified),
        },
        "config": config,
        "published_version": row.published_version,
        "custom_domain": row.custom_domain if row.domain_status == "active" else None,
    }


def job_card(job: Job, dep: str | None, loc: Location | None) -> dict[str, Any]:
    return {
        "id": job.id,
        "slug": job.slug,
        "title": job.title,
        "title_en": job.title_en,
        "department": dep,
        "city": (loc.city if loc else None) or job.city,
        "remote_type": job.remote_type,
        "employment_type": job.employment_type,
        "published_at": job.published_at,
        "accepting": job.status == JobStatus.OPEN,
        "salary": _salary(job),
    }


def _salary(job: Job) -> dict[str, Any] | None:
    if not job.salary_visible or not (job.salary_min or job.salary_max):
        return None
    return {
        "min": {"amount": job.salary_min, "currency": job.salary_currency}
        if job.salary_min
        else None,
        "max": {"amount": job.salary_max, "currency": job.salary_currency}
        if job.salary_max
        else None,
        "period": job.salary_period,
    }


async def public_jobs(session: Any, tenant_id: str) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(Job)
                .join(
                    JobPosting,
                    (JobPosting.job_id == Job.id) & (JobPosting.mode == PostingMode.CAREERS),
                )
                .where(
                    Job.tenant_id == tenant_id,
                    Job.status.in_([JobStatus.OPEN, JobStatus.PAUSED]),
                    Job.confidential.is_(False),
                    JobPosting.status == PostingStatus.PUBLISHED,
                )
                .order_by(Job.published_at.desc())
            )
        )
        .scalars()
        .all()
    )
    deps = {
        d.id: d.name
        for d in (
            await session.scalars(select(Department).where(Department.tenant_id == tenant_id))
        ).all()
    }
    locs = {
        loc.id: loc
        for loc in (
            await session.scalars(select(Location).where(Location.tenant_id == tenant_id))
        ).all()
    }
    return [
        job_card(j, deps.get(j.department_id or ""), locs.get(j.location_id or "")) for j in rows
    ]


async def public_job(
    session: Any,
    tenant_id: str,
    job_ref: str,
    careers_base: str,
    site_slug: str,
    resana_base: str | None = None,
) -> dict[str, Any]:
    job = await session.scalar(
        select(Job).where(Job.tenant_id == tenant_id, (Job.slug == job_ref) | (Job.id == job_ref))
    )
    if (
        job is None
        or job.confidential
        or job.status in (JobStatus.DRAFT, JobStatus.PENDING_APPROVAL)
    ):
        raise not_found("job")
    careers_live = await session.scalar(
        select(JobPosting.id).where(
            JobPosting.job_id == job.id,
            JobPosting.mode == PostingMode.CAREERS,
            JobPosting.status == PostingStatus.PUBLISHED,
        )
    )
    closed = (
        job.status in (JobStatus.CLOSED, JobStatus.FILLED, JobStatus.ARCHIVED) or not careers_live
    )
    dep = await session.get(Department, job.department_id) if job.department_id else None
    loc = await session.get(Location, job.location_id) if job.location_id else None
    org = await session.get(Org, tenant_id)
    form = await session.get(ApplicationForm, job.id)
    others = (
        []
        if not closed
        else [j for j in await public_jobs(session, tenant_id) if j["id"] != job.id][:6]
    )
    questions = [
        {
            k: v
            for k, v in q.items()
            if k in ("id", "type", "label_fa", "label_en", "options", "required")
        }
        for q in (form.questions if form else [])
    ]
    url = f"{careers_base}/c/{site_slug}/jobs/{job.slug}"
    marketplace_ref = await session.scalar(
        select(JobPosting.external_ref).where(
            JobPosting.job_id == job.id,
            JobPosting.mode == PostingMode.RESANA,
            JobPosting.status == PostingStatus.PUBLISHED,
        )
    )
    resana_url = (
        f"{resana_base.rstrip('/')}/jobs/{marketplace_ref}"
        if marketplace_ref and resana_base and not closed
        else None
    )
    return {
        **job_card(job, dep.name if dep else None, loc),
        "description_fa": job.description_fa,
        "description_en": job.description_en,
        "headcount": job.headcount,
        "status": "closed" if closed else ("paused" if job.status == JobStatus.PAUSED else "open"),
        "org": {
            "name": org.name if org else "",
            "name_en": org.name_en if org else None,
            "logo_url": org.logo_url if org else None,
            "verified": bool(org and org.verified),
        },
        "resana_url": resana_url,
        "form": {
            "fields": form.fields if form else [],
            "questions": questions,
            "self_id_enabled": bool(form and form.self_id_enabled),
        },
        "other_jobs": others,
        "url": url,
        "json_ld": json_ld(job, org, loc, url) if not closed else None,
    }


APPLY_REPLIES: dict[str, str] = {
    "en": (
        "We received your application. The link to follow it goes to the contact details you gave;"
        " one mobile gets at most three links a day for a job."
    ),
    "fa": (
        "درخواست شما رسید. لینک پیگیری به شماره یا ایمیلی که نوشتید می‌رود؛"
        " هر شماره برای هر شغل در روز حداکثر سه لینک می‌گیرد."
    ),
}


def json_ld(
    job: Job, org: Org | None, loc: Location | None, url: str, locale: str = "en"
) -> dict[str, Any]:
    employment = {
        "full_time": "FULL_TIME",
        "part_time": "PART_TIME",
        "contract": "CONTRACTOR",
        "internship": "INTERN",
    }
    data: dict[str, Any] = {
        "@context": "https://schema.org/",
        "@type": "JobPosting",
        "title": (job.title_en or job.title) if locale == "en" else job.title,
        "description": (
            (job.description_en or job.description_fa)
            if locale == "en"
            else (job.description_fa or job.description_en or "")
        ).replace("\n", "<br>"),
        "datePosted": (job.published_at or job.created_at).date().isoformat(),
        "validThrough": ((job.published_at or job.created_at) + timedelta(days=60)).isoformat(),
        "employmentType": employment.get(job.employment_type, "OTHER"),
        "hiringOrganization": {
            "@type": "Organization",
            "name": (org.name_en or org.name if locale == "en" else org.name) if org else "",
            **({"logo": org.logo_url} if org and org.logo_url else {}),
        },
        "directApply": True,
        "url": url,
        "identifier": {"@type": "PropertyValue", "name": org.name if org else "", "value": job.id},
    }
    if job.remote_type == "remote":
        data["jobLocationType"] = "TELECOMMUTE"
        data["applicantLocationRequirements"] = {"@type": "Country", "name": "IR"}
    else:
        data["jobLocation"] = {
            "@type": "Place",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": (loc.city if loc else None) or job.city or "",
                "addressCountry": "IR",
                **({"streetAddress": loc.address} if loc and loc.address else {}),
            },
        }
    if job.salary_visible and (job.salary_min or job.salary_max):
        unit = {"monthly": "MONTH", "hourly": "HOUR", "project": "YEAR"}.get(
            job.salary_period, "MONTH"
        )
        value: dict[str, Any] = {"@type": "QuantitativeValue", "unitText": unit}
        if job.salary_min:
            value["minValue"] = job.salary_min
        if job.salary_max:
            value["maxValue"] = job.salary_max
        data["baseSalary"] = {
            "@type": "MonetaryAmount",
            "currency": job.salary_currency,
            "value": value,
        }
    return data


async def apply(
    ctx: Ctx,
    job: Job,
    data: dict[str, Any],
    *,
    ip: str,
    once: Callable[[str, int], Awaitable[bool]],
) -> tuple[dict[str, Any], int]:
    solution = str(data.get("captcha_token") or "")
    if not captcha.verify(solution) or not await once(captcha.fingerprint(solution), 3600):
        raise ProblemError(400, "captcha-failed")
    if job.status != JobStatus.OPEN:
        raise ProblemError(409, "applications-closed")
    consents = data.get("consents") or {}
    if not consents.get("ai_notice_seen"):
        raise ProblemError(
            422,
            "validation-error",
            "the AI notice must be shown before applying",
            field="consents.ai_notice_seen",
        )
    phone = normalize_phone(str(data.get("phone") or ""))
    email = normalize_email(str(data.get("email") or "")) if data.get("email") else None
    form = await ctx.session.get(ApplicationForm, job.id)
    required = {f["key"] for f in (form.fields if form else []) if f.get("required")}
    if phone is None:
        raise ProblemError(
            422, "validation-error", "a valid mobile number is required", field="phone"
        )
    if "email" in required and not email:
        raise ProblemError(422, "validation-error", "email is required", field="email")
    if "resume" in required and not data.get("resume_upload_id"):
        raise ProblemError(422, "validation-error", "a résumé is required", field="resume")
    name = str(data.get("name") or "").strip()
    if len(name) < 2:
        raise ProblemError(422, "validation-error", "name is required", field="name")
    recent = await ctx.session.scalar(
        select(func.count())
        .select_from(Application)
        .join(CandidateContact, CandidateContact.candidate_id == Application.candidate_id)
        .where(
            Application.job_id == job.id,
            CandidateContact.value_normalized == phone,
            CandidateContact.kind == "phone",
            Application.applied_at >= ctx.now - timedelta(days=1),
        )
    )
    held = int(recent or 0) >= PHONE_DAILY_LIMIT
    questions = {q["id"]: q for q in (form.questions if form else [])}
    answers = []
    for answer in data.get("answers") or []:
        q = questions.get(str(answer.get("question_id")))
        if q is None:
            continue
        answers.append(
            {
                "question_id": q["id"],
                "label": q["label_fa"],
                "value": answer.get("value"),
                "knockout_ref": q.get("knockout_ref"),
            }
        )
    for q in questions.values():
        if q.get("required") and not any(
            a["question_id"] == q["id"] and a["value"] not in (None, "") for a in answers
        ):
            raise ProblemError(
                422, "validation-error", f"question '{q['label_fa']}' is required", field=q["id"]
            )
    posting = None
    if data.get("tracking_code"):
        posting = await ctx.session.scalar(
            select(JobPosting).where(
                JobPosting.tracking_code == data["tracking_code"], JobPosting.job_id == job.id
            )
        )
    if posting is None:
        posting = await ctx.session.scalar(
            select(JobPosting).where(
                JobPosting.job_id == job.id, JobPosting.mode == PostingMode.CAREERS
            )
        )
    candidate, _ = await upsert_candidate(
        ctx,
        name=name,
        emails=[email] if email else [],
        phones=[phone],
        city=data.get("city"),
        links=[str(x) for x in (data.get("links") or []) if x],
        source="form",
        entered_by_applicant=True,
    )
    if consents.get("talent_pool"):
        candidate.talent_pool_opt_in = True
        candidate.talent_pool_until = ctx.now + timedelta(days=730)
    channel = posting.channel.split(":")[0] if posting else "careers"
    app, _ = await create_application(
        ctx,
        candidate=candidate,
        job=job,
        source_type="careers",
        source_channel=channel,
        posting_id=posting.id if posting else None,
        answers=answers,
        cover_letter=data.get("cover_letter"),
        intake_status="pending" if data.get("resume_upload_id") else "complete",
        referrer_user_id=None,
        locale="fa" if data.get("locale") == "fa" else "en",
    )
    if data.get("referral_code"):
        ref = await ctx.session.scalar(
            select(Referral).where(
                Referral.link_code == data["referral_code"], Referral.job_id == job.id
            )
        )
        if ref is not None:
            app.referrer_user_id = ref.referrer_user_id
            app.source_type = "referral"
            ctx.session.add(
                Referral(
                    id=new_id("ref"),
                    tenant_id=ctx.tenant,
                    job_id=job.id,
                    referrer_user_id=ref.referrer_user_id,
                    candidate_id=candidate.id,
                    application_id=app.id,
                    status="applied",
                    source="kadr_link",
                )
            )
    spam = sum(1 for a in answers if isinstance(a.get("value"), str) and "http" in a["value"]) > 2
    app.spam_suspected = app.spam_suspected or spam or held
    app.needs_review = app.needs_review or held
    if data.get("resume_upload_id"):
        file_row = CandidateFile(
            id=new_id("file"),
            tenant_id=ctx.tenant,
            candidate_id=candidate.id,
            application_id=app.id,
            core_file_id=str(data["resume_upload_id"]),
            name=str(data.get("resume_name") or "resume"),
            content_type=str(data.get("resume_type") or "application/pdf"),
            size=int(data.get("resume_size") or 0),
            kind="resume",
            parse_status="pending",
        )
        ctx.session.add(file_row)
        app.resume_file_id = file_row.id
        ctx.command(
            "intake_items",
            app.id,
            {
                "command": "process_file",
                "application_id": app.id,
                "file_id": file_row.id,
                "core_file_id": file_row.core_file_id,
                "source": "careers",
            },
        )
    ctx.activity(
        "consent.recorded",
        application_id=app.id,
        job_id=job.id,
        actor={"type": "candidate", "id": candidate.id},
        meta={
            "ai_notice_seen": True,
            "talent_pool": bool(consents.get("talent_pool")),
            "ip_hash": hashlib.sha256(ip.encode()).hexdigest()[:16],
        },
    )
    if posting is not None:
        posting.applies += 1
    if not data.get("resume_upload_id"):
        await mark_received(ctx, app)
    settings = await settings_dict(ctx)
    channels: tuple[str, ...] = ("sms",)
    kind = "portal_link"
    if job.auto_ack and settings.get("auto_ack", True):
        kind, channels = "ack", ("sms", "email")
    if not held:
        await message_candidate(ctx, app, kind, channels=channels)
    if job.owner_id:
        ctx.notify(
            [job.owner_id],
            "new_application",
            notice("new_application", job=job_name(job)),
            link=f"/jobs/{job.id}/pipeline",
        )
    sent_via = await usable_channels(ctx, channels, has_email=bool(email), has_phone=True)
    body = {
        "application_id": app.id,
        "status": "received",
        "portal_link_sent_via": sorted(sent_via),
        "message": APPLY_REPLIES["fa" if app.locale == "fa" else "en"],
    }
    return body, 201


async def mark_received(ctx: Ctx, app: Application, duplicate_of: str | None = None) -> None:
    app.intake_status = "complete" if app.intake_status == "pending" else app.intake_status
    ctx.emit(
        "kadr.application.received",
        {
            "application_id": app.id,
            "candidate_id": app.candidate_id,
            "job_id": app.job_id,
            "source": {"type": app.source_type, "channel": app.source_channel},
            "resana_application_id": app.resana_application_id,
            "duplicate_of": duplicate_of,
        },
    )


async def track_click(ctx: Ctx, code: str, visitor: str) -> dict[str, Any]:
    posting = await ctx.session.scalar(select(JobPosting).where(JobPosting.tracking_code == code))
    if posting is None:
        raise not_found("tracking code")
    job = await ctx.session.get(Job, posting.job_id)
    site_row = await ctx.session.scalar(
        select(CareersSite).where(CareersSite.tenant_id == posting.tenant_id)
    )
    if job is None or site_row is None:
        raise not_found("job")
    ctx.session.add(
        TrackingClick(
            id=new_id("clk"),
            tenant_id=posting.tenant_id,
            posting_id=posting.id,
            visitor_hash=hashlib.sha256(visitor.encode()).hexdigest(),
            at=ctx.now,
        )
    )
    posting.clicks += 1
    return {
        "redirect": f"{ctx.settings.careers_base_url}/c/{site_row.slug}/jobs/{job.slug}?t={code}",
        "site": site_row.slug,
        "job_slug": job.slug,
        "tracking_code": code,
        "cookie_days": 30,
    }


def upload_problem(exc: PlatformError) -> ProblemError:
    if exc.status == 413:
        return ProblemError(413, "file-too-large", "résumés up to 10 MB are accepted")
    if 400 <= exc.status < 500:
        return ProblemError(
            415, "unsupported-file", "PDF, Word, RTF, text or an image of the résumé"
        )
    return ProblemError(503, "platform-unavailable")


async def create_upload(ctx: Ctx, job: Job, data: dict[str, Any]) -> dict[str, Any]:
    if job.status != JobStatus.OPEN:
        raise ProblemError(409, "applications-closed")
    size = int(data.get("size") or 0)
    content_type = str(data.get("content_type") or "")
    if size <= 0 or size > MAX_RESUME_BYTES:
        raise ProblemError(415, "unsupported-file", "résumés up to 10 MB are accepted")
    if content_type not in ALLOWED_TYPES:
        raise ProblemError(
            415, "unsupported-file", "PDF, Word, RTF, text or an image of the résumé"
        )
    try:
        ticket = await ctx.platform.create_upload(
            job.tenant_id,
            name=str(data.get("name") or "resume"),
            content_type=content_type,
            size=size,
        )
    except PlatformError as exc:
        raise upload_problem(exc) from exc
    return {
        "upload_id": ticket.file_id,
        "upload_url": ticket.upload_url,
        "expires_at": ticket.expires_at,
        "part_size": ticket.part_size,
    }
