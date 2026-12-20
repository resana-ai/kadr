import hmac
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_platform.crypto import random_token
from kadr_platform.deps import Db, Rt
from kadr_platform.errors import ProblemError
from kadr_platform.i18n import Translator, pick
from kadr_platform.models import BrowserSession, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import accounts
from kadr_platform.services.accounts import avatar_color
from kadr_platform.templating import web_env

LOCALE_COOKIE = "resana_locale"
CSRF_COOKIE = "resana_csrf"


@dataclass(slots=True)
class Visitor:
    request: Request
    rt: Runtime
    session: AsyncSession
    t: Translator
    csrf: str
    new_csrf: bool
    browser: BrowserSession | None
    user: User | None

    @property
    def signed_in(self) -> bool:
        return self.user is not None

    @property
    def me(self) -> User:
        if self.user is None:
            raise SignInRequiredError(self.request.url.path)
        return self.user

    @property
    def current(self) -> BrowserSession:
        if self.browser is None:
            raise SignInRequiredError(self.request.url.path)
        return self.browser

    async def rollback(self, *rows: object) -> None:
        await self.session.rollback()
        for row in (self.user, self.browser, *rows):
            if row is not None:
                await self.session.refresh(row)


def locale_for(request: Request, user: User | None = None) -> str:
    return pick(
        request.query_params.get("lang"),
        request.query_params.get("ui_locales"),
        request.cookies.get(LOCALE_COOKIE),
        user.locale if user else None,
    )


async def visitor(request: Request, rt: Rt, session: Db) -> Visitor:
    found = await accounts.session_user(session, request.cookies.get(rt.settings.session_cookie))
    browser, user = found if found else (None, None)
    csrf = request.cookies.get(CSRF_COOKIE) or ""
    fresh = not csrf
    if fresh:
        csrf = random_token(24)
    return Visitor(
        request, rt, session, Translator(locale_for(request, user)), csrf, fresh, browser, user
    )


Visit = Annotated[Visitor, Depends(visitor)]


def safe_next(value: str | None, default: str = "/account") -> str:
    if not value:
        return default
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or not value.startswith("/") or value.startswith("//"):
        return default
    return value


def _finish[R: (HTMLResponse, RedirectResponse)](v: Visitor, response: R) -> R:
    secure = v.rt.settings.secure_cookies
    if v.new_csrf:
        response.set_cookie(
            CSRF_COOKIE, v.csrf, httponly=True, samesite="lax", secure=secure, max_age=86400 * 30
        )
    lang = v.request.query_params.get("lang")
    if lang in ("fa", "en"):
        response.set_cookie(LOCALE_COOKIE, lang, samesite="lax", secure=secure, max_age=86400 * 365)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "font-src 'self'; form-action 'self' https: http://localhost:* http://127.0.0.1:*; "
        "frame-ancestors 'none'; base-uri 'none'"
    )
    return response


def lang_url(request: Request, lang: str) -> str:
    params = dict(request.query_params)
    params["lang"] = lang
    return f"{request.url.path}?{urlencode(params)}"


def render(v: Visitor, template: str, *, status: int = 200, **context: Any) -> HTMLResponse:
    settings = v.rt.settings
    brand = settings.brand_name_fa if v.t.locale == "fa" else settings.brand_name_en
    html = web_env.get_template(template).render(
        t=v.t,
        lang=v.t.locale,
        dir=v.t.dir,
        user=v.user,
        avatar=avatar_color(v.user.id) if v.user else None,
        csrf=v.csrf,
        brand=brand,
        path=v.request.url.path,
        lang_fa=lang_url(v.request, "fa"),
        lang_en=lang_url(v.request, "en"),
        is_dev=settings.is_dev,
        sso_name=settings.sso.name if settings.sso else None,
        **context,
    )
    response = HTMLResponse(html, status_code=status)
    return _finish(v, response)


def redirect(v: Visitor, url: str, *, status: int = 303) -> RedirectResponse:
    response = RedirectResponse(url, status_code=status)
    return _finish(v, response)


def check_csrf(v: Visitor, token: str | None) -> None:
    cookie = v.request.cookies.get(CSRF_COOKIE) or ""
    if not cookie or not token or not hmac.compare_digest(cookie, token):
        raise ProblemError(403, "csrf", "the form expired; reload the page and try again")


def set_session_cookie(v: Visitor, response: RedirectResponse | HTMLResponse, token: str) -> None:
    response.set_cookie(
        v.rt.settings.session_cookie,
        token,
        httponly=True,
        samesite="lax",
        secure=v.rt.settings.secure_cookies,
        max_age=86400 * v.rt.settings.session_days,
        path="/",
    )


def clear_session_cookie(v: Visitor, response: RedirectResponse | HTMLResponse) -> None:
    response.delete_cookie(v.rt.settings.session_cookie, path="/")


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def require_user(v: Visitor) -> User:
    if v.user is None:
        raise SignInRequiredError(
            v.request.url.path + (f"?{v.request.url.query}" if v.request.url.query else "")
        )
    return v.user


class SignInRequiredError(Exception):
    def __init__(self, next_url: str) -> None:
        super().__init__(next_url)
        self.next_url = next_url
