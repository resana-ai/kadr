import re
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.sql import ColumnElement

from kadr_api.context import Ctx
from kadr_api.domain import money
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    ActionDraft,
    Application,
    Approval,
    Candidate,
    HiringTeamMember,
    Interview,
    Job,
    Offer,
    ReviewRequest,
    Scorecard,
    Stage,
)
from kadr_api.schemas.applications import RejectIn
from kadr_api.services import approvals, authz, offers, views
from kadr_api.services.applications import display_name, is_anonymous, reject
from kadr_api.services.messaging import find_template, message_candidate
from kadr_api.services.org import members_by_id

AGENT_REQUEST = "agent_request"
APPLICATION_DRAFTS = ("reject", "propose_reject", "automation_message")


def visible_drafts(ctx: Ctx) -> ColumnElement[bool]:
    applications = select(Application.id).where(
        Application.job_id == ActionDraft.job_id, authz.application_scope(ctx)
    )
    return or_(
        and_(
            ActionDraft.kind == AGENT_REQUEST,
            ActionDraft.payload["for_user"].astext == ctx.principal.sub,
        ),
        and_(
            ActionDraft.kind.in_(APPLICATION_DRAFTS),
            applications.where(Application.id == ActionDraft.subject_id).exists(),
        ),
        and_(
            ActionDraft.kind == "send_offer",
            applications.join(Offer, Offer.application_id == Application.id)
            .where(Offer.id == ActionDraft.subject_id, Offer.job_id == ActionDraft.job_id)
            .exists(),
        ),
    )


def is_mine(ctx: Ctx, draft: ActionDraft) -> bool:
    return bool(draft.payload.get("for_user") == ctx.principal.sub)


async def own_request(ctx: Ctx, draft_id: str) -> ActionDraft:
    draft = await ctx.session.get(ActionDraft, draft_id, with_for_update=True)
    if (
        draft is None
        or draft.tenant_id != ctx.tenant
        or draft.kind != AGENT_REQUEST
        or not is_mine(ctx, draft)
    ):
        raise not_found("draft")
    return draft


def ensure_open(ctx: Ctx, draft: ActionDraft) -> None:
    if draft.status != "pending":
        raise conflict("this draft is no longer pending")
    if ctx.now > draft.expires_at:
        raise conflict("this draft has expired")


def forget_values(draft: ActionDraft) -> None:
    if draft.kind == AGENT_REQUEST:
        kept = ("action", "for_user", "method", "page")
        draft.payload = {k: v for k, v in draft.payload.items() if k in kept}


async def offer_words(ctx: Ctx, offer: Offer | None, job: Job | None) -> dict[str, str] | None:
    app = await ctx.session.get(Application, offer.application_id) if offer else None
    if offer is None or job is None or app is None:
        return None
    if not await offers.can_view_amount(ctx, job, app):
        return None
    pay = offers.compensation(ctx, offer)
    if pay.get("currency", "IRR") != "IRR":
        return None
    return money.rials_in_words(int(pay["amount"]), int(pay["amount"]), "month")


async def approvals_inbox(ctx: Ctx) -> dict[str, Any]:
    pending = (
        await ctx.session.scalars(
            select(Approval).where(Approval.status == "pending").order_by(Approval.created_at)
        )
    ).all()
    mine = [a for a in pending if ctx.principal.sub in a.approver_ids]
    items = []
    for a in mine:
        if a.subject_type == "job":
            job = await ctx.session.get(Job, a.subject_id)
            items.append(
                {
                    "id": a.id,
                    "type": "job",
                    "subject_id": a.subject_id,
                    "title": job.title if job else "",
                    "title_en": job.title_en if job else None,
                    "requested_by": a.requested_by,
                    "created_at": a.created_at,
                    "channels": a.payload.get("channels", []),
                    "reason": a.payload.get("reason"),
                    "pay": views.salary_words(job) if job else None,
                }
            )
        else:
            offer = await ctx.session.get(Offer, a.subject_id)
            job = await ctx.session.get(Job, offer.job_id) if offer else None
            items.append(
                {
                    "id": a.id,
                    "type": "offer",
                    "subject_id": a.subject_id,
                    "title": job.title if job else "",
                    "title_en": job.title_en if job else None,
                    "pay": await offer_words(ctx, offer, job),
                    "requested_by": a.requested_by,
                    "created_at": a.created_at,
                }
            )
    drafts = (
        await ctx.session.scalars(
            select(ActionDraft)
            .where(ActionDraft.status == "pending", visible_drafts(ctx))
            .order_by(ActionDraft.created_at, ActionDraft.id)
        )
    ).all()
    draft_items = [await draft_view(ctx, d) for d in drafts]
    return {"approvals": items, "drafts": draft_items, "stuck": await stuck_approvals(ctx, pending)}


async def stuck_approvals(ctx: Ctx, pending: Sequence[Approval]) -> list[dict[str, Any]]:
    if not approvals.may_reassign(ctx):
        return []
    out = []
    for approval in pending:
        if not await approvals.is_stuck(ctx, approval):
            continue
        offer = (
            await ctx.session.get(Offer, approval.subject_id)
            if approval.subject_type == "offer"
            else None
        )
        job = await ctx.session.get(Job, offer.job_id if offer else approval.subject_id)
        steps = approval.payload.get("steps") or []
        out.append(
            {
                "id": approval.id,
                "type": approval.subject_type,
                "subject_id": approval.subject_id,
                "title": job.title if job else "",
                "title_en": job.title_en if job else None,
                "step": steps[int(approval.payload.get("step", 0))]["name"] if steps else None,
                "created_at": approval.created_at,
                **await approvals.state(ctx, approval),
            }
        )
    return out


ID = re.compile(r"[a-z]{2,6}_[A-Za-z0-9_-]{4,60}")
FINAL_REQUESTS = frozenset({"delete_item", "record_hire", "reveal_identity", "withdraw_offer"})


async def _name_of(ctx: Ctx, value: str) -> str | None:
    if value.startswith("usr"):
        member = (await members_by_id(ctx)).get(value)
        return member.name if member else None
    if value.startswith("app_"):
        app, job, _ = await authz.load_application(ctx, value)
        anon = await is_anonymous(ctx, app)
        cand = None if anon else await ctx.session.get(Candidate, app.candidate_id)
        return f"{display_name(app, cand, anon, ctx.locale)} – {job.title}"
    if value.startswith("job_"):
        return (await authz.load_job(ctx, value))[0].title
    if value.startswith("ofr_"):
        offer, app, job = await offers.load(ctx, value)
        return await _name_of(ctx, offer.application_id)
    if value.startswith("cand_"):
        authz.ensure_org_action(ctx, Action.CANDIDATES_MERGE_IMPORT)
        found = await ctx.session.get(Candidate, value)
        return found.name if found else None
    return None


async def names_in(ctx: Ctx, values: dict[str, Any]) -> dict[str, str]:
    names = {}
    for value in values.values():
        if isinstance(value, str) and ID.fullmatch(value):
            try:
                name = await _name_of(ctx, value)
            except ProblemError:
                continue
            if name:
                names[value] = name
    return names


async def request_view(ctx: Ctx, draft: ActionDraft) -> dict[str, Any]:
    values = draft.payload.get("values") or {}
    return {
        "action": draft.payload.get("action"),
        "values": values,
        "page": draft.payload.get("page"),
        "names": await names_in(ctx, values),
    }


async def draft_view(ctx: Ctx, draft: ActionDraft) -> dict[str, Any]:
    app = (
        await ctx.session.get(Application, draft.subject_id)
        if draft.kind in APPLICATION_DRAFTS
        else None
    )
    job = await ctx.session.get(Job, draft.job_id) if draft.job_id else None
    name = None
    payload = await request_view(ctx, draft) if draft.kind == AGENT_REQUEST else draft.payload
    if app is not None:
        anon = await is_anonymous(ctx, app)
        cand = None if anon else await ctx.session.get(Candidate, app.candidate_id)
        name = display_name(app, cand, anon, ctx.locale)
        if anon and draft.kind in ("reject", "propose_reject"):
            payload = {"reason_code": draft.payload.get("reason_code"), "rationale": None}
    preview = None
    if draft.kind in ("reject", "propose_reject") and app is not None:
        tpl = await find_template(ctx, "reject", "email")
        preview = tpl.body if tpl else None
    return {
        "id": draft.id,
        "kind": draft.kind,
        "status": draft.status,
        "subject_id": draft.subject_id,
        "job_id": draft.job_id,
        "job_title": job.title if job else None,
        "job_title_en": job.title_en if job else None,
        "display_name": name,
        "payload": payload,
        "requested_by": {"type": draft.requested_by_type, "id": draft.requested_by_id},
        "created_at": draft.created_at,
        "expires_at": draft.expires_at,
        "message_preview": preview,
        "pay": await offer_words(ctx, await ctx.session.get(Offer, draft.subject_id), job)
        if draft.kind == "send_offer"
        else None,
        "irreversible": draft.kind in ("reject", "send_offer")
        or (draft.kind == AGENT_REQUEST and draft.payload.get("action") in FINAL_REQUESTS),
    }


async def get_draft(ctx: Ctx, draft_id: str, *, lock: bool = False) -> ActionDraft:
    stmt = select(ActionDraft).where(
        ActionDraft.id == draft_id, ActionDraft.tenant_id == ctx.tenant, visible_drafts(ctx)
    )
    draft = await ctx.session.scalar(stmt.with_for_update() if lock else stmt)
    if draft is None:
        raise not_found("draft")
    return draft


async def execute_draft(ctx: Ctx, draft: ActionDraft, edits: dict[str, Any]) -> dict[str, Any]:
    if not ctx.principal.is_human:
        raise ProblemError(
            403, "requires-human", "drafts are executed only from a human kadr-web session"
        )
    if draft.status != "pending":
        raise conflict("this draft is no longer pending")
    if draft.kind == AGENT_REQUEST:
        raise conflict("confirm this request on the approvals page")
    if ctx.now > draft.expires_at:
        draft.status = "expired"
        raise conflict("this draft has expired")
    result: dict[str, Any] = {}
    if draft.kind in ("reject", "propose_reject"):
        app, job, _ = await authz.load_application(ctx, draft.subject_id)

        payload = {**draft.payload, **edits}
        result = await reject(
            ctx,
            app,
            job,
            RejectIn.model_validate(
                {
                    "reason_code": payload["reason_code"],
                    **{
                        k: v
                        for k, v in payload.items()
                        if k in ("template_id", "send", "send_at", "channel", "subject", "body")
                    },
                }
            ),
        )
    elif draft.kind == "send_offer":
        offer, app, job = await offers.load(ctx, draft.subject_id)
        await offers.send(ctx, offer, app, job)
        result = {"offer_id": offer.id, "status": offer.status}
    elif draft.kind == "automation_message":
        app, job, _ = await authz.load_application(ctx, draft.subject_id)

        action = draft.payload.get("action", {})
        msgs = await message_candidate(
            ctx,
            app,
            str(action.get("template_kind", "custom")),
            channels=tuple(action.get("channels", ["email"])),
            allow_fallback=False,
            require_contact=True,
            template_id=action.get("template_id"),
            body=action.get("body"),
            subject=action.get("subject"),
        )
        if not msgs:
            raise ProblemError(
                422, "validation-error", "no contact or content for the approved channels"
            )
        result = {"messages": [m.id for m in msgs]}
    draft.status = "executed"
    draft.executed_by = ctx.principal.sub
    ctx.audit("draft.executed", draft.id, {"kind": draft.kind})
    return {"draft_id": draft.id, "status": draft.status, "result": result}


async def discard_draft(ctx: Ctx, draft: ActionDraft) -> ActionDraft:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human")
    if draft.kind != AGENT_REQUEST:
        action = {
            "reject": Action.APPLICATION_REJECT,
            "propose_reject": Action.APPLICATION_REJECT,
            "automation_message": Action.MESSAGE_SEND,
            "send_offer": Action.OFFER_MANAGE,
        }[draft.kind]
        await authz.load_job(ctx, draft.job_id or "", action)
    if draft.status != "pending":
        raise conflict("this draft is no longer pending")
    draft.status = "discarded"
    draft.executed_by = ctx.principal.sub
    forget_values(draft)
    if draft.kind == "propose_reject":
        app = await ctx.session.get(Application, draft.subject_id)
        if app is not None:
            app.needs_review = False
    ctx.audit("draft.discarded", draft.id)
    return draft


async def my_tasks(ctx: Ctx) -> dict[str, Any]:
    me = ctx.principal.sub
    my_jobs = list(
        (
            await ctx.session.scalars(
                select(HiringTeamMember.job_id).where(HiringTeamMember.user_id == me)
            )
        ).all()
    )
    review_count = await ctx.session.scalar(
        select(func.count())
        .select_from(Application)
        .join(Stage, Stage.id == Application.stage_id)
        .where(
            Application.job_id.in_(my_jobs or ["-"]),
            Application.needs_review.is_(True),
            Application.status == "active",
            Stage.category.in_(["applied", "screen"]),
        )
    )
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(Interview.status.in_(["scheduled", "completed"]))
        )
    ).all()
    pending_cards = []
    upcoming: list[dict[str, Any]] = []
    for i in interviews:
        if me not in i.interviewers:
            continue
        if i.starts_at and i.starts_at > ctx.now and i.status == "scheduled":
            job = await ctx.session.get(Job, i.job_id)
            upcoming.append(
                {
                    "id": i.id,
                    "kind": i.kind,
                    "starts_at": i.starts_at,
                    "job_title": job.title if job else "",
                }
            )
        if i.ends_at and i.ends_at < ctx.now:
            done = await ctx.session.scalar(
                select(Scorecard.id).where(
                    Scorecard.interview_id == i.id, Scorecard.interviewer_id == me
                )
            )
            if not done:
                job = await ctx.session.get(Job, i.job_id)
                pending_cards.append(
                    {
                        "interview_id": i.id,
                        "job_title": job.title if job else "",
                        "ended_at": i.ends_at,
                        "overdue": ctx.now - i.ends_at > timedelta(hours=24),
                    }
                )
    approvals = [
        a
        for a in (
            await ctx.session.scalars(select(Approval).where(Approval.status == "pending"))
        ).all()
        if me in a.approver_ids
    ]
    drafts = await ctx.session.scalar(
        select(func.count())
        .select_from(ActionDraft)
        .where(
            ActionDraft.status == "pending",
            ActionDraft.job_id.in_(my_jobs or ["-"])
            | (
                (ActionDraft.kind == AGENT_REQUEST) & (ActionDraft.payload["for_user"].astext == me)
            ),
        )
    )
    stale_cut = ctx.now - timedelta(days=7)
    stale = await ctx.session.scalar(
        select(func.count())
        .select_from(Application)
        .where(
            Application.job_id.in_(my_jobs or ["-"]),
            Application.status == "active",
            Application.last_activity_at < stale_cut,
        )
    )
    reviews = (
        await ctx.session.scalars(
            select(ReviewRequest).where(
                ReviewRequest.reviewer_id == me, ReviewRequest.status != "resolved"
            )
        )
    ).all()
    return {
        "reviews_waiting": int(review_count or 0),
        "scorecards_pending": pending_cards,
        "upcoming_interviews": sorted(upcoming, key=lambda x: x["starts_at"])[:10],
        "upcoming_interviews_total": len(upcoming),
        "approvals_waiting": len(approvals),
        "drafts_waiting": int(drafts or 0),
        "stale_applications": int(stale or 0),
        "human_review_requests": [
            {"id": r.id, "application_id": r.application_id, "due_at": r.due_at} for r in reviews
        ],
        "my_job_ids": my_jobs,
    }
