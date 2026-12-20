from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from kadr_platform.deps import Db, Rt, UserCaller
from kadr_platform.errors import ProblemError, forbidden, not_found
from kadr_platform.models import Org
from kadr_platform.services import exports, workspace

router = APIRouter(prefix="/platform/v1", tags=["workspace"])


class WorkspaceIn(BaseModel):
    brand_color: str | None = Field(default=None, max_length=7)
    apply_brand: bool | None = None
    locale: Literal["fa", "en"] | None = None
    calendar: Literal["jalali", "gregorian"] | None = None
    week_start: Literal["saturday", "sunday", "monday"] | None = None
    digits: Literal["persian", "latin"] | None = None
    density: Literal["comfortable", "compact"] | None = None


async def _org(session: Db, org_id: str) -> Org:
    org = await session.get(Org, org_id)
    if org is None or org.deleted_at is not None:
        raise not_found("organization")
    return org


@router.get("/public/orgs/{org_id}/appearance")
async def appearance(org_id: str, session: Db, rt: Rt) -> JSONResponse:
    org = await _org(session, org_id)
    return JSONResponse(
        workspace.appearance(rt, org), headers={"Cache-Control": "public, max-age=300"}
    )


@router.get("/orgs/{org_id}/workspace")
async def get_workspace(org_id: str, who: UserCaller, session: Db, rt: Rt) -> dict[str, Any]:
    if who.user is None or await exports.role_in(session, org_id, who.user.id) is None:
        raise not_found("organization")
    org = await _org(session, org_id)
    return {
        "preferences": workspace.preferences(org),
        "brand_color": org.brand_color,
        "presets": list(workspace.PRESETS),
        "appearance": workspace.appearance(rt, org),
    }


@router.put("/orgs/{org_id}/workspace")
async def put_workspace(
    org_id: str, body: WorkspaceIn, who: UserCaller, session: Db, rt: Rt
) -> dict[str, Any]:
    if who.user is None:
        raise ProblemError(403, "forbidden", "workspace settings are changed by a person")
    role = await exports.role_in(session, org_id, who.user.id)
    if role is None:
        raise not_found("organization")
    if role not in exports.ADMIN_ROLES:
        raise forbidden("only owners and admins change the workspace")
    org = await _org(session, org_id)
    prefs = await workspace.save(session, org, who.user, body.model_dump(exclude_unset=True))
    await session.commit()
    return {"preferences": prefs, "appearance": workspace.appearance(rt, org)}
