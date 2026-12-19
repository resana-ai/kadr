from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field

from kadr_platform.deps import Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.models import User
from kadr_platform.services import mcp_connectors, mcp_gateway, skills, team

router = APIRouter(prefix="/platform/v1/copilot", tags=["copilot"])

Locale = Literal["en", "fa"]


class SkillIn(BaseModel):
    slug: str = Field(min_length=3, max_length=60)
    name: str = Field(min_length=3, max_length=skills.NAME_LIMIT)
    description: str = Field(min_length=10, max_length=skills.DESCRIPTION_LIMIT)
    instructions: str = Field(min_length=20, max_length=skills.INSTRUCTIONS_LIMIT)
    tools: list[str] = Field(default_factory=list, max_length=skills.TOOLS_LIMIT)
    enabled: bool = True


class SkillPatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=skills.NAME_LIMIT)
    description: str | None = Field(
        default=None, min_length=10, max_length=skills.DESCRIPTION_LIMIT
    )
    instructions: str | None = Field(
        default=None, min_length=20, max_length=skills.INSTRUCTIONS_LIMIT
    )
    tools: list[str] | None = Field(default=None, max_length=skills.TOOLS_LIMIT)
    enabled: bool | None = None


class AgentIn(BaseModel):
    slug: str = Field(min_length=3, max_length=60)
    name: str = Field(min_length=3, max_length=team.NAME_LIMIT)
    description: str = Field(min_length=10, max_length=team.DESCRIPTION_LIMIT)
    instructions: str = Field(min_length=20, max_length=team.INSTRUCTIONS_LIMIT)
    products: list[str] = Field(default_factory=list, max_length=12)
    tools: list[str] = Field(default_factory=list, max_length=60)
    skills: list[str] = Field(default_factory=list, max_length=10)
    model: Literal["resana-chat", "resana-reasoning", "resana-fast"] | None = None
    max_steps: int = Field(default=8, ge=1, le=team.MAX_STEPS)
    enabled: bool = True


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=team.NAME_LIMIT)
    description: str | None = Field(default=None, min_length=10, max_length=team.DESCRIPTION_LIMIT)
    instructions: str | None = Field(
        default=None, min_length=20, max_length=team.INSTRUCTIONS_LIMIT
    )
    products: list[str] | None = Field(default=None, max_length=12)
    tools: list[str] | None = Field(default=None, max_length=60)
    skills: list[str] | None = Field(default=None, max_length=10)
    model: Literal["resana-chat", "resana-reasoning", "resana-fast", "default"] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=team.MAX_STEPS)
    enabled: bool | None = None


class ConnectorIn(BaseModel):
    slug: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=8, max_length=500)
    header_name: str | None = Field(default=None, max_length=80)
    secret: str | None = Field(default=None, max_length=4000)
    trust: Literal["ask", "reads", "trusted"] = "reads"
    enabled: bool = True


class ConnectorPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    url: str | None = Field(default=None, min_length=8, max_length=500)
    header_name: str | None = Field(default=None, max_length=80)
    secret: str | None = Field(default=None, max_length=4000)
    trust: Literal["ask", "reads", "trusted"] | None = None
    enabled: bool | None = None


def _user(who: Any) -> User:
    if who.user is None:
        raise ProblemError(403, "forbidden", "the copilot acts for a person")
    user: User = who.user
    return user


@router.get("/skills")
async def list_skills(
    who: UserCaller, session: Db, org: OrgHeader = None, locale: Locale = "en"
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return {"items": await skills.listing(session, org_id, locale)}


@router.post("/skills", status_code=201)
async def create_skill(
    body: SkillIn, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    skill = await skills.create(session, org_id=org_id, user=_user(who), values=body.model_dump())
    return skills.view(skill)


@router.patch("/skills/{slug}")
async def update_skill(
    slug: str, body: SkillPatch, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    skill = await skills.update(
        session,
        org_id=org_id,
        user=_user(who),
        slug=slug,
        values=body.model_dump(exclude_unset=True),
    )
    return skills.view(skill)


@router.delete("/skills/{slug}", status_code=204)
async def delete_skill(slug: str, who: UserCaller, session: Db, org: OrgHeader = None) -> Response:
    org_id = await org_scope(session, who, org)
    await skills.delete(session, org_id=org_id, user=_user(who), slug=slug)
    return Response(status_code=204)


@router.get("/agents")
async def list_agents(
    who: UserCaller, session: Db, org: OrgHeader = None, locale: Locale = "en"
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return {"items": await team.listing(session, org_id, locale)}


@router.post("/agents", status_code=201)
async def create_agent(
    body: AgentIn, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    agent = await team.create(session, org_id=org_id, user=_user(who), values=body.model_dump())
    return team.view(agent)


@router.patch("/agents/{slug}")
async def update_agent(
    slug: str, body: AgentPatch, who: UserCaller, session: Db, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    agent = await team.update(
        session,
        org_id=org_id,
        user=_user(who),
        slug=slug,
        values=body.model_dump(exclude_unset=True),
    )
    return team.view(agent)


@router.delete("/agents/{slug}", status_code=204)
async def delete_agent(slug: str, who: UserCaller, session: Db, org: OrgHeader = None) -> Response:
    org_id = await org_scope(session, who, org)
    await team.delete(session, org_id=org_id, user=_user(who), slug=slug)
    return Response(status_code=204)


@router.get("/connectors")
async def list_connectors(who: UserCaller, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    _user(who)
    rows = await mcp_connectors.listing(session, org_id)
    return {"items": [mcp_connectors.view(row) for row in rows]}


@router.post("/connectors", status_code=201)
async def create_connector(
    body: ConnectorIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await mcp_connectors.create(
        session, rt, org_id=org_id, user=_user(who), values=body.model_dump()
    )
    row = await mcp_connectors.refresh(session, rt, row)
    mcp_gateway.clear_cache()
    return mcp_connectors.view(row)


@router.patch("/connectors/{slug}")
async def update_connector(
    slug: str, body: ConnectorPatch, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await mcp_connectors.update(
        session,
        rt,
        org_id=org_id,
        user=_user(who),
        slug=slug,
        values=body.model_dump(exclude_unset=True),
    )
    return mcp_connectors.view(row)


@router.post("/connectors/{slug}/refresh")
async def refresh_connector(
    slug: str, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    await mcp_connectors._admin(session, org_id, _user(who))
    row = await mcp_connectors.find(session, org_id, slug)
    if row is None:
        raise ProblemError(404, "not_found", "connector not found")
    return mcp_connectors.view(await mcp_connectors.refresh(session, rt, row))


@router.delete("/connectors/{slug}", status_code=204)
async def delete_connector(
    slug: str, who: UserCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, org)
    await mcp_connectors.delete(session, org_id=org_id, user=_user(who), slug=slug)
    return Response(status_code=204)
