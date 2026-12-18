from typing import Any

from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.offer_steps import (
    NoApproverError,
    OfferStep,
    parse_steps,
    resolve,
    stuck,
    waiting_for,
)
from kadr_api.domain.permissions import Action, Scope, scope_of
from kadr_api.errors import ProblemError, conflict, not_found, requires_human
from kadr_api.models import Approval, Job, Offer
from kadr_api.services import authz
from kadr_api.services.org import approvers, members_by_id, settings_dict, sync_members


async def refresh_members(ctx: Ctx) -> None:
    await sync_members(ctx)
    await ctx.session.flush()
    ctx.cache.pop("members", None)


async def active_ids(ctx: Ctx) -> set[str]:
    return {k for k, m in (await members_by_id(ctx)).items() if m.active}


def as_payload(step: OfferStep) -> dict[str, Any]:
    return {
        "name": step.name,
        "when": step.when,
        "rule": "all" if step.everyone else "any",
        "configured": step.approver_ids,
    }


async def ready(ctx: Ctx, step: dict[str, Any], *, strict: bool = True) -> dict[str, Any]:
    try:
        return resolve(
            step, await active_ids(ctx), await approvers(ctx, "offer_approver_ids"), strict=strict
        )
    except NoApproverError as exc:
        name = exc.step or "default"
        raise ProblemError(
            409,
            "approver-missing",
            f"the approval step “{name}” has nobody who can approve it",
            step=exc.step,
        ) from exc


async def people(ctx: Ctx, ids: list[str], decided: set[str]) -> list[dict[str, Any]]:
    members = await members_by_id(ctx)
    return [
        {
            "user_id": i,
            "name": members[i].name if i in members else None,
            "active": i in members and members[i].active,
            "decided": i in decided,
        }
        for i in ids
    ]


def decided_by(approval: Approval) -> set[str]:
    return {str(d["by"]) for d in approval.decisions}


def may_reassign(ctx: Ctx) -> bool:
    return ctx.principal.is_human and (
        scope_of(authz.role(ctx), Action.SETTINGS_MANAGE) != Scope.NONE
    )


async def is_stuck(ctx: Ctx, approval: Approval) -> bool:
    return approval.status == "pending" and stuck(
        approval.approver_ids, approval.rule, decided_by(approval), await active_ids(ctx)
    )


async def state(ctx: Ctx, approval: Approval) -> dict[str, Any]:
    return {
        "people": await people(ctx, approval.approver_ids, decided_by(approval)),
        "rule": approval.rule,
        "stuck": await is_stuck(ctx, approval),
        "can_reassign": approval.status == "pending" and may_reassign(ctx),
        "reassigned": approval.payload.get("reassigned") or [],
    }


async def reassign(
    ctx: Ctx, approval_id: str, *, from_user_id: str, to_user_id: str, reason: str | None
) -> Approval:
    if not ctx.principal.is_human:
        raise requires_human("a person decides who approves")
    authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
    approval = await ctx.session.scalar(
        select(Approval)
        .where(Approval.id == approval_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if approval is None:
        raise not_found("approval")
    if approval.status != "pending":
        raise conflict("this approval is already closed")
    await refresh_members(ctx)
    active = await active_ids(ctx)
    waiting = waiting_for(approval.approver_ids, approval.rule, decided_by(approval))
    if from_user_id not in waiting:
        raise conflict("this person is not waited for in this step")
    if from_user_id in active:
        raise conflict("this person is still active; only someone who left can be replaced")
    if to_user_id not in active:
        raise ProblemError(422, "validation-error", "choose an active member of the workspace")
    if to_user_id in approval.approver_ids:
        raise conflict("this person is already an approver of this step")
    approval.approver_ids = [to_user_id if i == from_user_id else i for i in approval.approver_ids]
    approval.payload = {
        **approval.payload,
        "reassigned": [
            *(approval.payload.get("reassigned") or []),
            {
                "from": from_user_id,
                "to": to_user_id,
                "by": ctx.principal.sub,
                "reason": reason,
                "at": ctx.now.isoformat(),
            },
        ],
    }
    offer = (
        await ctx.session.get(Offer, approval.subject_id)
        if approval.subject_type == "offer"
        else None
    )
    job_id = offer.job_id if offer else approval.subject_id
    job = await ctx.session.get(Job, job_id)
    ctx.activity(
        f"{approval.subject_type}.approver_changed",
        application_id=offer.application_id if offer else None,
        job_id=job_id,
        ref=approval.subject_id,
        meta={"from": from_user_id, "to": to_user_id, "reason": reason},
    )
    ctx.audit(
        f"{approval.subject_type}.approver_changed",
        approval.subject_id,
        {"approval_id": approval.id, "from": from_user_id, "to": to_user_id, "reason": reason},
    )
    key = "offer_approval_requested" if offer else "job_approval_requested"
    ctx.notify(
        [to_user_id],
        "approval_requested",
        notice(key, job=job_name(job)),
        link=f"/approvals?focus={approval.id}",
    )
    return approval


async def steps_check(ctx: Ctx) -> dict[str, Any]:
    active = await active_ids(ctx)
    defaults = await approvers(ctx, "offer_approver_ids")
    configured = [str(i) for i in (await settings_dict(ctx)).get("offer_approver_ids") or []]
    out = []
    for step in parse_steps((await settings_dict(ctx)).get("offer_approval_steps")):
        now = resolve(as_payload(step), active, defaults, strict=False)
        out.append(
            {
                "name": step.name,
                "when": step.when,
                "rule": now["rule"],
                "people": await people(ctx, now["configured"], set()),
                "no_active_approver": now["covered"],
                "covered_by": await people(ctx, now["approver_ids"], set())
                if now["covered"]
                else [],
            }
        )
    return {
        "steps": out,
        "default": {
            "people": await people(ctx, configured, set()),
            "used": await people(ctx, defaults, set()),
            "no_active_approver": bool(configured) and not any(i in active for i in configured),
        },
    }


async def check_people(ctx: Ctx, ids: list[str]) -> None:
    unknown = set(ids) - await active_ids(ctx)
    if unknown:
        raise ProblemError(
            422, "validation-error", "every approver must be an active member of the workspace"
        )
