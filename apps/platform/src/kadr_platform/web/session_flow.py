from urllib.parse import urlencode

from fastapi.responses import RedirectResponse

from kadr_platform.crypto import seal
from kadr_platform.errors import ProblemError
from kadr_platform.models import User
from kadr_platform.services import accounts, orgs, sso
from kadr_platform.web.core import Visitor, client_ip, redirect, safe_next, set_session_cookie

STATE_COOKIE = "resana_sso_state"
ID_COOKIE = "resana_sso_id"
LOGOUT_PURPOSE = "sso-logout"


async def signed_in(v: Visitor, user: User, method: str, next_url: str) -> RedirectResponse:
    token, browser = await accounts.start_session(
        v.session,
        v.rt,
        user,
        method=method,
        ip=client_ip(v.request),
        user_agent=v.request.headers.get("user-agent"),
    )
    v.browser, v.user = browser, user
    has_org = bool(await orgs.my_orgs(v.session, user.id))
    target = safe_next(next_url, "/account" if has_org else "/orgs/new")
    response = redirect(v, target)
    set_session_cookie(v, response, token)
    return response


async def chain_logout(v: Visitor, target: str) -> str:
    provider = v.rt.settings.sso
    sealed_id = v.request.cookies.get(ID_COOKIE)
    if provider is None or not provider.end_session or not sealed_id:
        return target
    try:
        found = await sso.discover(v.rt, provider)
    except ProblemError:
        return target
    back = f"{v.rt.settings.public_url.rstrip('/')}/sso/logged-out?" + urlencode(
        {"to": seal(target, purpose=LOGOUT_PURPOSE)}
    )
    url = sso.end_session_url(found, provider, sealed_id_token=sealed_id, post_logout=back)
    return url or target
