from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from pydantic import TypeAdapter

from kadr_api.context import Ctx
from kadr_api.models import ActionDraft
from kadr_api.services.inbox import AGENT_REQUEST
from kadr_common.ids import new_id

DRAFT_DAYS = 7
ASKED_IN_KADR = frozenset(
    {"move_candidate", "schedule_interview", "cancel_interview", "undo_candidate_change"}
)


def nobody_asked(ctx: Ctx) -> bool:
    return ctx.principal.actor_type == "agent" and not ctx.principal.via_core


def hold(
    c: Ctx,
    name: str,
    route: tuple[str, str],
    values: Mapping[str, Any],
    *,
    body: Any = None,
    query: Mapping[str, Any] | None = None,
    tag: str | None = None,
    page: str = "",
) -> dict[str, Any]:
    names = [n for n in values if n.endswith("_id") and isinstance(values[n], str)]
    plain = TypeAdapter(Any).dump_python({"body": body, "values": dict(values)}, mode="json")
    draft = ActionDraft(
        id=new_id("drf"),
        tenant_id=c.tenant,
        kind=AGENT_REQUEST,
        subject_id=str(values[names[0]])[:40] if names else c.principal.sub[:40],
        job_id=None,
        payload={
            "action": name,
            "for_user": c.principal.sub,
            "method": route[0],
            "path": route[1],
            "query": dict(query or {}),
            "body": plain["body"],
            "tag": tag,
            "page": page,
            "values": plain["values"],
        },
        requested_by_type=c.principal.actor_type,
        requested_by_id=c.principal.agent_id or c.principal.sub,
        status="pending",
        expires_at=c.now + timedelta(days=DRAFT_DAYS),
    )
    c.session.add(draft)
    return {
        "status": "requires_human",
        "draft_id": draft.id,
        "confirm_url": f"{c.settings.public_base_url}/approvals?focus={draft.id}",
        "what_happens": "Nothing changed yet. The page shows every value; the person presses "
        f"Confirm there within {DRAFT_DAYS} days, or removes it.",
    }
