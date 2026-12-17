from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from kadr_api.context import Ctx, PublicSession, system_principal, tenant_ctx
from kadr_api.errors import ProblemError, not_found
from kadr_api.middleware import Limit, client_ip
from kadr_api.models import CareersSite, Interview, Job, JobPosting, Org
from kadr_api.services import captcha, careers, feeds, portal
from kadr_api.services import interviews as interview_service
from kadr_api.services.messaging import token_hash
from kadr_api.settings import get_settings
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1/public", tags=["public"])


@router.get("/captcha")
async def captcha_challenge(mode: str = "work", locale: str = "en") -> dict[str, Any]:
    if mode == "text":
        text = captcha.issue_text("fa" if locale == "fa" else "en")
        return {
            "mode": "text",
            "token": text.token,
            "question": text.question,
            "expires_at": text.expires_at,
        }
    challenge = captcha.issue()
    return {
        "mode": "work",
        "token": challenge.token,
        "difficulty": challenge.difficulty,
        "expires_at": challenge.expires_at,
        "algorithm": "sha256-leading-zero-bits",
    }


@router.get("/sites")
async def sites(session: PublicSession) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(CareersSite, Org)
            .join(Org, Org.id == CareersSite.tenant_id)
            .where(CareersSite.published_version > 0, CareersSite.suspended.is_(False))
            .order_by(CareersSite.slug)
        )
    ).all()
    return {
        "items": [
            {
                "slug": site.slug,
                "custom_domain": site.custom_domain if site.domain_status == "active" else None,
                "updated_at": site.updated_at,
                "org": {
                    "name": org.name,
                    "name_en": org.name_en,
                    "logo_url": (site.published.get("theme") or {}).get("logo_url") or org.logo_url,
                    "verified": org.verified,
                },
            }
            for site, org in rows
        ]
    }


@router.get("/sites/{slug}")
async def site(slug: str, session: PublicSession, preview: str | None = None) -> dict[str, Any]:
    row = await careers.resolve_site(session, slug, None)
    org = await session.get(Org, row.tenant_id)
    is_preview = bool(
        preview
        and row.preview_token_hash == token_hash(preview)
        and row.preview_expires_at is not None
        and row.preview_expires_at > datetime.now(UTC)
    )
    return careers.site_payload(row, org, preview=is_preview)


@router.get("/hosts/{host}")
async def site_by_host(host: str, session: PublicSession) -> dict[str, Any]:
    row = await careers.resolve_site(session, None, host)
    org = await session.get(Org, row.tenant_id)
    return careers.site_payload(row, org)


@router.get("/sites/{slug}/jobs")
async def site_jobs(
    slug: str,
    session: PublicSession,
    city: str | None = None,
    department: str | None = None,
    employment_type: str | None = None,
) -> dict[str, Any]:
    row = await careers.resolve_site(session, slug, None)
    every = await careers.public_jobs(session, row.tenant_id)
    items = [
        i
        for i in every
        if (not city or i["city"] == city)
        and (not department or i["department"] == department)
        and (not employment_type or i["employment_type"] == employment_type)
    ]
    facets = {
        "cities": sorted({i["city"] for i in every if i["city"]}),
        "departments": sorted({i["department"] for i in every if i["department"]}),
        "employment_types": sorted({i["employment_type"] for i in every if i["employment_type"]}),
    }
    return {"items": items, "facets": facets, "total": len(every)}


@router.get("/sites/{slug}/feeds/{name}")
async def site_feed(
    slug: str, name: str, request: Request, session: PublicSession, preview: bool = False
) -> Response:
    row = await careers.resolve_site(session, slug, None)
    settings = request.app.state.settings
    feed = await feeds.build(session, settings.careers_base_url, row, name, datetime.now(UTC))
    if not preview:
        ctx = await tenant_ctx(request, session, row.tenant_id, request.app.state.platform)
        agent = request.headers.get("x-feed-agent") or request.headers.get("user-agent") or ""
        await feeds.record_read(ctx, feed, agent)
    headers = {
        "ETag": feed.etag,
        "Last-Modified": format_datetime(feed.changed_at.astimezone(UTC), usegmt=True),
        "Cache-Control": "public, max-age=300",
        "X-Feed-Jobs": str(feed.jobs),
    }
    known = {
        tag.strip().removeprefix("W/")
        for tag in request.headers.get("if-none-match", "").split(",")
    }
    if feed.etag in known:
        return Response(status_code=304, headers=headers)
    return Response(content=feed.body, media_type=feed.content_type, headers=headers)


@router.get("/sites/{slug}/jobs/{job_ref}")
async def site_job(
    slug: str, job_ref: str, request: Request, session: PublicSession
) -> dict[str, Any]:
    row = await careers.resolve_site(session, slug, None)
    settings = request.app.state.settings
    return await careers.public_job(
        session, row.tenant_id, job_ref, settings.careers_base_url, row.slug, settings.oidc_issuer
    )


@router.get("/jobs/{job_id}")
async def public_job(job_id: str, request: Request, session: PublicSession) -> dict[str, Any]:
    job = await session.get(Job, job_id)
    if job is None:
        raise not_found("job")
    site_row = await session.scalar(
        select(CareersSite).where(CareersSite.tenant_id == job.tenant_id)
    )
    if site_row is None:
        raise not_found("job")
    settings = request.app.state.settings
    return await careers.public_job(
        session,
        job.tenant_id,
        job.id,
        settings.careers_base_url,
        site_row.slug,
        settings.oidc_issuer,
    )


class UploadIn(BaseModel):
    name: str
    content_type: str
    size: int


@router.post("/jobs/{job_id}/uploads", status_code=201)
async def upload(
    job_id: str, body: UploadIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    job = await session.get(Job, job_id)
    if job is None:
        raise not_found("job")
    ctx = await tenant_ctx(request, session, job.tenant_id, request.app.state.platform)
    return await careers.create_upload(ctx, job, body.model_dump())


class AnswerIn(BaseModel):
    question_id: str
    value: Any = None


class ApplyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    phone: str
    email: str | None = None
    city: str | None = None
    cover_letter: str | None = Field(default=None, max_length=5000)
    links: list[str] = Field(default_factory=list)
    resume_upload_id: str | None = None
    resume_name: str | None = None
    resume_type: str | None = None
    resume_size: int | None = None
    answers: list[AnswerIn] = Field(default_factory=list)
    consents: dict[str, bool] = Field(default_factory=dict)
    tracking_code: str | None = None
    referral_code: str | None = None
    captcha_token: str | None = None
    locale: Literal["fa", "en"] = "en"


@router.post("/jobs/{job_id}/apply", status_code=201)
async def apply(
    job_id: str, body: ApplyIn, request: Request, response: Response, session: PublicSession
) -> dict[str, Any]:
    job = await session.get(Job, job_id)
    if job is None:
        raise not_found("job")
    ctx = await tenant_ctx(request, session, job.tenant_id, request.app.state.platform)
    result, status = await careers.apply(
        ctx,
        job,
        body.model_dump(),
        ip=client_ip(request),
        once=request.app.state.ratelimiter.once,
    )
    response.status_code = status
    return result


class ClickIn(BaseModel):
    visitor: str = Field(default="anonymous", max_length=200)


@router.post("/tracking/{code}/click")
async def click(
    code: str, body: ClickIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    posting = await session.scalar(select(JobPosting).where(JobPosting.tracking_code == code))
    if posting is None:
        raise not_found("tracking code")
    ctx = await tenant_ctx(request, session, posting.tenant_id, request.app.state.platform)
    return await careers.track_click(ctx, code, f"{client_ip(request)}|{body.visitor}")


class PortalLinkIn(BaseModel):
    contact: str = Field(min_length=5, max_length=320)
    locale: Literal["fa", "en"] = "en"


PORTAL_LINK_REPLY = {
    "fa": "اگر درخواستی با این آدرس ثبت شده باشد، لینک پیگیری برایتان فرستاده شد.",
    "en": "If we have an application for this address, we have sent you its tracking link.",
}


@router.post("/portal-links", status_code=202)
async def portal_links(
    body: PortalLinkIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    limiter = request.app.state.ratelimiter
    allowed, _, _ = await limiter.hit(
        Limit("portal_links_contact", 3, 3600), body.contact.strip().lower()
    )
    if allowed:
        ctx = Ctx(
            session=session,
            principal=system_principal("public"),
            settings=get_settings(),
            platform=request.app.state.platform,
            request=request,
        )
        await portal.resend_links(ctx, body.contact)
    return {"status": "accepted", "message": PORTAL_LINK_REPLY[body.locale]}


async def _portal(request: Request, session: Any, token: str) -> tuple[Any, Any]:
    row, app = await portal.resolve(session, token)
    ctx = await tenant_ctx(request, session, app.tenant_id, request.app.state.platform)
    portal.check_expiry(ctx, row)
    return ctx, app


@router.get("/applications/{token}")
async def portal_status(token: str, request: Request, session: PublicSession) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.status_view(ctx, app)


class ReasonIn(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


@router.post("/applications/{token}/human-review")
async def human_review(
    token: str, body: ReasonIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.request_human_review(ctx, app, body.reason)


@router.post("/applications/{token}/withdraw")
async def withdraw(token: str, request: Request, session: PublicSession) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.candidate_withdraw(ctx, app)


class DataRequestIn(BaseModel):
    kind: str = Field(pattern="^(export|delete)$")
    otp_id: str | None = None
    code: str | None = None


@router.post("/applications/{token}/data-request")
async def data_request(
    token: str, body: DataRequestIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.request_data(ctx, app, kind=body.kind, otp_id=body.otp_id, code=body.code)


@router.get("/applications/{token}/slots")
async def slots(token: str, request: Request, session: PublicSession) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.scheduling(ctx, app)


@router.post("/applications/{token}/slots/{slot_id}/book")
async def book(
    token: str, slot_id: str, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.book(ctx, app, slot_id)


@router.post("/applications/{token}/interviews/{interview_id}/reschedule")
async def reschedule(
    token: str, interview_id: str, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    interview = await portal.my_interview(ctx, app, interview_id)
    link = await interview_service.candidate_reschedule(ctx, interview)
    return {
        "interview_id": interview.id,
        "status": interview.status,
        "slots": link.slots,
        "expires_at": link.expires_at,
    }


@router.post("/applications/{token}/interviews/{interview_id}/cancel")
async def cancel_interview(
    token: str, interview_id: str, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    interview = await portal.my_interview(ctx, app, interview_id)
    await interview_service.cancel(ctx, interview, by_candidate=True)
    return {"interview_id": interview.id, "status": interview.status}


@router.get("/applications/{token}/interviews/{interview_id}.ics")
async def ics(token: str, interview_id: str, request: Request, session: PublicSession) -> Response:
    ctx, app = await _portal(request, session, token)
    interview: Interview = await portal.my_interview(ctx, app, interview_id)
    if interview.starts_at is None or interview.ends_at is None:
        raise ProblemError(409, "conflict", "the interview has no time yet")
    job = await session.get(Job, app.job_id)
    title = (
        (job.title_en or job.title) if job and app.locale == "en" else (job.title if job else "")
    )
    body = interview_service.candidate_ics(
        interview,
        summary=f"Interview — {title}" if app.locale == "en" else f"مصاحبه — {title}",
        stamp=ctx.now,
    )
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="interview.ics"'},
    )


@router.get("/applications/{token}/offer")
async def offer(token: str, request: Request, session: PublicSession) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.offer_view(ctx, app)


@router.post("/applications/{token}/offer/otp")
async def offer_otp(token: str, request: Request, session: PublicSession) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.request_offer_otp(ctx, app)


class AcceptIn(BaseModel):
    otp_id: str
    code: str = Field(min_length=4, max_length=8)
    onboarding_consent: bool = False


@router.post("/applications/{token}/offer/accept")
async def accept(
    token: str, body: AcceptIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.accept_offer(
        ctx,
        app,
        otp_id=body.otp_id,
        code=body.code,
        ip=client_ip(request),
        onboarding_consent=body.onboarding_consent,
    )


class DeclineIn(BaseModel):
    reason_code: str | None = None


@router.post("/applications/{token}/offer/decline")
async def decline(
    token: str, body: DeclineIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.decline_offer(ctx, app, body.reason_code)


class ContactIn(BaseModel):
    email: str | None = None
    phone: str | None = None
    resume_upload_id: str | None = None
    resume_name: str | None = None
    resume_type: str | None = None


@router.patch("/applications/{token}/contact")
async def contact(
    token: str, body: ContactIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.update_contact(ctx, app, body.model_dump(exclude_none=True))


class SelfIdIn(BaseModel):
    gender: str | None = Field(default=None, pattern="^(woman|man|non_binary|prefer_not)$")
    age_band: str | None = Field(
        default=None, pattern="^(under_25|25_34|35_44|45_54|55_plus|prefer_not)$"
    )


@router.post("/applications/{token}/self-id")
async def self_id(
    token: str, body: SelfIdIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    return await portal.self_identify(ctx, app, body.model_dump(exclude_none=True))


@router.post("/applications/{token}/uploads", status_code=201)
async def portal_upload(
    token: str, body: UploadIn, request: Request, session: PublicSession
) -> dict[str, Any]:
    ctx, app = await _portal(request, session, token)
    try:
        ticket = await ctx.platform.create_upload(
            app.tenant_id, name=body.name, content_type=body.content_type, size=body.size
        )
    except PlatformError as exc:
        raise careers.upload_problem(exc) from exc
    return {
        "upload_id": ticket.file_id,
        "upload_url": ticket.upload_url,
        "expires_at": ticket.expires_at,
        "part_size": ticket.part_size,
    }
