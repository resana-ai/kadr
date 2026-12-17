from typing import Any

import structlog
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from kadr_api.context import Ctx, tenant_ctx
from kadr_api.errors import conflict
from kadr_api.mcp.actions import confirm, person_headers
from kadr_api.mcp.catalog import ACTIONS
from kadr_api.mcp.holding import ASKED_IN_KADR
from kadr_api.models import ActionDraft
from kadr_api.security import Authed, Principal, ensure_human
from kadr_api.services import inbox

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/v1", tags=["settings"])


async def _in_tenant(request: Request, principal: Principal, draft_id: str, step: Any) -> Any:
    app = request.app
    async with app.state.sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(request, session, principal.tenant, app.state.platform, principal)
        draft = await inbox.own_request(ctx, draft_id)
        return step(ctx, draft)


def _claim(ctx: Ctx, draft: ActionDraft) -> dict[str, Any]:
    inbox.ensure_open(ctx, draft)
    name = str(draft.payload.get("action"))
    action = ACTIONS.get(name)
    listed = action is not None and (action.kind == "critical" or action.tells)
    if not listed and name not in ASKED_IN_KADR:
        raise conflict("this request is no longer supported")
    draft.status = "running"
    return dict(draft.payload)


def _finish(ctx: Ctx, draft: ActionDraft, done: bool) -> None:
    draft.status = "executed" if done else "pending"
    if done:
        draft.executed_by = ctx.principal.sub
        inbox.forget_values(draft)
        ctx.audit("draft.executed", draft.id, {"kind": draft.payload.get("action")})


@router.post("/action-drafts/{draft_id}/confirm")
async def confirm_request(draft_id: str, request: Request, principal: Authed) -> Response:
    ensure_human(principal, "a person confirms this in Kadr")
    payload = await _in_tenant(request, principal, draft_id, _claim)
    done = False
    try:
        res = await confirm(request.app, person_headers(request, principal.tenant), payload)
        done = res.is_success
    finally:
        await _in_tenant(request, principal, draft_id, lambda ctx, draft: _finish(ctx, draft, done))
    if not done:
        log.info("agent_request.refused", action=payload.get("action"), status=res.status_code)
        return Response(
            res.content, status_code=res.status_code, media_type="application/problem+json"
        )
    return JSONResponse(
        {"draft_id": draft_id, "status": "executed", "page": payload.get("page") or None}
    )
