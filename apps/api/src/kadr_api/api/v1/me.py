from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from kadr_api.context import CtxDep
from kadr_api.domain.permissions import Role, capabilities
from kadr_api.errors import ProblemError
from kadr_api.models import CareersSite, Org
from kadr_api.security import JobsRead
from kadr_api.services import authz, inbox, role_preview
from kadr_api.services.org import (
    ensure_org,
    members_by_id,
    settings_dict,
    sync_members,
    user_settings,
)
from kadr_common.import_issues import MAX_ARCHIVE_BYTES
from kadr_common.platform import PlatformError

router = APIRouter(prefix="/v1", tags=["me"])


class MeOut(BaseModel):
    user: dict[str, Any]
    org: dict[str, Any]
    role: str
    capabilities: dict[str, str]
    settings: dict[str, Any]
    org_settings: dict[str, Any]
    careers_slug: str | None
    plan: dict[str, Any] | None


@router.get("/me", response_model=MeOut)
async def me(ctx: CtxDep) -> MeOut:
    org = await ensure_org(ctx)
    us = await user_settings(ctx)
    data = await settings_dict(ctx)
    site = await ctx.session.scalar(
        select(CareersSite.slug).where(CareersSite.tenant_id == ctx.tenant)
    )
    try:
        ent = await ctx.platform.entitlements(ctx.tenant)
        plan: dict[str, Any] | None = {
            "plan": ent.plan,
            "limits": ent.limits,
            "usage": ent.usage,
            "reserved": ent.reserved or {},
            "zip_intake_limit": ctx.settings.intake_max_zip_files,
            "zip_max_bytes": MAX_ARCHIVE_BYTES,
        }
    except PlatformError, TimeoutError, ValidationError:
        plan = None
    role = authz.role(ctx)
    return MeOut(
        user={
            "id": ctx.principal.sub,
            "name": ctx.principal.name,
            "actor_type": ctx.principal.actor_type,
        },
        org={
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "plan": org.plan,
            "logo_url": org.logo_url,
            "verified": org.verified,
        },
        role=role.value,
        capabilities=capabilities(role, hm_can_reject=bool(data.get("hm_can_reject"))),
        settings=us.data,
        org_settings={
            k: v
            for k, v in data.items()
            if k
            in (
                "default_locale",
                "timezone",
                "anonymous_review",
                "job_approval",
                "offer_approval",
                "hm_can_reject",
                "working_hours",
            )
        },
        careers_slug=site,
        plan=plan,
    )


@router.get("/me/tasks")
async def my_tasks(ctx: CtxDep) -> dict[str, Any]:
    await ensure_org(ctx)
    return await inbox.my_tasks(ctx)


class UserSettingsPatch(BaseModel):
    locale: str | None = Field(default=None, pattern="^(fa|en)$")
    calendar: str | None = Field(default=None, pattern="^(jalali|gregorian)$")
    default_view: str | None = Field(default=None, pattern="^(kanban|list)$")
    calendar_connection_id: str | None = None
    signature: str | None = None
    theme: str | None = Field(default=None, pattern="^(light|dark|system)$")


@router.get("/me/settings")
async def get_my_settings(ctx: CtxDep) -> dict[str, Any]:
    return (await user_settings(ctx)).data


@router.patch("/me/settings")
async def patch_my_settings(ctx: CtxDep, body: UserSettingsPatch) -> dict[str, Any]:
    row = await user_settings(ctx, for_update=True)
    row.data = {**row.data, **body.model_dump(exclude_unset=True)}
    return row.data


@router.get("/members")
async def members(ctx: CtxDep, refresh: bool = False) -> dict[str, Any]:
    await ensure_org(ctx)
    if refresh:
        await sync_members(ctx)
        ctx.cache.pop("members", None)
    rows = await members_by_id(ctx)
    return {
        "items": [
            {"user_id": m.user_id, "name": m.name, "email": m.email, "role": m.role}
            for m in rows.values()
            if m.active
        ]
    }


@router.get(
    "/members/{user_id}/job-access", summary="Preview a role change against existing hiring teams"
)
async def job_access(
    user_id: str, role: Role, _: JobsRead, ctx: CtxDep
) -> role_preview.JobAccessPreview:
    return await role_preview.preview(ctx, user_id, role)


class InviteIn(BaseModel):
    email: str
    name: str
    role: str = Field(pattern="^(admin|recruiter|hiring_manager|interviewer|viewer)$")


@router.post("/members/invitations", status_code=201)
async def invite(ctx: CtxDep, body: InviteIn) -> dict[str, Any]:
    if authz.role(ctx) not in (Role.OWNER, Role.ADMIN):
        raise ProblemError(403, "forbidden", "only owners and admins invite members")
    try:
        invitation = await ctx.platform.invite_member(
            ctx.tenant,
            email=body.email,
            name=body.name,
            role=body.role,
            on_behalf_of=ctx.principal.token,
        )
    except PlatformError as exc:
        raise ProblemError(
            exc.status if 400 <= exc.status < 500 else 503,
            "platform-unavailable" if exc.status >= 500 else "conflict",
            exc.detail,
        ) from exc
    request = ctx.request
    if request is not None:
        request.app.state.membership_cache.invalidate(ctx.tenant)
    await sync_members(ctx)
    return invitation.model_dump()


@router.get("/org")
async def org(ctx: CtxDep) -> dict[str, Any]:
    row = await ctx.session.get(Org, ctx.tenant) or await ensure_org(ctx)
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "plan": row.plan,
        "verified": row.verified,
    }
