import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from kadr_platform.api.v1_assist import AssistIn, AssistOut
from kadr_platform.companion import adapters
from kadr_platform.companion import service as companion
from kadr_platform.deps import Authed, Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError, forbidden
from kadr_platform.models import CompanionDevice, User
from kadr_platform.services import assist, files
from kadr_platform.web.core import client_ip

router = APIRouter(prefix="/platform/v1/companion", tags=["companion"])

POLL_SECONDS = 30
Kind = Literal[
    "publish_job", "remove_job", "sync_applicants", "capture_profile", "send_message", "fill_form"
]


@dataclass(slots=True)
class Paired:
    device: CompanionDevice
    user: User


async def paired(request: Request, session: Db) -> Paired:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ProblemError(401, "unauthenticated", "a device token is required")
    device, user = await companion.device_for(session, header[7:].strip())
    return Paired(device, user)


Device = Annotated[Paired, Depends(paired)]


class PairIn(BaseModel):
    code: str = Field(min_length=9, max_length=20)
    name: str = Field(default="", max_length=120)
    browser: str = Field(default="", max_length=60)
    version: str = Field(default="", max_length=20)


class TaskIn(BaseModel):
    provider: str = Field(min_length=2, max_length=40)
    kind: Kind
    title: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any] = Field(default_factory=dict)
    ref: str | None = Field(default=None, max_length=120)
    user_id: str | None = Field(default=None, max_length=40)
    idempotency_key: str | None = Field(default=None, max_length=120)
    ttl_hours: int = Field(default=companion.TASK_TTL_HOURS, ge=1, le=companion.MAX_TTL_HOURS)
    not_before: datetime | None = None


class ProgressIn(BaseModel):
    note: str = Field(max_length=200)


class ResultIn(BaseModel):
    outcome: Literal["done", "failed", "attention"]
    result: dict[str, Any] | None = None
    error: str | None = Field(default=None, max_length=500)
    error_code: str | None = Field(default=None, max_length=40)
    retryable: bool = False


class SiteIn(BaseModel):
    provider: str = Field(min_length=2, max_length=40)
    page: str = Field(min_length=2, max_length=40)
    url: str = Field(min_length=12, max_length=1000)


class CallIn(BaseModel):
    tool: str = Field(min_length=3, max_length=120, pattern=r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
    arguments: dict[str, Any] = Field(default_factory=dict)


def _person(who: Any) -> User:
    if who.user is None:
        raise forbidden("a person manages their own browsers")
    user: User = who.user
    return user


@router.post("/pairings", status_code=201)
async def start_pairing(
    who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await companion.start_pairing(session, rt, org_id=org_id, user=_person(who))


@router.post("/pair", status_code=201)
async def pair(body: PairIn, request: Request, session: Db, rt: Rt) -> dict[str, Any]:
    device, token = await companion.pair(
        session,
        rt,
        code=body.code,
        name=body.name,
        browser=body.browser,
        version=body.version,
        client=client_ip(request),
    )
    user = await session.get(User, device.user_id)
    if not (user is not None):
        raise RuntimeError("invariant violated")
    return {"token": token, **await companion.profile(session, device, user)}


@router.get("/devices")
async def list_devices(who: UserCaller, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return {
        "items": await companion.devices(session, org_id, viewer=_person(who)),
        "status": await companion.status(session, org_id),
    }


@router.delete("/devices/{device_id}", status_code=204)
async def unpair(device_id: str, who: UserCaller, session: Db, org: OrgHeader = None) -> Response:
    org_id = await org_scope(session, who, org)
    await companion.revoke(session, org_id, device_id, actor=_person(who))
    return Response(status_code=204)


@router.get("/status")
async def status(who: Authed, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await companion.status(session, org_id)


@router.get("/tasks")
async def list_tasks(
    who: Authed,
    session: Db,
    org: OrgHeader = None,
    product: str | None = None,
    ref: str | None = None,
    open_only: bool = False,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    scope = who.product if who.kind == "service" else product
    rows = await companion.listing(session, org_id, product=scope, ref=ref, open_only=open_only)
    return {"items": [companion.task_view(row) for row in rows]}


@router.post("/tasks", status_code=201)
async def create_task(
    body: TaskIn, who: Authed, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    if who.kind != "service" or not who.product:
        raise forbidden("a product queues work for the browser companion")
    org_id = await org_scope(session, who, org)
    task = await companion.enqueue(
        session,
        rt,
        org_id=org_id,
        product=who.product,
        provider=body.provider,
        kind=body.kind,
        payload=body.payload,
        title=body.title,
        ref=body.ref,
        user_id=body.user_id,
        created_by=who.client_id or who.product,
        idempotency_key=body.idempotency_key,
        ttl_hours=body.ttl_hours,
        not_before=body.not_before,
    )
    return {**companion.task_view(task), "companion": await companion.status(session, org_id)}


async def _visible(session: Any, who: Any, org: str | None, task_id: str) -> Any:
    org_id = await org_scope(session, who, org)
    task = await companion.get_task(session, org_id, task_id)
    if who.kind == "service" and task.product != who.product:
        raise ProblemError(404, "not_found", "task not found")
    return org_id, task


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, who: Authed, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    _, task = await _visible(session, who, org, task_id)
    return companion.task_view(task, full=who.kind == "service")


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: str, who: Authed, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id, _ = await _visible(session, who, org, task_id)
    return companion.task_view(await companion.cancel(session, org_id, task_id))


@router.post("/tasks/{task_id}/retry")
async def retry_task(
    task_id: str, who: Authed, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id, _ = await _visible(session, who, org, task_id)
    return companion.task_view(await companion.retry(session, org_id, task_id))


@router.get("/me")
async def me(who: Device, session: Db) -> dict[str, Any]:
    return await companion.profile(session, who.device, who.user)


@router.get("/adapters")
async def adapter_config(who: Device, request: Request, session: Db) -> Response:
    body = json.dumps(
        {**adapters.config(), "sites": await companion.sites(session, who.device.org_id)},
        ensure_ascii=False,
        sort_keys=True,
    )
    tag = f'"{hashlib.sha256(body.encode()).hexdigest()[:24]}"'
    headers = {"ETag": tag, "Cache-Control": "private, max-age=300"}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/work")
async def work(who: Device, session: Db) -> dict[str, Any]:
    rows = await companion.claimable(session, who.device)
    return {"items": [companion.task_view(row) for row in rows], "poll_seconds": POLL_SECONDS}


@router.post("/work/{task_id}/claim")
async def claim(task_id: str, who: Device, session: Db) -> dict[str, Any]:
    return companion.task_view(await companion.claim(session, who.device, task_id), full=True)


@router.post("/work/{task_id}/progress")
async def report_progress(
    task_id: str, body: ProgressIn, who: Device, session: Db
) -> dict[str, Any]:
    return companion.task_view(await companion.progress(session, who.device, task_id, body.note))


@router.post("/work/{task_id}/result")
async def report_result(task_id: str, body: ResultIn, who: Device, session: Db) -> dict[str, Any]:
    task = await companion.finish(
        session,
        who.device,
        task_id,
        outcome=body.outcome,
        result=body.result,
        error=body.error,
        error_code=body.error_code,
        retryable=body.retryable,
    )
    return companion.task_view(task)


@router.post("/sites", status_code=204)
async def learn_site(body: SiteIn, who: Device, session: Db) -> Response:
    await companion.learn_site(
        session, who.device, provider=body.provider, page=body.page, url=body.url
    )
    return Response(status_code=204)


class FileIn(BaseModel):
    product: str = Field(min_length=2, max_length=40)
    name: str = Field(default="resume", max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    size: int = Field(gt=0)


@router.post("/files", status_code=201)
async def upload_file(body: FileIn, who: Device, session: Db, rt: Rt) -> dict[str, Any]:
    if body.product not in companion.TOOLS:
        raise ProblemError(422, "validation_error", "files go to one of Resana's products")
    stored, url = await files.create_upload(
        session,
        rt,
        org_id=who.device.org_id,
        product=body.product,
        name=body.name,
        content_type=body.content_type,
        size=body.size,
        owner_user_id=who.device.user_id,
    )
    return {
        "file_id": stored.id,
        "upload_url": url,
        "method": "PUT",
        "expires_at": stored.upload_expires_at.isoformat(),
        "max_bytes": rt.settings.max_upload_bytes,
    }


@router.post("/call")
async def call_tool(body: CallIn, who: Device, session: Db, rt: Rt) -> dict[str, Any]:
    return await companion.call_tool(
        session, rt, device=who.device, user=who.user, name=body.tool, arguments=body.arguments
    )


@router.post("/assist", response_model=AssistOut)
async def assist_overlay(body: AssistIn, who: Device, session: Db, rt: Rt) -> dict[str, Any]:
    return await assist.respond(
        session,
        rt,
        user=who.user,
        org_id=who.device.org_id,
        kind=assist.ASSIST,
        request=body.model_dump(),
    )
