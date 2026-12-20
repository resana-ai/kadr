import hmac
import json
import secrets as random
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit, outbox
from kadr_platform.companion import adapters
from kadr_platform.companion import service as companion
from kadr_platform.crypto import CryptoError, mac, seal, unseal
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.integrations.base import Driver, Link, OAuth, ProviderError, send
from kadr_platform.integrations.providers import (
    alerts,
    bots,
    github,
    google,
    linkedin,
    meetings,
    meta,
)
from kadr_platform.models import Connection, OAuthClient, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import webhooks
from kadr_platform.services.orgs import MANAGERS, role_of
from kadr_platform.services.sso import pkce_challenge

log = structlog.get_logger(__name__)

DRIVERS: dict[str, Driver] = {
    driver.provider.id: driver
    for module in (linkedin, github, google, bots, meta, alerts, meetings)
    for driver in module.DRIVERS
}
KIND = "hub"
NAMESPACE = "integrations"
SEAL = "hub-connection"
STATE = "hub-oauth"
HOOK = "hub-webhook"
STATE_SECONDS = 600
IMPORT_SECONDS = 300
INBOUND_SECONDS = 86_400
SKEW = 60
MAX_CONNECTIONS = 60
PAYLOAD_LIMIT = 64
CALLBACK = "/platform/v1/integrations/oauth/callback"
OPERATORS = ("owner", "admin", "recruiter")
DERIVED = ("webhook_url", "webhook_secret", "verify_token")
SHOWN = (
    "account",
    "bot_username",
    "chat_id",
    "organization_id",
    "ig_user_id",
    "username",
    "phone_number_id",
    "display_phone_number",
    "account_id",
    "client_id",
    "scopes",
    "updates",
    "calendar_id",
)
SITES = {
    "job_board": "Jobs are posted and applicants are read in the recruiter's own signed-in "
    "browser tab by the Resana overlay.",
    "network": "Profiles are captured and messages are written in the signed-in browser tab "
    "by the Resana overlay.",
    "messenger": "Conversations in the web app are read and answered in the signed-in browser "
    "tab by the Resana overlay.",
}
PROBLEMS = {
    "bad_request": 422,
    "rejected": 422,
    "unauthorized": 422,
    "forbidden": 422,
    "not_found": 404,
    "not_ready": 409,
    "rate_limited": 429,
}


def _now() -> datetime:
    return datetime.now(UTC)


def driver_of(provider: str) -> Driver:
    driver = DRIVERS.get(provider)
    if driver is None:
        raise invalid(f"{provider} is not a provider in the catalogue", field="provider")
    return driver


def callback_url(rt: Runtime) -> str:
    return f"{rt.settings.public_url.rstrip('/')}{CALLBACK}"


def hook_key(connection_id: str) -> str:
    return mac(connection_id, purpose=HOOK)[:32]


def hook_url(rt: Runtime, connection_id: str) -> str:
    base = rt.settings.public_url.rstrip("/")
    return f"{base}/platform/v1/integrations/webhooks/{connection_id}/{hook_key(connection_id)}"


def tool_name(provider: str, action: str) -> str:
    return f"{NAMESPACE}.{provider}_{action}"


def _app(rt: Runtime, provider: str) -> dict[str, str]:
    return dict(rt.settings.integration_apps.get(provider) or {})


def provider_view(rt: Runtime, driver: Driver) -> dict[str, Any]:
    provider = driver.provider
    oauth = provider.oauth
    return {
        "id": provider.id,
        "name": provider.name,
        "name_fa": provider.name_fa,
        "category": provider.category,
        "auth": provider.auth,
        "summary": provider.summary,
        "fields": [
            {
                "name": f.name,
                "label": f.label,
                "secret": f.secret,
                "required": f.required
                and not (provider.auth == "oauth2" and bool(_app(rt, provider.id))),
                "help": f.help,
            }
            for f in provider.fields
        ],
        "scopes": list(oauth.scopes) if oauth else [],
        "scopes_for": {k: list(v) for k, v in oauth.scopes_for.items()} if oauth else {},
        "pkce": bool(oauth and oauth.pkce),
        "redirect_uri": callback_url(rt) if oauth else None,
        "app_configured": bool(_app(rt, provider.id).get("client_id")),
        "actions": [
            {
                "name": a.name,
                "class": a.cls,
                "description": a.description,
                "input_schema": a.schema,
                "tool": tool_name(provider.id, a.name),
            }
            for a in provider.actions
        ],
        "webhooks": provider.webhooks,
        "profile_import": provider.profile_import,
        "personal": provider.personal,
        "needs_partner": provider.needs_partner,
        "docs": provider.docs,
    }


def catalogue(rt: Runtime) -> list[dict[str, Any]]:
    return [provider_view(rt, driver) for driver in DRIVERS.values()]


async def sites(session: AsyncSession, org_id: str | None) -> list[dict[str, Any]]:
    seen = await companion.status(session, org_id) if org_id else {"devices": 0, "online": 0}
    return [
        {
            "id": key,
            "name": site["name"],
            "name_fa": site["name_fa"],
            "category": site["kind"],
            "auth": "companion",
            "summary": SITES.get(site["kind"], SITES["network"]),
            "hosts": list(site["hosts"]),
            "connected": seen["devices"] > 0,
            "healthy": seen["online"] > 0,
            "api": key in DRIVERS,
        }
        for key, site in adapters.PROVIDERS.items()
    ]


def secrets_of(connection: Connection) -> dict[str, Any]:
    if not connection.secret_sealed:
        return {}
    try:
        opened = json.loads(unseal(connection.secret_sealed, purpose=SEAL, context=connection.id))
    except CryptoError, ValueError:
        return {}
    return dict(opened) if isinstance(opened, dict) else {}


def keep(connection: Connection, config: dict[str, Any], secrets: dict[str, Any]) -> None:
    connection.config = {k: v for k, v in config.items() if k not in DERIVED}
    kept = {k: v for k, v in secrets.items() if k not in DERIVED}
    connection.secret_sealed = seal(json.dumps(kept), purpose=SEAL, context=connection.id)


def link_for(session: AsyncSession, rt: Runtime, connection: Connection) -> Link:
    driver = driver_of(connection.provider)
    config = dict(connection.config or {})
    secrets = secrets_of(connection)
    app = _app(rt, connection.provider)
    if not secrets.get("client_secret") and app.get("client_secret"):
        secrets["client_secret"] = app["client_secret"]
        config["client_id"] = app.get("client_id") or config.get("client_id")
    if driver.provider.webhooks:
        config["webhook_url"] = hook_url(rt, connection.id)
        secrets["webhook_secret"] = mac(connection.id, purpose=f"{HOOK}-secret")
        secrets["verify_token"] = mac(connection.id, purpose=f"{HOOK}-verify")[:32]
    link = Link(
        rt=rt,
        provider=driver.provider,
        connection_id=connection.id,
        org_id=connection.org_id,
        config=config,
        secrets=secrets,
    )

    async def save() -> None:
        own = {
            k: v
            for k, v in link.secrets.items()
            if not (
                k == "client_secret" and v == _app(rt, connection.provider).get("client_secret")
            )
        }
        keep(connection, link.config, own)
        await session.flush()

    link.save = save
    return link


def view(rt: Runtime, connection: Connection, *, full: bool = False) -> dict[str, Any]:
    driver = DRIVERS.get(connection.provider)
    provider = driver.provider if driver is not None else None
    shown: dict[str, Any] = {
        "id": connection.id,
        "provider": connection.provider,
        "category": provider.category if provider else "messenger",
        "auth": provider.auth if provider else "bot_token",
        "status": connection.status,
        "display_name": connection.display_name,
        "personal": connection.user_id is not None,
        "user_id": connection.user_id,
        "legacy": connection.kind != KIND,
        "config": {k: v for k, v in (connection.config or {}).items() if k in SHOWN},
        "webhook_url": hook_url(rt, connection.id)
        if provider and provider.webhooks and connection.kind == KIND
        else None,
        "last_error": connection.last_error,
        "verified_at": connection.verified_at.isoformat() if connection.verified_at else None,
        "created_at": connection.created_at.isoformat() if connection.created_at else None,
    }
    if full and provider and provider.id == "whatsapp":
        shown["verify_token"] = mac(connection.id, purpose=f"{HOOK}-verify")[:32]
    return shown


async def listing(
    session: AsyncSession, org_id: str, *, user_id: str | None = None
) -> list[Connection]:
    rows = (
        await session.scalars(
            select(Connection)
            .where(Connection.org_id == org_id, Connection.revoked_at.is_(None))
            .order_by(Connection.created_at)
        )
    ).all()
    return [row for row in rows if row.user_id is None or row.user_id == user_id]


async def get(
    session: AsyncSession, org_id: str, connection_id: str, *, user_id: str | None = None
) -> Connection:
    row = await session.get(Connection, connection_id)
    if row is None or row.org_id != org_id or row.revoked_at is not None or row.kind != KIND:
        raise not_found("connection")
    if row.user_id is not None and user_id is not None and row.user_id != user_id:
        raise not_found("connection")
    return row


async def _may_manage(session: AsyncSession, org_id: str, user: User, personal: bool) -> None:
    role = await role_of(session, org_id, user.id)
    if role is None:
        raise ProblemError(404, "not_found", "organization not found")
    if not personal and role not in MANAGERS:
        raise forbidden("only owners and admins connect a service for the whole company")


def _problem(exc: ProviderError, *, prefix: str = "provider") -> ProblemError:
    status = PROBLEMS.get(exc.code, 502 if exc.permanent else 503)
    extra = {"retry_after": exc.retry_after} if exc.retry_after else {}
    return ProblemError(status, f"{prefix}_{exc.code}", str(exc), **extra)


async def _return_allowed(session: AsyncSession, rt: Runtime, url: str | None) -> str:
    home = rt.settings.public_url.rstrip("/")
    if not url:
        return f"{home}/"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise invalid("return_to must be an absolute address", field="return_to")
    origin = f"{parts.scheme}://{parts.netloc}"
    allowed = {
        f"{urlsplit(home).scheme}://{urlsplit(home).netloc}",
        f"{urlsplit(rt.settings.issuer).scheme}://{urlsplit(rt.settings.issuer).netloc}",
        *(o.rstrip("/") for o in rt.settings.integration_return_origins),
    }
    if origin not in allowed:
        trusted = select(OAuthClient).where(
            OAuthClient.first_party.is_(True), OAuthClient.disabled_at.is_(None)
        )
        for client in (await session.scalars(trusted)).all():
            for uri in client.redirect_uris or []:
                registered = urlsplit(str(uri))
                allowed.add(f"{registered.scheme}://{registered.netloc}")
    if origin not in allowed:
        raise invalid("return_to is not an address of a Resana app", field="return_to")
    return url


def _with(url: str, **params: str) -> str:
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in params]
    return urlunsplit(parts._replace(query=urlencode([*query, *params.items()])))


def _scopes(oauth: OAuth | None, config: dict[str, Any]) -> list[str]:
    if oauth is None:
        return []
    wanted = list(oauth.scopes)
    for name, extra in oauth.scopes_for.items():
        if config.get(name):
            wanted += [scope for scope in extra if scope not in wanted]
    return wanted


def authorize_url(
    rt: Runtime,
    driver: Driver,
    *,
    client_id: str,
    scopes: list[str],
    state: dict[str, Any],
) -> str:
    oauth = driver.provider.oauth
    if oauth is None:
        raise invalid(f"{driver.provider.id} does not sign in with OAuth", field="provider")
    verifier = random.token_urlsafe(48) if oauth.pkce else ""
    sealed = seal(
        json.dumps({**state, "v": verifier, "e": int(time.time()) + STATE_SECONDS}),
        purpose=STATE,
        context=driver.provider.id,
    )
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": callback_url(rt),
        "scope": " ".join(scopes),
        "state": f"{driver.provider.id}.{sealed}",
        **oauth.extra,
    }
    if oauth.pkce:
        params["code_challenge"] = pkce_challenge(verifier)
        params["code_challenge_method"] = "S256"
    base = rt.settings.integration_urls.get(f"{driver.provider.id}.authorize") or oauth.authorize_at
    return f"{base}?{urlencode(params)}"


async def _exchange(
    rt: Runtime, driver: Driver, *, client_id: str, client_secret: str, form: dict[str, str]
) -> dict[str, Any]:
    oauth = driver.provider.oauth
    if oauth is None:
        raise ProviderError("no OAuth", code="bad_request")
    url = rt.settings.integration_urls.get(f"{driver.provider.id}.token") or oauth.exchange_at
    response = await send(
        rt,
        driver.provider.id,
        "POST",
        url,
        data={**form, "client_id": client_id, "client_secret": client_secret},
        headers={"Accept": "application/json"},
    )
    body = response.json()
    if not isinstance(body, dict) or not body.get("access_token"):
        reason = str((body or {}).get("error_description") or (body or {}).get("error") or "")
        raise ProviderError(
            f"{driver.provider.id} gave no access token: {reason[:200]}", code="unauthorized"
        )
    return body


def _take(secrets: dict[str, Any], config: dict[str, Any], tokens: dict[str, Any]) -> None:
    secrets["access_token"] = str(tokens["access_token"])
    if tokens.get("refresh_token"):
        secrets["refresh_token"] = str(tokens["refresh_token"])
    if tokens.get("expires_in"):
        secrets["expires_at"] = time.time() + float(tokens["expires_in"])
    else:
        secrets.pop("expires_at", None)
    if tokens.get("scope"):
        config["scopes"] = str(tokens["scope"]).replace(",", " ").split()


async def fresh(link: Link, connection: Connection) -> None:
    expires = link.secrets.get("expires_at")
    oauth = link.provider.oauth
    if oauth is None or not expires or float(expires) - SKEW > time.time():
        return
    refresh = str(link.secrets.get("refresh_token") or "")
    if not refresh:
        connection.status = "expired"
        raise ProblemError(
            409, "connection_expired", f"{link.provider.name} has to be connected again"
        )
    try:
        tokens = await _exchange(
            link.rt,
            DRIVERS[link.provider.id],
            client_id=str(link.config.get("client_id") or ""),
            client_secret=str(link.secrets.get("client_secret") or ""),
            form={"grant_type": "refresh_token", "refresh_token": refresh},
        )
    except ProviderError as exc:
        if exc.permanent:
            connection.status = "expired"
            connection.last_error = str(exc)[:500]
        raise _problem(exc, prefix="connection") from exc
    _take(link.secrets, link.config, tokens)
    await link.saved()


async def create(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str,
    actor: User,
    provider: str,
    credentials: dict[str, Any],
    config: dict[str, Any],
    personal: bool,
    return_to: str | None,
    scopes: list[str] | None,
) -> tuple[Connection, str | None]:
    driver = driver_of(provider)
    spec = driver.provider
    personal = personal and spec.personal
    await _may_manage(session, org_id, actor, personal)
    if len(await listing(session, org_id, user_id=actor.id)) >= MAX_CONNECTIONS:
        raise ProblemError(409, "too_many_connections", f"at most {MAX_CONNECTIONS} connections")
    given = {**config, **credentials}
    app = _app(rt, spec.id)
    token = str(given.get("access_token") or "").strip()
    held: dict[str, Any] = {}
    shown: dict[str, Any] = {}
    for item in spec.fields:
        value = str(given.get(item.name) or "").strip()
        covered = spec.auth == "oauth2" and (bool(app.get(item.name)) or bool(token))
        if not value:
            if item.required and not covered:
                raise invalid(f"{item.label} is required", field=item.name)
            continue
        (held if item.secret else shown)[item.name] = value
    if spec.auth == "webhook_url":
        held["url"] = await webhooks.validate_url(rt, str(held.get("url") or ""))
    connection = Connection(
        id=new_id("conn"),
        org_id=org_id,
        user_id=actor.id if personal else None,
        provider=spec.id,
        kind=KIND,
        display_name=spec.name,
        status="pending",
        config={},
        created_by=actor.id,
    )
    authorize: str | None = None
    if spec.auth == "oauth2" and not token:
        client_id = str(shown.get("client_id") or app.get("client_id") or "")
        wanted = [s for s in (scopes or _scopes(spec.oauth, shown)) if s]
        shown["scopes_asked"] = wanted
        keep(connection, shown, held)
        authorize = authorize_url(
            rt,
            driver,
            client_id=client_id,
            scopes=wanted,
            state={
                "k": "connect",
                "c": connection.id,
                "r": await _return_allowed(session, rt, return_to),
            },
        )
        session.add(connection)
    else:
        if token:
            held["access_token"] = token
        keep(connection, shown, held)
        session.add(connection)
        await session.flush()
        link = link_for(session, rt, connection)
        try:
            seen = await driver.health(link)
        except ProviderError as exc:
            await session.delete(connection)
            raise ProblemError(
                422 if exc.permanent else 503, f"connection_{exc.code}", str(exc)
            ) from exc
        await link.saved()
        connection.status = "active"
        connection.verified_at = _now()
        connection.display_name = f"{spec.name}: {seen.get('account')}"[:160]
    await session.flush()
    await outbox.emit(
        session,
        "core.connection.created",
        key=connection.id,
        org_id=org_id,
        data={"connection_id": connection.id, "provider": spec.id, "kind": KIND},
    )
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": actor.id},
        action="connection.created",
        subject=connection.id,
        meta={"provider": spec.id, "status": connection.status},
    )
    return connection, authorize


async def reauthorize(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str,
    actor: User,
    connection_id: str,
    return_to: str | None,
) -> str:
    connection = await get(session, org_id, connection_id, user_id=actor.id)
    await _may_manage(session, org_id, actor, connection.user_id is not None)
    link = link_for(session, rt, connection)
    asked = list(connection.config.get("scopes_asked") or connection.config.get("scopes") or [])
    return authorize_url(
        rt,
        driver_of(connection.provider),
        client_id=str(link.config.get("client_id") or ""),
        scopes=asked,
        state={
            "k": "connect",
            "c": connection.id,
            "r": await _return_allowed(session, rt, return_to),
        },
    )


async def revoke(session: AsyncSession, *, org_id: str, actor: User, connection_id: str) -> None:
    connection = await get(session, org_id, connection_id, user_id=actor.id)
    await _may_manage(session, org_id, actor, connection.user_id is not None)
    connection.status = "revoked"
    connection.revoked_at = _now()
    connection.secret_sealed = None
    await outbox.emit(
        session,
        "core.connection.revoked",
        key=connection.id,
        org_id=org_id,
        data={"connection_id": connection.id, "provider": connection.provider},
    )
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": actor.id},
        action="connection.revoked",
        subject=connection.id,
        meta={"provider": connection.provider},
    )


async def check(session: AsyncSession, rt: Runtime, connection: Connection) -> dict[str, Any]:
    driver = driver_of(connection.provider)
    if connection.status == "pending":
        return {"status": "pending", "detail": "the sign-in at the provider is not finished"}
    link = link_for(session, rt, connection)
    try:
        await fresh(link, connection)
        seen = await driver.health(link)
    except ProviderError as exc:
        connection.status = "error"
        connection.last_error = str(exc)[:500]
        return {"status": "error", "detail": str(exc)[:300], "checked_at": _now().isoformat()}
    except ProblemError as exc:
        return {"status": connection.status, "detail": exc.detail, "checked_at": _now().isoformat()}
    await link.saved()
    connection.status = "active"
    connection.last_error = None
    connection.verified_at = _now()
    return {
        "status": "active",
        "detail": str(seen.get("account") or ""),
        "checked_at": connection.verified_at.isoformat(),
    }


def _state(raw: str) -> tuple[Driver, dict[str, Any]]:
    provider, _, sealed = raw.partition(".")
    driver = DRIVERS.get(provider)
    if driver is None or not sealed:
        raise ProblemError(400, "oauth_state", "this sign-in link is not valid")
    try:
        state = json.loads(unseal(sealed, purpose=STATE, context=provider))
    except (CryptoError, ValueError) as exc:
        raise ProblemError(400, "oauth_state", "this sign-in link is not valid") from exc
    if not isinstance(state, dict) or int(state.get("e") or 0) < time.time():
        raise ProblemError(400, "oauth_state", "this sign-in link has expired; start again")
    return driver, state


async def callback(session: AsyncSession, rt: Runtime, params: dict[str, str]) -> str:
    driver, state = _state(params.get("state") or "")
    back = str(state.get("r") or f"{rt.settings.public_url.rstrip('/')}/")
    provider = driver.provider.id
    if params.get("error") or not params.get("code"):
        reason = (params.get("error") or "no_code")[:60]
        return _with(back, status="error", provider=provider, reason=reason)
    form = {
        "grant_type": "authorization_code",
        "code": params["code"],
        "redirect_uri": callback_url(rt),
    }
    if state.get("v"):
        form["code_verifier"] = str(state["v"])
    if state.get("k") == "import":
        return await _imported(session, rt, driver, state, form, back)
    connection = await session.get(Connection, str(state.get("c") or ""))
    if connection is None or connection.revoked_at is not None or connection.kind != KIND:
        return _with(back, status="error", provider=provider, reason="connection_gone")
    link = link_for(session, rt, connection)
    try:
        tokens = await _exchange(
            rt,
            driver,
            client_id=str(link.config.get("client_id") or ""),
            client_secret=str(link.secrets.get("client_secret") or ""),
            form=form,
        )
        _take(link.secrets, link.config, tokens)
        seen = await driver.health(link)
    except ProviderError as exc:
        connection.status = "error"
        connection.last_error = str(exc)[:500]
        log.info("integration.oauth_failed", provider=provider, code=exc.code)
        return _with(
            back, status="error", provider=provider, reason=exc.code, connection=connection.id
        )
    await link.saved()
    connection.status = "active"
    connection.last_error = None
    connection.verified_at = _now()
    connection.display_name = f"{driver.provider.name}: {seen.get('account')}"[:160]
    await audit.record(
        session,
        org_id=connection.org_id,
        product="platform",
        actor={"type": "user", "id": connection.created_by},
        action="connection.authorized",
        subject=connection.id,
        meta={"provider": provider},
    )
    return _with(back, status="connected", provider=provider, connection=connection.id)


async def _org_app(
    session: AsyncSession, rt: Runtime, org_id: str, provider: str
) -> tuple[str, str]:
    app = _app(rt, provider)
    if app.get("client_id"):
        return str(app["client_id"]), str(app.get("client_secret") or "")
    for row in await listing(session, org_id):
        if row.provider == provider and row.kind == KIND and row.user_id is None:
            client_id = str((row.config or {}).get("client_id") or "")
            if client_id:
                return client_id, str(secrets_of(row).get("client_secret") or "")
    raise ProblemError(
        409, "provider_not_set_up", f"this company has not set up {provider} sign-in yet"
    )


async def import_start(
    session: AsyncSession, rt: Runtime, *, org_id: str, provider: str, return_to: str
) -> str:
    driver = driver_of(provider)
    oauth = driver.provider.oauth
    if oauth is None or not driver.provider.profile_import or driver.profile is None:
        raise invalid(f"{provider} cannot hand over a profile", field="provider")
    client_id, _ = await _org_app(session, rt, org_id, provider)
    return authorize_url(
        rt,
        driver,
        client_id=client_id,
        scopes=list(oauth.sign_in_scopes or oauth.scopes),
        state={"k": "import", "o": org_id, "r": await _return_allowed(session, rt, return_to)},
    )


async def _imported(
    session: AsyncSession,
    rt: Runtime,
    driver: Driver,
    state: dict[str, Any],
    form: dict[str, str],
    back: str,
) -> str:
    provider = driver.provider.id
    org_id = str(state.get("o") or "")
    try:
        client_id, client_secret = await _org_app(session, rt, org_id, provider)
        tokens = await _exchange(
            rt, driver, client_id=client_id, client_secret=client_secret, form=form
        )
        link = Link(
            rt=rt,
            provider=driver.provider,
            connection_id="",
            org_id=org_id,
            config={},
            secrets={"access_token": str(tokens["access_token"])},
        )
        profile = await driver.profile(link) if driver.profile else {}
        if provider == "github" and profile.get("login"):
            profile = await github.signals(link, {"username": profile["login"]})
    except ProviderError as exc:
        log.info("integration.import_failed", provider=provider, code=exc.code)
        return _with(back, status="error", provider=provider, reason=exc.code)
    except ProblemError as exc:
        return _with(back, status="error", provider=provider, reason=exc.code)
    token = random.token_urlsafe(24)
    await rt.cache.set(
        f"hub:import:{token}",
        {"provider": provider, "org_id": org_id, "profile": profile},
        ttl_seconds=IMPORT_SECONDS,
    )
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "candidate", "id": "anonymous"},
        action="integration.profile_imported",
        meta={"provider": provider},
    )
    return _with(back, status="imported", provider=provider, **{"import": token})


async def import_take(rt: Runtime, token: str) -> dict[str, Any]:
    key = f"hub:import:{token}"
    found = await rt.cache.get(key)
    if not isinstance(found, dict):
        raise not_found("profile")
    await rt.cache.delete(key)
    return found


async def member(session: AsyncSession, org_id: str, user_id: str | None) -> str | None:
    if not user_id:
        return None
    if await role_of(session, org_id, user_id) is None:
        raise ProblemError(404, "no_connection", "that person is not in this company")
    return user_id


async def choose(
    session: AsyncSession,
    org_id: str,
    provider: str,
    *,
    user_id: str | None = None,
    connection_id: str | None = None,
    personal: bool = False,
) -> Connection:
    driver_of(provider)
    rows = [
        row
        for row in await listing(session, org_id, user_id=user_id)
        if row.provider == provider and row.kind == KIND
    ]
    if connection_id:
        rows = [row for row in rows if row.id == connection_id]
    if personal:
        rows = [row for row in rows if row.user_id is not None and row.user_id == user_id]
    rows.sort(key=lambda row: (row.status != "active", row.user_id is None))
    if not rows:
        raise ProblemError(404, "no_connection", f"{provider} is not connected for this company")
    return rows[0]


async def run(
    session: AsyncSession,
    rt: Runtime,
    *,
    connection: Connection,
    action: str,
    arguments: dict[str, Any],
    actor: dict[str, str],
    product: str,
) -> dict[str, Any]:
    driver = driver_of(connection.provider)
    spec = driver.provider.action(action)
    handler = driver.actions.get(action)
    if spec is None or handler is None:
        raise ProblemError(404, "unknown_action", f"{connection.provider} cannot do {action}")
    if connection.status != "active":
        raise ProblemError(
            409, "connection_inactive", f"{driver.provider.name} is {connection.status}"
        )
    link = link_for(session, rt, connection)
    status = "ok"
    try:
        await fresh(link, connection)
    except ProblemError:
        await session.commit()
        raise
    try:
        result = await handler(link, arguments)
    except ProviderError as exc:
        status = exc.code
        if exc.code == "unauthorized":
            connection.status = "error"
            connection.last_error = str(exc)[:500]
        await _logged(session, connection, action, spec.cls, status, actor, product)
        await session.commit()
        raise _problem(exc) from exc
    await link.saved()
    await _logged(session, connection, action, spec.cls, status, actor, product)
    return result


async def _logged(
    session: AsyncSession,
    connection: Connection,
    action: str,
    cls: str,
    status: str,
    actor: dict[str, str],
    product: str,
) -> None:
    await audit.record(
        session,
        org_id=connection.org_id,
        product="platform",
        actor=actor,
        action="integration.call",
        subject=connection.id,
        meta={
            "provider": connection.provider,
            "action": action,
            "class": cls,
            "status": status,
            "product": product,
        },
    )


async def may_run(session: AsyncSession, org_id: str, user: User, cls: str) -> None:
    role = await role_of(session, org_id, user.id)
    if role is None:
        raise ProblemError(404, "not_found", "organization not found")
    if cls != "read" and role not in OPERATORS:
        raise forbidden("only owners, admins and recruiters act through a connected service")


async def inbound(
    session: AsyncSession,
    rt: Runtime,
    *,
    connection_id: str,
    key: str,
    method: str,
    headers: dict[str, str],
    query: dict[str, str],
    body: bytes,
) -> tuple[int, Any]:
    if not hmac.compare_digest(key, hook_key(connection_id)):
        raise not_found("webhook")
    connection = await session.get(Connection, connection_id)
    if connection is None or connection.revoked_at is not None or connection.kind != KIND:
        raise not_found("webhook")
    driver = driver_of(connection.provider)
    if not driver.provider.webhooks:
        raise not_found("webhook")
    link = link_for(session, rt, connection)
    if method == "GET":
        answer = driver.challenge(link, query) if driver.challenge else None
        if answer is None:
            raise ProblemError(403, "webhook_refused", "the verification did not match")
        return 200, answer
    if driver.verify is not None and not driver.verify(link, headers, body):
        raise ProblemError(401, "webhook_signature", "the signature did not match")
    try:
        payload = json.loads(body or b"{}")
    except ValueError as exc:
        raise ProblemError(400, "webhook_body", "the body is not JSON") from exc
    found = driver.events(link, payload) if driver.events else []
    for event in found:
        event_id = new_id("inb")
        await rt.cache.set(
            f"hub:inbound:{connection.org_id}:{event_id}",
            {"provider": connection.provider, "connection_id": connection.id, **event},
            ttl_seconds=INBOUND_SECONDS,
        )
        await outbox.emit(
            session,
            "core.integration.message",
            key=connection.id,
            org_id=connection.org_id,
            data={
                "event_id": event_id,
                "connection_id": connection.id,
                "provider": connection.provider,
                "kind": str(event.get("kind") or ""),
                "chat_id": ""
                if driver.provider.chat_is_personal
                else str(event.get("chat_id") or ""),
                "payload": str(event.get("payload") or "")[:PAYLOAD_LIMIT],
            },
        )
    await audit.record(
        session,
        org_id=connection.org_id,
        product="platform",
        actor={"type": "service", "id": connection.provider},
        action="integration.webhook",
        subject=connection.id,
        meta={"provider": connection.provider, "events": len(found)},
    )
    return 200, {"ok": True, "events": len(found)}


async def inbound_event(rt: Runtime, org_id: str, event_id: str) -> dict[str, Any]:
    found = await rt.cache.get(f"hub:inbound:{org_id}:{event_id}")
    if not isinstance(found, dict):
        raise not_found("event")
    return found


async def reach(
    session: AsyncSession,
    org_id: str,
    user_id: str,
    tool: str,
) -> tuple[Connection, str] | None:
    rows = [
        row
        for row in await listing(session, org_id, user_id=user_id)
        if row.kind == KIND and row.status == "active"
    ]
    rows.sort(key=lambda row: row.user_id is None)
    for row in rows:
        prefix = f"{row.provider}_"
        if tool.startswith(prefix) and driver_of(row.provider).provider.action(tool[len(prefix) :]):
            return row, tool[len(prefix) :]
    return None
