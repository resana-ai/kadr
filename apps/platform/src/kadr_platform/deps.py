from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_platform.errors import ProblemError
from kadr_platform.models import IdempotencyRecord, Membership, OAuthClient, Org, User
from kadr_platform.runtime import Runtime


def runtime(request: Request) -> Runtime:
    rt: Runtime = request.app.state.rt
    return rt


Rt = Annotated[Runtime, Depends(runtime)]


async def db_session(rt: Rt) -> AsyncIterator[AsyncSession]:
    async with rt.sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@dataclass(slots=True)
class Caller:
    kind: str
    sub: str
    client_id: str
    product: str | None
    scopes: frozenset[str]
    claims: dict[str, Any] = field(repr=False)
    user: User | None = None

    @property
    def actor(self) -> dict[str, str]:
        if self.kind == "agent":
            return {
                "type": "agent",
                "id": str(self.claims.get("agent_id")),
                "on_behalf_of": self.sub,
            }
        return {"type": self.kind, "id": self.sub}

    @property
    def me(self) -> User:
        if self.user is None:
            raise ProblemError(403, "forbidden", "this endpoint needs a user token")
        return self.user

    @property
    def product_or_platform(self) -> str:
        return self.product or "platform"


async def caller(request: Request, rt: Rt, session: Db) -> Caller:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ProblemError(401, "unauthenticated", "a bearer token is required")
    try:
        claims = await rt.keys.verify(header[7:].strip(), audience="resana")
    except jwt.PyJWTError as exc:
        raise ProblemError(401, "invalid_token", "the access token is invalid or expired") from exc
    kind = str(claims.get("resana_actor") or "user")
    client_id = str(claims.get("client_id") or claims.get("azp") or "")
    scopes = frozenset(str(claims.get("scope") or "").split())
    if kind == "service":
        return Caller(
            "service", str(claims["sub"]), client_id, claims.get("product"), scopes, claims
        )
    user = await session.get(User, str(claims["sub"]))
    if user is None or user.disabled_at is not None:
        raise ProblemError(401, "invalid_token", "the account is not available")
    client = await session.get(OAuthClient, client_id) if client_id else None
    return Caller(
        kind, user.id, client_id, client.product if client else None, scopes, claims, user
    )


Authed = Annotated[Caller, Depends(caller)]
OrgHeader = Annotated[str | None, Header(alias="X-Resana-Org")]
IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


async def require_service(who: Authed) -> Caller:
    if who.kind != "service" or not who.product:
        raise ProblemError(403, "forbidden", "this endpoint is for product services")
    return who


async def require_user(who: Authed) -> Caller:
    if who.user is None:
        raise ProblemError(403, "forbidden", "this endpoint needs a user token")
    return who


ServiceCaller = Annotated[Caller, Depends(require_service)]
UserCaller = Annotated[Caller, Depends(require_user)]


def pick_org(*candidates: str | None) -> str | None:
    for candidate in candidates:
        value = (candidate or "").strip().removeprefix("org:")
        if value:
            return value
    return None


async def org_scope(session: AsyncSession, who: Caller, org_id: str | None) -> str:
    if not org_id:
        raise ProblemError(400, "org_required", "the X-Resana-Org header is required")
    org = await session.get(Org, org_id)
    if org is None or org.deleted_at is not None:
        raise ProblemError(404, "not_found", "organization not found")
    if who.user is not None:
        member = await session.scalar(
            select(Membership.role).where(
                Membership.org_id == org_id, Membership.user_id == who.user.id
            )
        )
        if member is None:
            raise ProblemError(404, "not_found", "organization not found")
    return org_id


async def idempotent(
    session: AsyncSession,
    *,
    scope: str,
    key: str | None,
    status_code: int,
    compute: Callable[[], Awaitable[dict[str, Any]]],
) -> JSONResponse:
    if key:
        hit = await session.get(IdempotencyRecord, (scope, key))
        if hit is not None:
            return JSONResponse(
                hit.response, status_code=hit.status_code, headers={"Idempotent-Replayed": "true"}
            )
    body = await compute()
    if key:
        session.add(
            IdempotencyRecord(
                scope=scope,
                key=key,
                status_code=status_code,
                response=body,
                created_at=datetime.now(UTC),
            )
        )
    return JSONResponse(body, status_code=status_code)
