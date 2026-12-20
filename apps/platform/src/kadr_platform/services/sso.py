import base64
import contextlib
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import jwt
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id, stable_id
from kadr_platform import audit, outbox
from kadr_platform.crypto import CryptoError, random_token, seal, unseal
from kadr_platform.errors import ProblemError
from kadr_platform.models import Membership, Org, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import accounts, orgs
from kadr_platform.settings import SsoProvider

log = structlog.get_logger(__name__)

STATE_PURPOSE = "sso-state"
IDENTITY_SEAL = "sso-identity"
STATE_TTL_SECONDS = 600
CACHE_SECONDS = 300
_cache: dict[str, tuple[float, Any]] = {}


@dataclass(frozen=True, slots=True)
class Discovery:
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    end_session_endpoint: str | None


@dataclass(frozen=True, slots=True)
class Completion:
    claims: dict[str, Any]
    next_url: str
    id_token: str


def failed(detail: str, status: int = 400) -> ProblemError:
    return ProblemError(status, "sso_failed", detail)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def pkce_challenge(verifier: str) -> str:
    return _b64url(hashlib.sha256(verifier.encode()).digest())


def clear_cache() -> None:
    _cache.clear()


async def discover(rt: Runtime, provider: SsoProvider) -> Discovery:
    key = f"discovery:{provider.issuer}"
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        found: Discovery = hit[1]
        return found
    url = provider.backchannel(f"{provider.issuer.rstrip('/')}/.well-known/openid-configuration")
    try:
        res = await rt.http.get(url, timeout=provider.timeout_seconds)
    except Exception as exc:
        log.warning("sso.discovery_unreachable", url=url, error=repr(exc))
        raise failed("the sign-in service is unreachable", 502) from exc
    if res.status_code != 200:
        raise failed("the sign-in service is unavailable", 502)
    body = res.json()
    result = Discovery(
        issuer=str(body["issuer"]).rstrip("/"),
        authorization_endpoint=str(body["authorization_endpoint"]),
        token_endpoint=provider.backchannel(str(body["token_endpoint"])),
        jwks_uri=provider.backchannel(str(body["jwks_uri"])),
        end_session_endpoint=body.get("end_session_endpoint"),
    )
    _cache[key] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def authorize_url(
    provider: SsoProvider,
    found: Discovery,
    *,
    redirect_uri: str,
    next_url: str,
    locale: str,
) -> tuple[str, str]:
    state = random_token(24)
    nonce = random_token(24)
    verifier = random_token(48)
    params = {
        "response_type": "code",
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri,
        "scope": provider.scopes,
        "state": state,
        "nonce": nonce,
        "code_challenge": pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "ui_locales": locale,
    }
    sealed = seal(
        json.dumps(
            {"s": state, "n": nonce, "v": verifier, "next": next_url, "t": int(time.time())}
        ),
        purpose=STATE_PURPOSE,
    )
    return f"{found.authorization_endpoint}?{urlencode(params)}", sealed


async def _jwks(rt: Runtime, provider: SsoProvider, found: Discovery) -> jwt.PyJWKSet:
    key = f"jwks:{found.jwks_uri}"
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        cached: jwt.PyJWKSet = hit[1]
        return cached
    res = await rt.http.get(found.jwks_uri, timeout=provider.timeout_seconds)
    if res.status_code != 200:
        raise failed("the sign-in service keys are unavailable", 502)
    keys = jwt.PyJWKSet.from_dict(res.json())
    _cache[key] = (time.monotonic() + CACHE_SECONDS, keys)
    return keys


async def verify_id_token(
    rt: Runtime, provider: SsoProvider, found: Discovery, token: str, *, nonce: str
) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise failed("the sign-in service returned an unreadable identity") from exc
    kid = header.get("kid")
    keys = await _jwks(rt, provider, found)
    matches = [k for k in keys.keys if kid is None or k.key_id == kid]
    if not matches:
        _cache.pop(f"jwks:{found.jwks_uri}", None)
        keys = await _jwks(rt, provider, found)
        matches = [k for k in keys.keys if kid is None or k.key_id == kid]
    if not matches:
        raise failed("the identity was signed with an unknown key")
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            matches[0].key,
            algorithms=["RS256", "ES256", "PS256"],
            audience=provider.client_id,
            issuer=found.issuer,
            leeway=30,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise failed("the identity could not be verified") from exc
    if claims.get("nonce") != nonce:
        raise failed("the sign-in request does not match this browser")
    return claims


async def complete(
    rt: Runtime,
    provider: SsoProvider,
    *,
    redirect_uri: str,
    sealed_state: str,
    code: str,
    state: str,
) -> Completion:
    try:
        saved = json.loads(unseal(sealed_state, purpose=STATE_PURPOSE))
    except (CryptoError, ValueError) as exc:
        raise failed("the sign-in request expired; start again") from exc
    if not code or saved.get("s") != state:
        raise failed("the sign-in request does not match this browser")
    if time.time() - float(saved.get("t", 0)) > STATE_TTL_SECONDS:
        raise failed("the sign-in request expired; start again")
    found = await discover(rt, provider)
    try:
        res = await rt.http.post(
            found.token_endpoint,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": str(saved["v"]),
                "client_id": provider.client_id,
            },
            auth=(provider.client_id, provider.secret()),
            timeout=provider.timeout_seconds,
        )
    except Exception as exc:
        raise failed("the sign-in service is unreachable", 502) from exc
    if res.status_code != 200:
        log.warning("sso.token_rejected", status=res.status_code, body=res.text[:300])
        raise failed("the sign-in service did not accept this sign-in")
    id_token = str(res.json().get("id_token") or "")
    if not id_token:
        raise failed("the sign-in service returned no identity")
    claims = await verify_id_token(rt, provider, found, id_token, nonce=str(saved["n"]))
    return Completion(claims=claims, next_url=str(saved.get("next") or ""), id_token=id_token)


def display_name(claims: dict[str, Any], email: str) -> str:
    for candidate in (
        claims.get("name"),
        " ".join(str(claims.get(k) or "") for k in ("given_name", "family_name")).strip(),
        claims.get("preferred_username"),
    ):
        text = " ".join(str(candidate or "").split())
        if len(text) >= 2 and "@" not in text:
            return text[:160]
    return email.split("@", 1)[0][:160] or "Resana user"


async def link_user(
    session: AsyncSession, rt: Runtime, provider: SsoProvider, claims: dict[str, Any]
) -> User:
    subject = str(claims["sub"])
    email = accounts.clean_email(str(claims.get("email") or "")) if claims.get("email") else ""
    verified = bool(claims.get("email_verified"))
    user = await session.scalar(select(User).where(User.sso_subject == subject))
    trusted_email = verified or not provider.require_verified_email
    if user is None and email and provider.link_by_email and trusted_email:
        user = await accounts.user_by_email(session, email)
        if user is not None and user.sso_subject not in (None, subject):
            raise failed("this email is already linked to another single sign-on account", 409)
    now = datetime.now(UTC)
    created = False
    if user is None:
        if not email:
            raise failed("the single sign-on account has no email address")
        if provider.require_verified_email and not verified:
            raise failed("verify your email address with the single sign-on service first")
        locale = str(claims.get("locale") or "en")[:2]
        user = User(
            id=new_id("usr"),
            email=email,
            name=display_name(claims, email),
            password_hash=None,
            locale=locale if locale in ("fa", "en") else "en",
            is_staff=email in {e.lower() for e in rt.settings.staff_emails},
            profile={},
        )
        session.add(user)
        created = True
    if user.disabled_at is not None:
        raise failed("this account is disabled", 403)
    user.sso_subject = subject
    if verified and user.email_verified_at is None:
        user.email_verified_at = now
    await session.flush()
    await audit.record(
        session,
        org_id=None,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="sso.created" if created else "sso.linked",
        subject=user.id,
        meta={"issuer": str(claims.get("iss") or "")},
    )
    return user


def org_entries(raw: Any) -> list[tuple[str, str | None, str | None]]:
    if isinstance(raw, str):
        return [(raw, None, None)]
    if isinstance(raw, list):
        return [(str(item), None, None) for item in raw if isinstance(item, str) and item]
    if isinstance(raw, dict):
        out: list[tuple[str, str | None, str | None]] = []
        for alias, info in raw.items():
            details = info if isinstance(info, dict) else {}
            ident = details.get("id")
            name = details.get("name")
            out.append((str(alias), str(ident) if ident else None, str(name) if name else None))
        return out
    return []


async def sync_orgs(
    session: AsyncSession, provider: SsoProvider, user: User, claims: dict[str, Any]
) -> list[str]:
    joined: list[str] = []
    role = provider.default_role if provider.default_role in orgs.ROLES else "viewer"
    for alias, idp_id, name in org_entries(claims.get(provider.org_claim)):
        slug = orgs.slugify(alias)
        if not slug:
            continue
        org = await session.scalar(select(Org).where(Org.slug == slug, Org.deleted_at.is_(None)))
        if org is None:
            if not provider.create_orgs:
                continue
            org = await orgs.create_org(
                session,
                user=user,
                name=name or alias,
                name_en=name or alias,
                org_id=stable_id("org", idp_id) if idp_id else None,
                slug=slug,
            )
            joined.append(org.id)
            continue
        if await session.get(Membership, (org.id, user.id)) is not None:
            continue
        session.add(
            Membership(org_id=org.id, user_id=user.id, role=role, created_at=datetime.now(UTC))
        )
        await outbox.emit(
            session,
            "core.member.added",
            key=f"{org.id}:{user.id}",
            org_id=org.id,
            data={"org_id": org.id, "user_id": user.id, "role": role},
        )
        await audit.record(
            session,
            org_id=org.id,
            product="platform",
            actor={"type": "user", "id": user.id},
            action="member.joined",
            subject=user.id,
            meta={"role": role, "via": "sso"},
        )
        joined.append(org.id)
    await session.flush()
    return joined


def seal_id_token(token: str) -> str:
    return seal(token, purpose=IDENTITY_SEAL)


def end_session_url(
    found: Discovery, provider: SsoProvider, *, sealed_id_token: str | None, post_logout: str
) -> str | None:
    if not provider.end_session or not found.end_session_endpoint:
        return None
    params = {"client_id": provider.client_id, "post_logout_redirect_uri": post_logout}
    if sealed_id_token:
        with contextlib.suppress(CryptoError):
            params["id_token_hint"] = unseal(sealed_id_token, purpose=IDENTITY_SEAL)
    return f"{found.end_session_endpoint}?{urlencode(params)}"
