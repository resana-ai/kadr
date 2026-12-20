from fastapi import APIRouter
from fastapi.responses import RedirectResponse, Response

from kadr_platform.crypto import CryptoError, unseal
from kadr_platform.errors import ProblemError
from kadr_platform.services import sso
from kadr_platform.web.core import Visit, Visitor, redirect, render, safe_next
from kadr_platform.web.session_flow import ID_COOKIE, LOGOUT_PURPOSE, STATE_COOKIE, signed_in

router = APIRouter(include_in_schema=False)


def _callback(v: Visitor) -> str:
    return f"{v.rt.settings.public_url.rstrip('/')}/sso/callback"


def _failure(v: Visitor, message: str, status: int = 400) -> Response:
    return render(
        v,
        "auth/signin.html",
        status=status,
        next="",
        email="",
        mode="password",
        error=message,
        sso_local=True,
    )


@router.get("/sso/start", response_model=None)
async def sso_start(v: Visit, next: str = "") -> Response:
    provider = v.rt.settings.sso
    if provider is None:
        return redirect(v, "/signin")
    try:
        found = await sso.discover(v.rt, provider)
    except ProblemError as exc:
        return _failure(v, v.t("auth.sso_unavailable"), exc.status)
    url, sealed = sso.authorize_url(
        provider,
        found,
        redirect_uri=_callback(v),
        next_url=safe_next(next, ""),
        locale=v.t.locale,
    )
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(
        STATE_COOKIE,
        sealed,
        httponly=True,
        samesite="lax",
        secure=v.rt.settings.secure_cookies,
        max_age=sso.STATE_TTL_SECONDS,
        path="/sso",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/sso/callback", response_model=None)
async def sso_callback(
    v: Visit, code: str = "", state: str = "", error: str = "", error_description: str = ""
) -> Response:
    provider = v.rt.settings.sso
    if provider is None:
        return redirect(v, "/signin")
    if error:
        return _failure(v, v.t("auth.sso_failed"))
    try:
        done = await sso.complete(
            v.rt,
            provider,
            redirect_uri=_callback(v),
            sealed_state=v.request.cookies.get(STATE_COOKIE, ""),
            code=code,
            state=state,
        )
        user = await sso.link_user(v.session, v.rt, provider, done.claims)
        if provider.sync_orgs:
            await sso.sync_orgs(v.session, provider, user, done.claims)
    except ProblemError as exc:
        return _failure(v, exc.detail if v.t.locale == "en" else v.t("auth.sso_failed"), exc.status)
    response = await signed_in(v, user, "sso", done.next_url)
    response.delete_cookie(STATE_COOKIE, path="/sso")
    if provider.end_session:
        response.set_cookie(
            ID_COOKIE,
            sso.seal_id_token(done.id_token),
            httponly=True,
            samesite="lax",
            secure=v.rt.settings.secure_cookies,
            max_age=86400 * v.rt.settings.session_days,
            path="/",
        )
    return response


@router.get("/sso/logged-out", response_model=None)
async def sso_logged_out(v: Visit, to: str = "") -> Response:
    target = "/signin"
    if to:
        try:
            target = unseal(to, purpose=LOGOUT_PURPOSE)
        except CryptoError:
            target = "/signin"
    response = redirect(v, target)
    response.delete_cookie(ID_COOKIE, path="/")
    return response
