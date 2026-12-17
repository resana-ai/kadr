from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry import trace
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_BASE = "https://kadr.resana.ai/problems/"

TITLES: dict[str, tuple[str, str]] = {
    "requires-human": (
        "این کار را فقط یک انسان می‌تواند انجام بدهد",
        "Only a person can take this action",
    ),
    "not-on-hiring-team": (
        "شما عضو تیم استخدام این آگهی نیستید",
        "You are not on this job's hiring team",
    ),
    "identity-hidden": (
        "نام کاندید در این مرحله پنهان است",
        "Candidate identity is hidden in anonymous review",
    ),
    "plan-limit-reached": ("به سقف پلن رسیده‌اید", "Plan limit reached"),
    "screening-quota-exhausted": ("سهمیه‌ی غربالگری تمام شده است", "Screening quota exhausted"),
    "screening-running": (
        "یک غربالگری دوباره هنوز در حال انجام است",
        "Another re-screening is still running",
    ),
    "job-not-approved": ("آگهی هنوز تأیید نشده است", "The job has not been approved"),
    "unresolved-inclusive-flags": (
        "در آگهی یک شرط تبعیض‌آمیز هست؛ اول اصلاحش کنید",
        "The job has unresolved inclusive-language flags",
    ),
    "invalid-stage-transition": ("این جابه‌جایی ممکن نیست", "This stage transition is not allowed"),
    "approver-missing": (
        "هیچ‌کس نمی‌تواند این مرحله را تأیید کند",
        "Nobody can approve this step",
    ),
    "consent-missing": (
        "این فرد دیگر رضایت ندارد این پیام را بگیرد",
        "This person no longer agrees to this message",
    ),
    "interviewer-limit": (
        "این افراد به سقف مصاحبه‌ی هفتگی رسیده‌اند",
        "These interviewers reached their weekly limit",
    ),
    "channel-unavailable": ("این کانال در دسترس نیست", "Channel unavailable"),
    "duplicate-application": (
        "این کاندید برای همین آگهی درخواست دارد",
        "Candidate already applied to this job",
    ),
    "offer-not-approved": ("پیشنهاد همکاری هنوز تأیید نشده است", "Offer is not approved"),
    "offer-closed": ("مهلت این پیشنهاد گذشته یا قبلاً به آن پاسخ داده شده است", "Offer is closed"),
    "no-available-slots": ("زمان مشترک آزادی پیدا نشد", "No available slots"),
    "undo-window-expired": ("دیگر نمی‌شود این کار را برگرداند", "Undo window expired"),
    "portal-link-expired": ("مهلت این لینک تمام شده است", "Portal link expired"),
    "unsupported-file": ("این نوع فایل را نمی‌توانیم باز کنیم", "Unsupported file"),
    "not-found": ("پیدا نشد", "Not found"),
    "version-conflict": (
        "یک نفر دیگر این مورد را عوض کرده است؛ صفحه را دوباره باز کنید",
        "Resource changed",
    ),
    "precondition-required": ("هدر If-Match لازم است", "If-Match header required"),
    "unauthenticated": ("اول وارد شوید", "Authentication required"),
    "invalid-token": ("مهلت ورودتان تمام شده؛ دوباره وارد شوید", "Invalid or expired token"),
    "insufficient-scope": ("اجازه‌ی این کار را ندارید", "Missing scope"),
    "protected-attribute": (
        "قانون اجازه نمی‌دهد این ویژگی شرط استخدام باشد",
        "This uses a protected attribute",
    ),
    "forbidden": ("اجازه‌ی این کار را ندارید", "Forbidden"),
    "not-org-member": ("عضو این سازمان نیستید", "Not a member of this organisation"),
    "org-required": ("هدر X-Resana-Org لازم است", "X-Resana-Org header required"),
    "contact-review-required": (
        "اطلاعات تماس را در پروندهٔ کارجو با اصل رزومه تطبیق دهید، آن را تأیید کنید و دوباره اقدام کنید.",
        "Check the contact against the original résumé in the candidate profile, confirm it and try again.",
    ),
    "contact-review-stale": (
        "اطلاعات تماس تغییر کرده است. پرونده را تازه کنید و دوباره بررسی کنید.",
        "Contact details changed. Refresh the candidate profile and check again.",
    ),
    "contact-conflict": (
        "ایمیل و شمارهٔ همراه متعلق به دو پروندهٔ متفاوت‌اند. ابتدا آن‌ها را در کادر بررسی کنید.",
        "The email and phone match different people. Review their profiles in Kadr.",
    ),
    "validation-error": ("اطلاعات درست وارد نشده است", "Invalid input"),
    "idempotency-key-reused": (
        "این Idempotency-Key با بدنه‌ی دیگری استفاده شده است",
        "Idempotency-Key reused",
    ),
    "rate-limited": ("تعداد درخواست‌ها زیاد بود؛ کمی بعد دوباره امتحان کنید", "Too many requests"),
    "captcha-failed": (
        "نتوانستیم مطمئن شویم ربات نیستید؛ دوباره امتحان کنید",
        "Captcha verification failed",
    ),
    "conflict": ("در وضعیت فعلی نمی‌شود این کار را انجام داد", "Conflict with the current state"),
    "applications-closed": ("فعلاً درخواست نمی‌پذیریم", "Not accepting applications right now"),
    "otp-invalid": ("کد تأیید نادرست است", "Invalid verification code"),
    "platform-unavailable": (
        "رسانا الان در دسترس نیست؛ کمی بعد امتحان کنید",
        "Resana Core is temporarily unavailable",
    ),
}


class ProblemError(Exception):
    def __init__(
        self,
        status: int,
        slug: str,
        detail: str | None = None,
        *,
        title: str | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(slug)
        self.status = status
        self.slug = slug
        self.title = title
        self.detail = detail
        self.extra = extra


def _trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else ""


def _locale(request: Request) -> int:
    lang = request.headers.get("accept-language", "en").lower()
    return 0 if lang.startswith("fa") else 1


def problem_response(
    request: Request,
    status: int,
    slug: str,
    detail: str | None,
    title: str | None = None,
    **extra: Any,
) -> JSONResponse:
    titles = TITLES.get(slug)
    body = {
        "type": PROBLEM_BASE + slug,
        "title": title or (titles[_locale(request)] if titles else slug),
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": "KADR_" + slug.upper().replace("-", "_"),
        "trace_id": _trace_id(),
        **extra,
    }
    headers = {"Retry-After": str(extra["retry_after"])} if "retry_after" in extra else None
    return JSONResponse(
        jsonable_encoder(body),
        status_code=status,
        media_type="application/problem+json",
        headers=headers,
    )


def install_problem_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem_response(request, exc.status, exc.slug, exc.detail, exc.title, **exc.extra)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return problem_response(request, 422, "validation-error", None, errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        slug = {404: "not-found", 405: "conflict", 401: "unauthenticated", 403: "forbidden"}.get(
            exc.status_code, "conflict"
        )
        return problem_response(
            request, exc.status_code, slug, str(exc.detail) if exc.detail else None
        )


def not_found(what: str = "resource") -> ProblemError:
    return ProblemError(404, "not-found", f"{what} not found")


def forbidden(detail: str | None = None) -> ProblemError:
    return ProblemError(403, "forbidden", detail)


def not_on_team() -> ProblemError:
    return ProblemError(403, "not-on-hiring-team")


def requires_human(detail: str | None = None, *, draft_id: str | None = None) -> ProblemError:
    extra = {"draft_id": draft_id} if draft_id else {}
    return ProblemError(403, "requires-human", detail, **extra)


def conflict(detail: str) -> ProblemError:
    return ProblemError(409, "conflict", detail)


def invalid_transition(detail: str) -> ProblemError:
    return ProblemError(409, "invalid-stage-transition", detail)
