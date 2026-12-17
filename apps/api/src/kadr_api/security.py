import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Annotated, Any, Literal

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from kadr_api.domain.permissions import Role
from kadr_api.errors import ProblemError
from kadr_api.settings import get_settings

bearer = HTTPBearer(auto_error=False)

ActorType = Literal["user", "agent", "service"]

ALL_SCOPES = frozenset(
    {
        "kadr.jobs:read",
        "kadr.jobs:write",
        "kadr.publications:write",
        "kadr.applications:read",
        "kadr.applications:write",
        "kadr.candidates:read",
        "kadr.candidates:write",
        "kadr.interviews:read",
        "kadr.interviews:write",
        "kadr.offers:read",
        "kadr.offers:write",
        "kadr.reports:read",
        "kadr.settings:read",
        "kadr.settings:write",
        "kadr.referrals:write",
        "kadr.transfers:write",
        "kadr.handoffs:read",
        "kadr.privacy:write",
    }
)


CORE_ACTOR = "resana-core"
AGENT_SCOPES = (
    "kadr.jobs:read",
    "kadr.jobs:write",
    "kadr.publications:write",
    "kadr.applications:read",
    "kadr.applications:write",
    "kadr.candidates:read",
    "kadr.interviews:read",
    "kadr.interviews:write",
    "kadr.offers:read",
    "kadr.offers:write",
    "kadr.reports:read",
)


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    actor_type: ActorType
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False)
    name: str = ""
    role: Role | None = None
    agent_id: str | None = None
    client_id: str | None = None
    via_core: bool = False

    @property
    def is_human(self) -> bool:
        return self.actor_type == "user"

    @property
    def actor(self) -> dict[str, str]:
        return {"type": self.actor_type, "id": self.agent_id or self.sub}

    def with_role(self, role: Role, name: str) -> Principal:
        return replace(self, role=role, name=name or self.name)

    @property
    def tenant(self) -> str:
        if self.org_id is None:
            raise ProblemError(400, "org-required")
        return self.org_id


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(get_settings().oidc_jwks_url, cache_keys=True, lifespan=300)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    key = _jwks().get_signing_key_from_jwt(token)
    return dict(
        jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer.rstrip("/"),
        )
    )


async def verify(token: str) -> dict[str, Any]:
    try:
        return await anyio.to_thread.run_sync(decode_token, token)
    except jwt.PyJWTError as exc:
        raise ProblemError(401, "invalid-token") from exc


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    bound = claims.get("org_id")
    if bound and org_id and bound != org_id:
        raise ProblemError(403, "forbidden", "token belongs to a different organization")
    org_id = org_id or bound
    actor: ActorType = claims.get("resana_actor", "user")
    if actor not in ("user", "agent", "service"):
        raise ProblemError(401, "invalid-token")
    raw_act = claims.get("act")
    act: dict[str, Any] = raw_act if isinstance(raw_act, dict) else {}
    if claims.get("token_type") == "service":
        actor = "service"
    elif act or claims.get("token_type") == "exchanged":
        actor = "agent"
    scopes = frozenset(str(claims.get("scope", "")).split())
    return Principal(
        sub=str(claims["sub"]),
        actor_type=actor,
        scopes=scopes,
        org_id=org_id,
        token=token,
        name=str(claims.get("name", "")),
        agent_id=claims.get("agent_id") or act.get("agent") or act.get("sub"),
        client_id=claims.get("client_id") or claims.get("azp"),
        via_core=act.get("sub") == CORE_ACTOR and bool(act.get("agent")),
    )


class MembershipCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._data: dict[str, tuple[float, dict[str, tuple[str, str]]]] = {}

    def get(self, org_id: str) -> dict[str, tuple[str, str]] | None:
        hit = self._data.get(org_id)
        if hit and time.monotonic() - hit[0] < self._ttl:
            return hit[1]
        return None

    def put(self, org_id: str, members: dict[str, tuple[str, str]]) -> None:
        self._data[org_id] = (time.monotonic(), members)

    def invalidate(self, org_id: str) -> None:
        self._data.pop(org_id, None)


async def current_principal(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[str | None, Header()] = None,
) -> Principal:
    if creds is None:
        raise ProblemError(401, "unauthenticated")
    claims = await verify(creds.credentials)
    principal = principal_from_claims(claims, creds.credentials, x_resana_org)
    if principal.actor_type == "service" or principal.org_id is None:
        return principal
    resolver = request.app.state.membership
    role, name = await resolver(principal.org_id, principal.sub)
    if role is None or role == Role.EMPLOYEE:
        raise ProblemError(403, "not-org-member")
    return principal.with_role(role, name)


Authed = Annotated[Principal, Depends(current_principal)]


def require(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: Authed) -> Principal:
        if principal.org_id is None:
            raise ProblemError(400, "org-required")
        if principal.role is None:
            raise ProblemError(403, "not-org-member")
        if scope not in principal.scopes:
            raise ProblemError(403, "insufficient-scope", required_scope=scope)
        return principal

    return dependency


async def require_service(principal: Authed) -> Principal:
    if (
        principal.actor_type != "service"
        or principal.client_id not in get_settings().trusted_service_clients
    ):
        raise ProblemError(403, "forbidden", "internal API is for Kadr's own services")
    return principal


def ensure_human(
    principal: Principal, detail: str | None = None, *, draft_id: str | None = None
) -> None:
    if not principal.is_human:
        extra = {"draft_id": draft_id} if draft_id else {}
        raise ProblemError(403, "requires-human", detail, **extra)


Service = Annotated[Principal, Depends(require_service)]
JobsRead = Annotated[Principal, Depends(require("kadr.jobs:read"))]
JobsWrite = Annotated[Principal, Depends(require("kadr.jobs:write"))]
PublicationsWrite = Annotated[Principal, Depends(require("kadr.publications:write"))]
AppsRead = Annotated[Principal, Depends(require("kadr.applications:read"))]
AppsWrite = Annotated[Principal, Depends(require("kadr.applications:write"))]
CandidatesRead = Annotated[Principal, Depends(require("kadr.candidates:read"))]
CandidatesWrite = Annotated[Principal, Depends(require("kadr.candidates:write"))]
InterviewsRead = Annotated[Principal, Depends(require("kadr.interviews:read"))]
InterviewsWrite = Annotated[Principal, Depends(require("kadr.interviews:write"))]
OffersRead = Annotated[Principal, Depends(require("kadr.offers:read"))]
OffersWrite = Annotated[Principal, Depends(require("kadr.offers:write"))]
ReportsRead = Annotated[Principal, Depends(require("kadr.reports:read"))]
SettingsRead = Annotated[Principal, Depends(require("kadr.settings:read"))]
SettingsWrite = Annotated[Principal, Depends(require("kadr.settings:write"))]
ReferralsWrite = Annotated[Principal, Depends(require("kadr.referrals:write"))]
PrivacyWrite = Annotated[Principal, Depends(require("kadr.privacy:write"))]
