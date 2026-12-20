import base64
import hashlib
import hmac
import ipaddress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform.crypto import random_token, token_hash
from kadr_platform.errors import ProblemError
from kadr_platform.models import (
    AuthCode,
    Membership,
    OAuthClient,
    OAuthConsent,
    Org,
    Product,
    RefreshToken,
    User,
)
from kadr_platform.runtime import Runtime
from kadr_platform.services.accounts import avatar_color
from kadr_platform.settings import ClientConfig

BASE_SCOPES = ("openid", "profile", "email", "offline_access")
PLATFORM_AUDIENCE = "resana"
CODE_TTL = timedelta(minutes=2)


class OAuthError(Exception):
    def __init__(self, error: str, description: str, status: int = 400) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status


@dataclass(slots=True)
class AuthorizeRequest:
    client: OAuthClient
    redirect_uri: str
    scopes: list[str]
    state: str
    code_challenge: str | None
    nonce: str | None
    resource: str | None
    prompt: str | None
    login_hint: str | None
    ui_locales: str | None


def _loopback(uri: str) -> bool:
    host = urlsplit(uri).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def redirect_allowed(client: OAuthClient, uri: str) -> bool:
    if uri in client.redirect_uris:
        return True
    if client.kind in ("public", "agent") and _loopback(uri):
        target = urlsplit(uri)
        for registered in client.redirect_uris:
            allowed = urlsplit(registered)
            if (
                _loopback(registered)
                and allowed.path == target.path
                and allowed.scheme == target.scheme
            ):
                return True
    return False


async def bootstrap_clients(session: AsyncSession, configs: list[ClientConfig]) -> None:
    for config in configs:
        client = await session.get(OAuthClient, config.id)
        secret = config.secret.get_secret_value() if config.secret else None
        if client is None:
            client = OAuthClient(id=config.id, name=config.name, kind=config.kind)
            session.add(client)
        client.name = config.name
        client.kind = config.kind
        client.secret_hash = token_hash(secret) if secret else None
        client.redirect_uris = list(config.redirect_uris)
        client.post_logout_redirect_uris = list(config.post_logout_redirect_uris)
        client.product = config.product
        client.first_party = config.first_party
        client.allowed_scopes = list(config.allowed_scopes)
        client.disabled_at = None
    await session.flush()


async def authenticate_client(
    session: AsyncSession, *, client_id: str, secret: str | None
) -> OAuthClient:
    client = await session.get(OAuthClient, client_id)
    if client is None or client.disabled_at is not None:
        raise OAuthError("invalid_client", "unknown client", 401)
    if client.secret_hash:
        if not secret or not hmac.compare_digest(client.secret_hash, token_hash(secret)):
            raise OAuthError("invalid_client", "client authentication failed", 401)
    elif client.kind not in ("public", "agent"):
        raise OAuthError("invalid_client", "client authentication failed", 401)
    return client


async def known_scopes(session: AsyncSession) -> dict[str, dict[str, str]]:
    scopes: dict[str, dict[str, str]] = {}
    for product in (await session.scalars(select(Product))).all():
        for scope in product.scopes:
            scopes[str(scope["name"])] = {**scope, "product": product.id}
    return scopes


async def parse_authorize(session: AsyncSession, params: dict[str, str]) -> AuthorizeRequest:
    client_id = params.get("client_id", "")
    client = await session.get(OAuthClient, client_id)
    if client is None or client.disabled_at is not None:
        raise OAuthError("invalid_client", "unknown client")
    redirect_uri = params.get("redirect_uri", "")
    if not redirect_allowed(client, redirect_uri):
        raise OAuthError("invalid_request", "redirect_uri is not registered for this client")
    if params.get("response_type") != "code":
        raise OAuthError(
            "unsupported_response_type", "only the authorization code flow is supported"
        )
    challenge = params.get("code_challenge") or None
    if challenge and params.get("code_challenge_method", "S256") != "S256":
        raise OAuthError("invalid_request", "only S256 PKCE is supported")
    if client.kind in ("public", "agent", "web") and not challenge:
        raise OAuthError("invalid_request", "PKCE (S256) is required")
    catalog = await known_scopes(session)
    requested = [s for s in params.get("scope", "openid").split() if s]
    scopes = [s for s in dict.fromkeys(requested) if s in BASE_SCOPES or s in catalog]
    if client.kind == "agent" or client.kind == "public":
        allowed_agent = await agent_scopes(session)
        scopes = [s for s in scopes if s in BASE_SCOPES or s in allowed_agent]
    if "openid" not in scopes:
        scopes.insert(0, "openid")
    return AuthorizeRequest(
        client=client,
        redirect_uri=redirect_uri,
        scopes=scopes,
        state=params.get("state", ""),
        code_challenge=challenge,
        nonce=params.get("nonce") or None,
        resource=params.get("resource") or None,
        prompt=params.get("prompt") or None,
        login_hint=params.get("login_hint") or None,
        ui_locales=params.get("ui_locales") or None,
    )


async def agent_scopes(session: AsyncSession) -> set[str]:
    out: set[str] = set()
    for product in (await session.scalars(select(Product))).all():
        out.update(product.agent_scopes)
    return out


async def needs_consent(session: AsyncSession, user: User, request: AuthorizeRequest) -> bool:
    if request.client.first_party:
        return False
    consent = await session.get(OAuthConsent, (user.id, request.client.id))
    if consent is None:
        return True
    return not set(request.scopes) <= set(consent.scopes)


async def grant_consent(
    session: AsyncSession, user: User, client: OAuthClient, scopes: list[str]
) -> None:
    consent = await session.get(OAuthConsent, (user.id, client.id))
    now = datetime.now(UTC)
    if consent is None:
        session.add(
            OAuthConsent(
                user_id=user.id, client_id=client.id, scopes=sorted(set(scopes)), granted_at=now
            )
        )
    else:
        consent.scopes = sorted(set(consent.scopes) | set(scopes))
        consent.granted_at = now
    await session.flush()


async def revoke_consent(session: AsyncSession, user: User, client_id: str) -> None:
    consent = await session.get(OAuthConsent, (user.id, client_id))
    if consent is not None:
        await session.delete(consent)
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.client_id == client_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def issue_code(
    session: AsyncSession,
    user: User,
    request: AuthorizeRequest,
    *,
    session_id: str,
    auth_time: datetime,
) -> str:
    code = random_token(32)
    now = datetime.now(UTC)
    catalog = await known_scopes(session)
    scopes = [
        s for s in request.scopes if user.is_staff or catalog.get(s, {}).get("staff_only") != "true"
    ]
    session.add(
        AuthCode(
            code_hash=token_hash(code),
            client_id=request.client.id,
            user_id=user.id,
            session_id=session_id,
            redirect_uri=request.redirect_uri,
            code_challenge=request.code_challenge,
            nonce=request.nonce,
            scope=" ".join(scopes),
            resource=request.resource,
            auth_time=auth_time,
            expires_at=now + CODE_TTL,
        )
    )
    await session.flush()
    return code


def _pkce_ok(verifier: str, challenge: str) -> bool:
    digest = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    return hmac.compare_digest(digest, challenge)


async def _orgs(session: AsyncSession, user_id: str) -> list[tuple[Org, str]]:
    rows = (
        await session.execute(
            select(Org, Membership.role)
            .join(Membership, Membership.org_id == Org.id)
            .where(Membership.user_id == user_id, Org.deleted_at.is_(None))
            .order_by(Org.created_at)
        )
    ).all()
    return [(org, role) for org, role in rows]


async def _audiences(session: AsyncSession, scopes: list[str], client: OAuthClient) -> list[str]:
    catalog = await known_scopes(session)
    products = {catalog[s]["product"] for s in scopes if s in catalog}
    if client.product:
        products.add(client.product)
    return [*sorted(products), PLATFORM_AUDIENCE]


async def _tokens(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    client: OAuthClient,
    scope: str,
    resource: str | None,
    nonce: str | None,
    session_id: str | None,
    auth_time: datetime,
    family_id: str | None = None,
) -> dict[str, Any]:
    settings = rt.settings
    scopes = scope.split()
    orgs = await _orgs(session, user.id)
    agent = client.kind in ("agent", "public") and not client.first_party
    claims: dict[str, Any] = {
        "sub": user.id,
        "aud": await _audiences(session, scopes, client),
        "azp": client.id,
        "client_id": client.id,
        "scope": scope,
        "name": user.name,
        "email": user.email,
        "locale": user.locale,
        "orgs": [org.id for org, _ in orgs],
        "resana_actor": "agent" if agent else "user",
        "auth_time": int(auth_time.timestamp()),
        "jti": new_id("rt"),
    }
    if session_id:
        claims["sid"] = session_id
    if agent:
        claims["agent_id"] = f"agt_{client.id}"
        claims["agent_name"] = client.name
        claims["act"] = {"sub": f"agt_{client.id}"}
    access = await rt.keys.sign(claims, settings.access_token_ttl)
    body: dict[str, Any] = {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": settings.access_token_ttl,
        "scope": scope,
    }
    if "openid" in scopes:
        id_claims: dict[str, Any] = {
            "sub": user.id,
            "aud": client.id,
            "azp": client.id,
            "auth_time": int(auth_time.timestamp()),
            "name": user.name,
            "email": user.email,
            "email_verified": user.email_verified_at is not None,
            "locale": user.locale,
            "orgs": [org.id for org, _ in orgs],
        }
        if nonce:
            id_claims["nonce"] = nonce
        if session_id:
            id_claims["sid"] = session_id
        body["id_token"] = await rt.keys.sign(id_claims, settings.access_token_ttl)
    if "offline_access" in scopes or client.kind == "web":
        refresh = random_token(40)
        now = datetime.now(UTC)
        session.add(
            RefreshToken(
                id=new_id("rt"),
                token_hash=token_hash(refresh),
                family_id=family_id or new_id("rt"),
                user_id=user.id,
                client_id=client.id,
                scope=scope,
                resource=resource,
                session_id=session_id,
                created_at=now,
                expires_at=now + timedelta(days=settings.refresh_token_days),
            )
        )
        body["refresh_token"] = refresh
    await session.flush()
    return body


async def exchange_code(
    session: AsyncSession,
    rt: Runtime,
    client: OAuthClient,
    *,
    code: str,
    redirect_uri: str,
    verifier: str | None,
) -> dict[str, Any]:
    row = await session.get(AuthCode, token_hash(code), with_for_update=True)
    now = datetime.now(UTC)
    if row is None or row.client_id != client.id or row.expires_at < now:
        raise OAuthError("invalid_grant", "the authorization code is invalid or expired")
    if row.used_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == row.user_id,
                RefreshToken.client_id == client.id,
                RefreshToken.created_at >= row.auth_time,
            )
            .values(revoked_at=now)
        )
        raise OAuthError("invalid_grant", "the authorization code was already used")
    if row.redirect_uri != redirect_uri:
        raise OAuthError("invalid_grant", "redirect_uri does not match")
    if row.code_challenge and not (verifier and _pkce_ok(verifier, row.code_challenge)):
        raise OAuthError("invalid_grant", "PKCE verification failed")
    row.used_at = now
    user = await session.get(User, row.user_id)
    if user is None or user.disabled_at is not None:
        raise OAuthError("invalid_grant", "the account is not available")
    return await _tokens(
        session,
        rt,
        user=user,
        client=client,
        scope=row.scope,
        resource=row.resource,
        nonce=row.nonce,
        session_id=row.session_id,
        auth_time=row.auth_time,
    )


async def refresh(
    session: AsyncSession, rt: Runtime, client: OAuthClient, *, token: str, scope: str | None
) -> dict[str, Any]:
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(token)).with_for_update()
    )
    now = datetime.now(UTC)
    if row is None or row.client_id != client.id:
        raise OAuthError("invalid_grant", "unknown refresh token")
    if row.used_at is not None or row.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id)
            .values(revoked_at=now)
        )
        raise OAuthError("invalid_grant", "refresh token reuse detected; sign in again")
    if row.expires_at < now:
        raise OAuthError("invalid_grant", "the refresh token has expired")
    user = await session.get(User, row.user_id)
    if user is None or user.disabled_at is not None:
        raise OAuthError("invalid_grant", "the account is not available")
    granted = row.scope.split()
    narrowed = [s for s in (scope or row.scope).split() if s in granted] or granted
    row.used_at = now
    return await _tokens(
        session,
        rt,
        user=user,
        client=client,
        scope=" ".join(narrowed),
        resource=row.resource,
        nonce=None,
        session_id=row.session_id,
        auth_time=row.created_at,
        family_id=row.family_id,
    )


async def client_credentials(
    session: AsyncSession, rt: Runtime, client: OAuthClient, *, scope: str | None
) -> dict[str, Any]:
    if client.kind != "service":
        raise OAuthError("unauthorized_client", "this client cannot use client_credentials")
    granted = "platform"
    audiences = [PLATFORM_AUDIENCE]
    if client.product:
        audiences.insert(0, client.product)
    if scope:
        allowed = set(client.allowed_scopes or [])
        kept = [
            s
            for s in scope.split()
            if s == "platform" or s.startswith(f"{client.product}.") or s in allowed
        ]
        granted = " ".join(dict.fromkeys(kept)) or "platform"
        for name in kept:
            target = name.split(".", 1)[0]
            if name in allowed and target not in audiences:
                audiences.insert(-1, target)
    ttl = rt.settings.service_token_ttl
    token = await rt.keys.sign(
        {
            "sub": client.id,
            "aud": audiences,
            "azp": client.id,
            "client_id": client.id,
            "resana_actor": "service",
            "product": client.product,
            "scope": granted,
            "jti": new_id("rt"),
        },
        ttl,
    )
    return {"access_token": token, "token_type": "Bearer", "expires_in": ttl, "scope": granted}


async def revoke_token(session: AsyncSession, client: OAuthClient, token: str) -> None:
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(token))
    )
    if row is not None and row.client_id == client.id:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id)
            .values(revoked_at=datetime.now(UTC))
        )


async def userinfo(session: AsyncSession, user: User) -> dict[str, Any]:
    orgs = await _orgs(session, user.id)
    return {
        "sub": user.id,
        "name": user.name,
        "email": user.email,
        "email_verified": user.email_verified_at is not None,
        "phone_number": user.phone,
        "phone_number_verified": user.phone_verified_at is not None,
        "locale": user.locale,
        "zoneinfo": user.timezone,
        "avatar_color": avatar_color(user.id),
        "orgs": [
            {"id": org.id, "name": org.name, "name_en": org.name_en, "slug": org.slug, "role": role}
            for org, role in orgs
        ],
    }


async def register_dynamic(
    session: AsyncSession, rt: Runtime, metadata: dict[str, Any]
) -> dict[str, Any]:
    if not rt.settings.allow_dynamic_registration:
        raise OAuthError("access_denied", "dynamic client registration is disabled", 403)
    uris = [str(u) for u in metadata.get("redirect_uris") or []]
    if not uris:
        raise OAuthError("invalid_redirect_uri", "at least one redirect_uri is required")
    for uri in uris:
        parts = urlsplit(uri)
        if parts.fragment or not parts.scheme:
            raise OAuthError("invalid_redirect_uri", f"{uri} is not allowed")
        if parts.scheme == "http" and not _loopback(uri):
            raise OAuthError(
                "invalid_redirect_uri", "plain http is only allowed for loopback addresses"
            )
    method = str(metadata.get("token_endpoint_auth_method") or "none")
    if method not in ("none", "client_secret_basic", "client_secret_post"):
        raise OAuthError("invalid_client_metadata", "unsupported token_endpoint_auth_method")
    name = str(metadata.get("client_name") or "MCP client")[:120]
    client_id = new_id("cli")
    secret = random_token(32) if method != "none" else None
    session.add(
        OAuthClient(
            id=client_id,
            name=name,
            kind="agent",
            secret_hash=token_hash(secret) if secret else None,
            redirect_uris=uris,
            post_logout_redirect_uris=[],
            first_party=False,
            dynamic=True,
            logo_uri=metadata.get("logo_uri"),
            client_uri=metadata.get("client_uri"),
        )
    )
    await session.flush()
    body: dict[str, Any] = {
        "client_id": client_id,
        "client_id_issued_at": int(datetime.now(UTC).timestamp()),
        "client_name": name,
        "redirect_uris": uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": method,
    }
    if secret:
        body["client_secret"] = secret
        body["client_secret_expires_at"] = 0
    if metadata.get("scope"):
        body["scope"] = str(metadata["scope"])
    return body


def raise_for_problem(exc: OAuthError) -> ProblemError:
    return ProblemError(exc.status, exc.error, exc.description)
