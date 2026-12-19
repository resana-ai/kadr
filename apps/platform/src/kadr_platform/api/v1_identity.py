from typing import Any

from fastapi import APIRouter, Response
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import select

from kadr_platform.deps import (
    Authed,
    Db,
    IdemHeader,
    OrgHeader,
    Rt,
    ServiceCaller,
    UserCaller,
    idempotent,
    org_scope,
    pick_org,
)
from kadr_platform.errors import ProblemError, forbidden, not_found
from kadr_platform.models import DsrRequest, User
from kadr_platform.services import accounts, billing, consent, files, oauth, orgs

router = APIRouter(prefix="/platform/v1", tags=["identity"])


class InviteIn(BaseModel):
    email: str
    role: str = "viewer"
    name: str | None = None


class RoleIn(BaseModel):
    role: str


class RelationsIn(BaseModel):
    tuples: list[dict[str, str]] = Field(default_factory=list)
    user: str | None = Field(default=None, validation_alias=AliasChoices("user", "subject"))
    relation: str | None = None
    object: str | None = None

    def all_tuples(self) -> list[dict[str, str]]:
        if self.tuples:
            return self.tuples
        return [
            {"user": self.user or "", "relation": self.relation or "", "object": self.object or ""}
        ]

    def org_hint(self) -> str | None:
        for item in self.all_tuples():
            obj = str(item.get("object", ""))
            if obj.startswith("org:"):
                return obj
        return None


class CheckIn(BaseModel):
    user: str = Field(validation_alias=AliasChoices("user", "subject"))
    relation: str
    object: str

    @property
    def user_id(self) -> str:
        return self.user.removeprefix("user:")


class OtpIn(BaseModel):
    destination: str
    channel: str | None = None
    purpose: str
    bind_hash: str | None = Field(
        default=None, validation_alias=AliasChoices("bind_hash", "binding")
    )
    locale: str = "en"

    @property
    def resolved_channel(self) -> str:
        if self.channel:
            return self.channel
        return "email" if "@" in self.destination else "sms"


class OtpVerifyIn(BaseModel):
    code: str


class GrantIn(BaseModel):
    org_id: str | None = None
    purpose: str
    resource: str | None = Field(
        default=None, validation_alias=AliasChoices("resource", "audience")
    )
    user_id: str | None = None
    subject: str | None = None
    contact: str | None = None
    scope: list[str] = Field(default_factory=list, validation_alias=AliasChoices("scope", "data"))

    @property
    def subject_user(self) -> str | None:
        if self.user_id:
            return self.user_id
        if self.subject and self.subject.startswith("user:"):
            return self.subject.removeprefix("user:") or None
        return None

    @property
    def subject_contact(self) -> str | None:
        if self.contact:
            return self.contact
        if self.subject and not self.subject.startswith("user:"):
            return self.subject
        return None


class DsrResultIn(BaseModel):
    product: str | None = None
    status: str
    summary: dict[str, Any] = Field(default_factory=dict)
    export_file_id: str | None = None


class DsrIn(BaseModel):
    kind: str
    email: str | None = None
    phone: str | None = None


class OrgIn(BaseModel):
    name: str
    name_en: str | None = None
    website: str | None = None
    size: str | None = None
    city: str | None = None
    industry: str | None = None


def mask_destination(value: str) -> str:
    if "@" in value:
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    digits = "".join(ch for ch in value if ch.isdigit())
    return f"***{digits[-4:]}" if len(digits) >= 4 else "***"


def org_view(org: Any, plan: str | None = None) -> dict[str, Any]:
    return {
        "id": org.id,
        "name": org.name,
        "name_en": org.name_en,
        "slug": org.slug,
        "plan": plan or "free",
        "verified": org.verified_at is not None,
        "company_verified": org.verified_at is not None,
        "logo_url": None,
        "website": org.website,
        "city": org.city,
        "industry": org.industry,
        "size": org.size,
        "about_fa": org.about_fa,
        "about_en": org.about_en,
        "brand_color": org.brand_color,
    }


@router.get("/me")
async def me(who: UserCaller, session: Db) -> dict[str, Any]:
    return await oauth.userinfo(session, who.me)


@router.get("/me/orgs")
async def my_orgs(who: UserCaller, session: Db) -> dict[str, Any]:
    return {"items": await orgs.my_orgs(session, who.me.id, who.product)}


@router.post("/orgs", status_code=201)
async def create_org(body: OrgIn, who: UserCaller, session: Db) -> dict[str, Any]:
    org = await orgs.create_org(
        session,
        user=who.me,
        name=body.name,
        name_en=body.name_en,
        website=body.website,
        size=body.size,
        city=body.city,
        industry=body.industry,
    )
    return org_view(org)


@router.get("/users/{user_id}")
async def get_user(user_id: str, who: Authed, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    user = await session.get(User, user_id)
    if user is None:
        raise not_found("user")
    scoped: str | None = None
    if who.kind != "service":
        scoped = await org_scope(session, who, org)
        if await orgs.role_of(session, scoped, user_id) is None:
            raise not_found("user")
    memberships = await orgs.my_orgs(session, user.id)
    if scoped is not None and (who.user is None or who.user.id != user.id):
        memberships = [m for m in memberships if m["id"] == scoped]
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone if user.phone_verified_at else None,
        "locale": user.locale,
        "timezone": user.timezone,
        "avatar_color": accounts.avatar_color(user.id),
        "orgs": [{"id": m["id"], "name": m["name"], "role": m["role"]} for m in memberships],
    }


@router.get("/orgs/{org_id}")
async def get_org(org_id: str, who: Authed, session: Db) -> dict[str, Any]:
    await org_scope(session, who, org_id)
    org = await orgs.get_org(session, org_id)
    product = await billing.resolve_product(session, None, who.product)
    sub, _ = await billing.subscription(session, org_id, product)
    return org_view(org, sub.plan_id.removeprefix(f"{product}-") if sub else None)


@router.get("/orgs/{org_id}/members")
async def members(org_id: str, who: Authed, session: Db) -> dict[str, Any]:
    await org_scope(session, who, org_id)
    return {"items": await orgs.members(session, org_id)}


@router.post("/orgs/{org_id}/invitations", status_code=201)
async def invite(
    org_id: str, body: InviteIn, who: UserCaller, session: Db, rt: Rt
) -> dict[str, Any]:
    await org_scope(session, who, org_id)
    return await orgs.invite(
        session, rt, org_id=org_id, actor=who.me, email=body.email, role=body.role, name=body.name
    )


@router.delete("/orgs/{org_id}/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    org_id: str, invitation_id: str, who: UserCaller, session: Db
) -> Response:
    await orgs.revoke_invitation(session, org_id=org_id, actor=who.me, invitation_id=invitation_id)
    return Response(status_code=204)


@router.patch("/orgs/{org_id}/members/{user_id}")
async def change_role(
    org_id: str, user_id: str, body: RoleIn, who: UserCaller, session: Db
) -> dict[str, Any]:
    await orgs.change_role(session, org_id=org_id, actor=who.me, user_id=user_id, role=body.role)
    return {"user_id": user_id, "role": body.role}


@router.delete("/orgs/{org_id}/members/{user_id}", status_code=204)
async def remove_member(org_id: str, user_id: str, who: UserCaller, session: Db) -> Response:
    await orgs.remove_member(session, org_id=org_id, actor=who.me, user_id=user_id)
    return Response(status_code=204)


@router.post("/authz/check")
async def authz_check(
    body: CheckIn, who: Authed, session: Db, org: OrgHeader = None
) -> dict[str, bool]:
    hint = body.object if body.object.startswith("org:") else None
    org_id = await org_scope(session, who, pick_org(org, hint))
    if who.kind != "service" and who.sub != body.user_id:
        raise forbidden("users can only check their own access")
    return {
        "allowed": await orgs.authz_check(
            session, org_id=org_id, user_id=body.user_id, relation=body.relation, obj=body.object
        )
    }


@router.post("/authz/relations", status_code=204)
async def write_relations(
    body: RelationsIn, who: ServiceCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, pick_org(org, body.org_hint()))
    await orgs.write_relations(session, org_id, body.all_tuples(), delete_=False)
    return Response(status_code=204)


@router.delete("/authz/relations", status_code=204)
async def delete_relations(
    body: RelationsIn, who: ServiceCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, pick_org(org, body.org_hint()))
    await orgs.write_relations(session, org_id, body.all_tuples(), delete_=True)
    return Response(status_code=204)


@router.post("/otp", status_code=201)
async def send_otp(body: OtpIn, who: ServiceCaller, session: Db, rt: Rt) -> dict[str, Any]:
    channel = body.resolved_channel
    if channel not in ("sms", "email"):
        raise ProblemError(422, "validation_error", "channel must be sms or email")
    ticket = await accounts.issue_code(
        session,
        rt,
        purpose=f"{who.product}:{body.purpose}",
        channel=channel,
        destination=body.destination,
        locale=body.locale,
        bind_hash=body.bind_hash,
        product=who.product,
        ttl_minutes=rt.settings.otp_ttl_minutes,
    )
    return {
        "otp_id": ticket.id,
        "id": ticket.id,
        "expires_at": ticket.expires_at.isoformat(),
        "channel": ticket.channel,
        "destination_masked": mask_destination(ticket.destination),
    }


@router.post("/otp/{otp_id}/verify")
async def verify_otp(
    otp_id: str, body: OtpVerifyIn, who: ServiceCaller, session: Db, rt: Rt
) -> dict[str, Any]:
    ticket, attempts_left = await accounts.verify_ticket(
        session, otp_id=otp_id, code=body.code, product=who.product
    )
    if ticket is None:
        return {"verified": False, "attempts_left": attempts_left}
    step_up = await rt.keys.sign(
        {
            "sub": ticket.destination_hash,
            "aud": [who.product or "resana"],
            "purpose": ticket.purpose,
            "bind": ticket.bind_hash,
            "otp_id": ticket.id,
        },
        600,
    )
    return {"verified": True, "step_up_token": step_up, "bound_hash": ticket.bind_hash}


@router.post("/grants", status_code=201)
async def create_grant(
    body: GrantIn, who: ServiceCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    audience_org = body.resource if (body.resource or "").startswith("org:") else None
    candidate = pick_org(body.org_id, org, audience_org)
    org_id = await org_scope(session, who, candidate) if candidate else ""
    grant = await consent.create_grant(
        session,
        org_id=org_id,
        product=who.product or "",
        purpose=body.purpose,
        resource=body.resource,
        user_id=body.subject_user,
        contact=body.subject_contact,
        scope=body.scope,
    )
    return {"grant_id": grant.id, "id": grant.id, "created_at": grant.created_at.isoformat()}


@router.get("/grants/check")
async def check_grant(grant_id: str, who: ServiceCaller, session: Db) -> dict[str, Any]:
    grant = await consent.check(session, grant_id)
    return {
        "grant_id": grant_id,
        "valid": grant is not None and grant.product == who.product,
        "purpose": grant.purpose if grant else None,
    }


@router.post("/dsr/{dsr_id}/result", status_code=202)
async def dsr_result(
    dsr_id: str, body: DsrResultIn, who: ServiceCaller, session: Db, rt: Rt
) -> dict[str, Any]:
    request = await consent.record_result(
        session,
        rt,
        dsr_id=dsr_id,
        product=who.product or "",
        status=body.status,
        summary={
            **body.summary,
            **({"export_file_id": body.export_file_id} if body.export_file_id else {}),
        },
    )
    return {"accepted": True, "status": request.status}


@router.post("/me/dsr", status_code=202)
async def my_dsr(body: DsrIn, who: UserCaller, session: Db, key: IdemHeader) -> Any:
    user = who.me

    async def compute() -> dict[str, Any]:
        request = await consent.request_dsr(session, kind=body.kind, user=user)
        return {"dsr_id": request.id, "status": request.status}

    return await idempotent(
        session, scope=f"dsr:{user.id}", key=key, status_code=202, compute=compute
    )


@router.get("/me/dsr")
async def my_dsr_list(who: UserCaller, session: Db, rt: Rt) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(DsrRequest)
            .where(DsrRequest.user_id == who.me.id)
            .order_by(DsrRequest.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "kind": r.kind,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "export_url": files.signed_url(rt, r.export_file_id, 600, download=True)
                if r.export_file_id
                else None,
                "products": sorted(r.results),
            }
            for r in rows
        ]
    }
