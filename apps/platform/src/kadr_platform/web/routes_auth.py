from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form
from fastapi.responses import Response

from kadr_platform.errors import ProblemError
from kadr_platform.services import accounts, orgs
from kadr_platform.web.core import (
    Visit,
    Visitor,
    check_csrf,
    clear_session_cookie,
    client_ip,
    redirect,
    render,
    safe_next,
)
from kadr_platform.web.session_flow import chain_logout, signed_in

router = APIRouter(include_in_schema=False)

Text = Annotated[str, Form()]
OptText = Annotated[str, Form()]


def _error_text(v: Visitor, exc: ProblemError) -> str:
    key = f"errors.{exc.code}"
    return v.t(key) if v.t.has(key) else exc.detail


@router.get("/", response_model=None)
async def home(v: Visit) -> Response:
    return redirect(v, "/account" if v.signed_in else "/jobs")


@router.get("/signin", response_model=None)
async def signin_page(v: Visit, next: str = "", email: str = "", local: str = "") -> Response:
    if v.signed_in and not next.startswith("/oauth/authorize"):
        return redirect(v, safe_next(next))
    provider = v.rt.settings.sso
    if provider is not None and provider.auto_redirect and not local and not email:
        return redirect(v, f"/sso/start?{urlencode({'next': next})}" if next else "/sso/start")
    return render(v, "auth/signin.html", next=next, email=email, mode="password")


@router.post("/signin", response_model=None)
async def signin(v: Visit, email: Text, password: Text, csrf: Text, next: OptText = "") -> Response:
    check_csrf(v, csrf)
    try:
        user = await accounts.password_login(
            v.session, v.rt, email=email, password=password, ip=client_ip(v.request)
        )
    except ProblemError as exc:
        await v.session.commit()
        if exc.code == "email_unverified":
            ticket = await accounts.issue_code(
                v.session,
                v.rt,
                purpose="verify",
                channel="email",
                destination=email,
                locale=v.t.locale,
            )
            return render(
                v,
                "auth/code.html",
                email=ticket.destination,
                next=next,
                purpose="verify",
                notice=v.t("auth.verify_first"),
            )
        return render(
            v,
            "auth/signin.html",
            status=exc.status,
            next=next,
            email=email,
            mode="password",
            error=_error_text(v, exc),
        )
    return await signed_in(v, user, "password", next)


@router.post("/signin/code", response_model=None)
async def signin_code(v: Visit, email: Text, csrf: Text, next: OptText = "") -> Response:
    check_csrf(v, csrf)
    try:
        ticket = await accounts.code_login_start(v.session, v.rt, email=email, locale=v.t.locale)
    except ProblemError as exc:
        return render(
            v,
            "auth/signin.html",
            status=exc.status,
            next=next,
            email=email,
            mode="code",
            error=_error_text(v, exc),
        )
    return render(v, "auth/code.html", email=ticket.destination, next=next, purpose="login")


@router.post("/signin/code/verify", response_model=None)
async def signin_code_verify(
    v: Visit, email: Text, code: Text, csrf: Text, purpose: Text, next: OptText = ""
) -> Response:
    check_csrf(v, csrf)
    try:
        if purpose == "verify":
            user = await accounts.confirm_email(v.session, email=email, code=code)
        else:
            user = await accounts.code_login_finish(v.session, email=email, code=code)
    except ProblemError as exc:
        await v.session.commit()
        return render(
            v,
            "auth/code.html",
            status=exc.status,
            email=email,
            next=next,
            purpose=purpose,
            error=_error_text(v, exc),
        )
    return await signed_in(v, user, "email_code", next)


@router.post("/signin/code/resend", response_model=None)
async def resend(v: Visit, email: Text, csrf: Text, purpose: Text, next: OptText = "") -> Response:
    check_csrf(v, csrf)
    try:
        if purpose == "verify":
            await accounts.issue_code(
                v.session,
                v.rt,
                purpose="verify",
                channel="email",
                destination=email,
                locale=v.t.locale,
            )
        else:
            await accounts.code_login_start(v.session, v.rt, email=email, locale=v.t.locale)
    except ProblemError as exc:
        return render(
            v,
            "auth/code.html",
            status=exc.status,
            email=email,
            next=next,
            purpose=purpose,
            error=_error_text(v, exc),
        )
    return render(
        v, "auth/code.html", email=email, next=next, purpose=purpose, notice=v.t("auth.code_resent")
    )


@router.get("/signup", response_model=None)
async def signup_page(v: Visit, next: str = "", email: str = "") -> Response:
    if v.signed_in:
        return redirect(v, safe_next(next))
    return render(v, "auth/signup.html", next=next, email=email, form={})


@router.post("/signup", response_model=None)
async def signup(
    v: Visit,
    name: Text,
    email: Text,
    password: Text,
    csrf: Text,
    next: OptText = "",
    accept: OptText = "",
) -> Response:
    check_csrf(v, csrf)
    form = {"name": name, "email": email}
    if accept != "yes":
        return render(
            v,
            "auth/signup.html",
            status=422,
            next=next,
            email=email,
            form=form,
            error=v.t("auth.accept_terms"),
        )
    try:
        _, ticket = await accounts.register(
            v.session, v.rt, name=name, email=email, password=password, locale=v.t.locale
        )
    except ProblemError as exc:
        reason = exc.extra.get("reason")
        message = v.t(f"auth.password_{reason}") if reason else _error_text(v, exc)
        return render(
            v,
            "auth/signup.html",
            status=exc.status,
            next=next,
            email=email,
            form=form,
            error=message,
        )
    return render(v, "auth/code.html", email=ticket.destination, next=next, purpose="verify")


@router.get("/forgot", response_model=None)
async def forgot_page(v: Visit, email: str = "") -> Response:
    return render(v, "auth/forgot.html", email=email)


@router.post("/forgot", response_model=None)
async def forgot(v: Visit, email: Text, csrf: Text) -> Response:
    check_csrf(v, csrf)
    try:
        ticket = await accounts.reset_start(v.session, v.rt, email=email, locale=v.t.locale)
    except ProblemError as exc:
        return render(
            v, "auth/forgot.html", status=exc.status, email=email, error=_error_text(v, exc)
        )
    return render(v, "auth/reset.html", email=ticket.destination)


@router.post("/reset", response_model=None)
async def reset(v: Visit, email: Text, code: Text, password: Text, csrf: Text) -> Response:
    check_csrf(v, csrf)
    try:
        user = await accounts.reset_finish(v.session, email=email, code=code, password=password)
    except ProblemError as exc:
        await v.session.commit()
        reason = exc.extra.get("reason")
        message = v.t(f"auth.password_{reason}") if reason else _error_text(v, exc)
        return render(v, "auth/reset.html", status=exc.status, email=email, error=message)
    return await signed_in(v, user, "password_reset", "/account?reset=1")


@router.get("/invitations/{token}", response_model=None)
async def invitation_page(token: str, v: Visit) -> Response:
    invitation = await orgs.invitation_by_token(v.session, token)
    if invitation is None:
        return render(
            v,
            "error.html",
            status=410,
            title=v.t("invite.expired_title"),
            message=v.t("invite.expired_body"),
        )
    org = await orgs.get_org(v.session, invitation.org_id)
    existing = await accounts.user_by_email(v.session, invitation.email)
    return render(
        v,
        "auth/invitation.html",
        token=token,
        invitation=invitation,
        org=org,
        has_account=existing is not None,
        mismatch=v.user is not None and v.user.email.lower() != invitation.email.lower(),
        next_url=f"/invitations/{token}",
    )


@router.post("/invitations/{token}/accept", response_model=None)
async def accept(token: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    if v.user is None:
        return redirect(v, f"/signin?{urlencode({'next': f'/invitations/{token}'})}")
    try:
        org = await orgs.accept_invitation(v.session, token=token, user=v.me)
    except ProblemError as exc:
        return render(
            v,
            "error.html",
            status=exc.status,
            title=v.t("invite.expired_title"),
            message=_error_text(v, exc),
        )
    return redirect(v, f"/orgs/{org.id}?joined=1")


@router.post("/invitations/{token}/signup", response_model=None)
async def invitation_signup(
    token: str, v: Visit, name: Text, password: Text, csrf: Text
) -> Response:
    check_csrf(v, csrf)
    invitation = await orgs.invitation_by_token(v.session, token)
    if invitation is None:
        return render(
            v,
            "error.html",
            status=410,
            title=v.t("invite.expired_title"),
            message=v.t("invite.expired_body"),
        )
    try:
        _, ticket = await accounts.register(
            v.session, v.rt, name=name, email=invitation.email, password=password, locale=v.t.locale
        )
    except ProblemError as exc:
        reason = exc.extra.get("reason")
        org = await orgs.get_org(v.session, invitation.org_id)
        return render(
            v,
            "auth/invitation.html",
            status=exc.status,
            token=token,
            invitation=invitation,
            org=org,
            has_account=False,
            mismatch=False,
            next_url=f"/invitations/{token}",
            error=v.t(f"auth.password_{reason}") if reason else _error_text(v, exc),
        )
    return render(
        v,
        "auth/code.html",
        email=ticket.destination,
        next=f"/invitations/{token}",
        purpose="verify",
    )


@router.post("/signout", response_model=None)
async def signout(v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    if v.browser is not None and v.user is not None:
        await accounts.revoke_session(v.session, v.current.id, user_id=v.me.id)
    target = await chain_logout(v, f"{v.rt.settings.public_url.rstrip('/')}/signin?local=1")
    response = redirect(v, target)
    clear_session_cookie(v, response)
    return response


@router.get("/orgs/new", response_model=None)
async def new_org_page(v: Visit, next: str = "") -> Response:
    if v.user is None:
        return redirect(v, f"/signin?{urlencode({'next': '/orgs/new'})}")
    return render(v, "orgs/new.html", next=next, form={})


@router.post("/orgs/new", response_model=None)
async def new_org(
    v: Visit,
    name: Text,
    csrf: Text,
    name_en: OptText = "",
    website: OptText = "",
    size: OptText = "",
    city: OptText = "",
    next: OptText = "",
) -> Response:
    check_csrf(v, csrf)
    if v.user is None:
        return redirect(v, "/signin")
    try:
        org = await orgs.create_org(
            v.session,
            user=v.me,
            name=name,
            name_en=name_en or None,
            website=website or None,
            size=size or None,
            city=city or None,
        )
    except ProblemError as exc:
        return render(
            v,
            "orgs/new.html",
            status=exc.status,
            next=next,
            form={"name": name, "name_en": name_en},
            error=_error_text(v, exc),
        )
    return redirect(v, safe_next(next, f"/orgs/{org.id}?created=1"))
