from typing import Any

from fastapi import APIRouter

from kadr_platform.deps import Db, OrgHeader, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.services import insights

router = APIRouter(prefix="/platform/v1", tags=["insights"])


@router.get("/insights")
async def get_insights(
    who: UserCaller, session: Db, org: OrgHeader = None, days: int = 30, locale: str = "en"
) -> dict[str, Any]:
    if who.user is None:
        raise ProblemError(403, "forbidden", "insights are read by a person")
    org_id = await org_scope(session, who, org)
    return await insights.summary(session, org_id=org_id, days=days, locale=locale)
