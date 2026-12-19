from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from kadr_platform.deps import (
    Authed,
    Db,
    IdemHeader,
    OrgHeader,
    Rt,
    UserCaller,
    idempotent,
    org_scope,
)
from kadr_platform.errors import ProblemError
from kadr_platform.integrations import hub
from kadr_platform.models import User

router = APIRouter(prefix="/platform/v1/integrations", tags=["integrations"])

PUBLIC_PER_MINUTE = 30
WEBHOOK_BYTES = 262_144


class ConnectionIn(BaseModel):
    provider: str = Field(min_length=2, max_length=40)
    credentials: dict[str, str] = Field(default_factory=dict)
    config: dict[str, str] = Field(default_factory=dict)
    personal: bool = False
    return_to: str | None = Field(default=None, max_length=500)
    scopes: list[str] | None = Field(default=None, max_length=20)


class ReturnIn(BaseModel):
    return_to: str | None = Field(default=None, max_length=500)


class ActionIn(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class ProviderActionIn(ActionIn):
    connection_id: str | None = Field(default=None, max_length=40)
    user_id: str | None = Field(default=None, max_length=40)
    personal: bool = False


class ImportIn(BaseModel):
    provider: str = Field(min_length=2, max_length=40)
    org_id: str = Field(min_length=3, max_length=40)
    return_to: str = Field(min_length=8, max_length=500)


def _user(who: Any) -> User | None:
    user: User | None = who.user
    return user


def _person(who: Any) -> User:
    if who.user is None:
        raise ProblemError(403, "forbidden", "a person connects a service")
    user: User = who.user
    return user


async def _limited(rt: Any, request: Request, name: str) -> None:
    client = request.client.host if request.client else "unknown"
    allowed, retry = await rt.limiter.hit(
        f"hub-{name}:{client}", limit=PUBLIC_PER_MINUTE, window_seconds=60
    )
    if not allowed:
        raise ProblemError(429, "rate_limited", "too many requests", retry_after=retry)


@router.get("/providers")
async def providers(who: Authed, session: Db, rt: Rt, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org) if org else None
    return {
        "items": hub.catalogue(rt),
        "sites": await hub.sites(session, org_id),
        "redirect_uri": hub.callback_url(rt),
    }


@router.get("/connections")
async def connections(who: Authed, session: Db, rt: Rt, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    user = _user(who)
    rows = await hub.listing(session, org_id, user_id=user.id if user else None)
    return {"items": [hub.view(rt, row) for row in rows]}


@router.post("/connections", status_code=201)
async def connect(
    body: ConnectionIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    connection, authorize = await hub.create(
        session,
        rt,
        org_id=org_id,
        actor=_person(who),
        provider=body.provider,
        credentials=body.credentials,
        config=body.config,
        personal=body.personal,
        return_to=body.return_to,
        scopes=body.scopes,
    )
    return {**hub.view(rt, connection, full=True), "authorize_url": authorize}


@router.get("/connections/{connection_id}")
async def connection_detail(
    connection_id: str, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await hub.get(session, org_id, connection_id, user_id=_person(who).id)
    return hub.view(rt, row, full=True)


@router.delete("/connections/{connection_id}", status_code=204)
async def disconnect(
    connection_id: str, who: UserCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, org)
    await hub.revoke(session, org_id=org_id, actor=_person(who), connection_id=connection_id)
    return Response(status_code=204)


@router.post("/connections/{connection_id}/check")
async def check(
    connection_id: str, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await hub.get(session, org_id, connection_id, user_id=_person(who).id)
    return {"id": row.id, "provider": row.provider, **await hub.check(session, rt, row)}


@router.post("/connections/{connection_id}/authorize")
async def authorize_again(
    connection_id: str,
    body: ReturnIn,
    who: UserCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    url = await hub.reauthorize(
        session,
        rt,
        org_id=org_id,
        actor=_person(who),
        connection_id=connection_id,
        return_to=body.return_to,
    )
    return {"authorize_url": url}


async def _run(
    session: Any,
    rt: Any,
    who: Any,
    *,
    org_id: str,
    connection: Any,
    action: str,
    arguments: dict[str, Any],
    key: str | None,
    on_behalf_of: str | None = None,
) -> JSONResponse:
    user = _user(who)
    spec = hub.driver_of(connection.provider).provider.action(action)
    if spec is None:
        raise ProblemError(404, "unknown_action", f"{connection.provider} cannot do {action}")
    if user is not None:
        await hub.may_run(session, org_id, user, spec.cls)

    async def compute() -> dict[str, Any]:
        result = await hub.run(
            session,
            rt,
            connection=connection,
            action=action,
            arguments=arguments,
            actor={**who.actor, "on_behalf_of": on_behalf_of} if on_behalf_of else who.actor,
            product=who.product or "platform",
        )
        return {"connection_id": connection.id, "provider": connection.provider, "result": result}

    return await idempotent(
        session,
        scope=f"hub:{org_id}:{connection.id}:{action}",
        key=key,
        status_code=200,
        compute=compute,
    )


@router.post("/connections/{connection_id}/actions/{action}")
async def run_on_connection(
    connection_id: str,
    action: str,
    body: ActionIn,
    who: Authed,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> JSONResponse:
    org_id = await org_scope(session, who, org)
    user = _user(who)
    row = await hub.get(session, org_id, connection_id, user_id=user.id if user else None)
    return await _run(
        session,
        rt,
        who,
        org_id=org_id,
        connection=row,
        action=action,
        arguments=body.arguments,
        key=key,
    )


@router.post("/providers/{provider}/actions/{action}")
async def run_on_provider(
    provider: str,
    action: str,
    body: ProviderActionIn,
    who: Authed,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> JSONResponse:
    org_id = await org_scope(session, who, org)
    user = _user(who)
    member = user.id if user else await hub.member(session, org_id, body.user_id)
    row = await hub.choose(
        session,
        org_id,
        provider,
        user_id=member,
        connection_id=body.connection_id,
        personal=body.personal,
    )
    return await _run(
        session,
        rt,
        who,
        org_id=org_id,
        connection=row,
        action=action,
        arguments=body.arguments,
        key=key,
        on_behalf_of=member if user is None else None,
    )


@router.get("/events/{event_id}")
async def inbound_event(
    event_id: str, who: Authed, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await hub.inbound_event(rt, org_id, event_id)


@router.get("/oauth/callback", include_in_schema=False)
async def oauth_callback(request: Request, session: Db, rt: Rt) -> RedirectResponse:
    await _limited(rt, request, "callback")
    target = await hub.callback(session, rt, dict(request.query_params))
    return RedirectResponse(target, status_code=303)


@router.post("/profile-import/start")
async def profile_import_start(
    body: ImportIn, request: Request, session: Db, rt: Rt
) -> dict[str, Any]:
    await _limited(rt, request, "import")
    url = await hub.import_start(
        session, rt, org_id=body.org_id, provider=body.provider, return_to=body.return_to
    )
    return {"authorize_url": url, "provider": body.provider}


@router.get("/profile-import/{token}")
async def profile_import_take(token: str, request: Request, rt: Rt) -> dict[str, Any]:
    await _limited(rt, request, "import")
    return await hub.import_take(rt, token)


@router.api_route("/webhooks/{connection_id}/{key}", methods=["GET", "POST"])
async def webhook(connection_id: str, key: str, request: Request, session: Db, rt: Rt) -> Response:
    body = await request.body()
    if len(body) > WEBHOOK_BYTES:
        raise ProblemError(413, "payload_too_large", "the webhook body is too large")
    status, answer = await hub.inbound(
        session,
        rt,
        connection_id=connection_id,
        key=key,
        method=request.method,
        headers={k.lower(): v for k, v in request.headers.items()},
        query=dict(request.query_params),
        body=body,
    )
    if isinstance(answer, str):
        return PlainTextResponse(answer, status_code=status)
    return JSONResponse(answer, status_code=status)
