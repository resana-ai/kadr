from collections import deque
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import Activity, Application, Candidate
from kadr_api.models.system import PendingVaghtUpdate, ProcessedEvent
from kadr_api.services import applications, authz
from kadr_common.ids import is_id
from kadr_common.platform import PlatformError
from kadr_common.shared_events import SharedActivity

BOOKING_ROOT = "vaght.booking.created"
BOOKING_MOVE = "vaght.booking.rescheduled"
BINDINGS = (BOOKING_ROOT, BOOKING_MOVE)
WAIT_WINDOW = timedelta(days=7)
REPORTS = {
    "tavan": ("tavan.attempt.scored", "att", "attempts"),
    "sohbat": ("sohbat.report.ready", "ses", "sessions"),
}


async def _latest(ctx: Ctx, app: Application) -> list[Activity]:
    precedence = case(
        (
            Activity.kind.in_(
                (
                    "sohbat.invitation.revoked",
                    "sohbat.invitation.withdrawn",
                    "tavan.invitation.cancelled",
                    "tavan.invitation.withdrawn",
                    "vaght.booking.cancelled",
                )
            ),
            3,
        ),
        (
            Activity.kind.in_(
                ("sohbat.report.ready", "tavan.attempt.scored", "vaght.booking.completed")
            ),
            2,
        ),
        else_=1,
    )
    rank = func.row_number().over(
        partition_by=Activity.actor_id,
        order_by=(Activity.at.desc(), precedence.desc(), Activity.id.desc()),
    )
    ordered = (
        select(Activity.id, rank.label("position"))
        .where(
            Activity.application_id == app.id,
            Activity.tenant_id == ctx.tenant,
            Activity.actor_type == "service",
            Activity.actor_id.in_(("tavan", "sohbat", "vaght")),
            Activity.kind.startswith(Activity.actor_id + "."),
        )
        .subquery()
    )
    query = (
        select(Activity)
        .join(ordered, ordered.c.id == Activity.id)
        .where(ordered.c.position == 1, Activity.tenant_id == ctx.tenant)
        .order_by(Activity.at.desc(), Activity.id.desc())
    )
    return list(await ctx.session.scalars(query))


async def _eligible(ctx: Ctx, app: Application, access: authz.Access) -> bool:
    if not (
        ctx.principal.is_human
        and app.status == "active"
        and access.allows(Action.JOB_MANAGE)
        and access.allows(Action.CONTACT_VIEW)
    ) or await applications.is_anonymous(ctx, app):
        return False
    candidate = await ctx.session.get(Candidate, app.candidate_id)
    return bool(
        candidate
        and candidate.tenant_id == ctx.tenant
        and not candidate.deleted_at
        and not candidate.merged_into
    )


def _destination(ctx: Ctx, app: Application, entry: Activity) -> str | None:
    product = entry.actor_id
    if product not in REPORTS or not entry.ref:
        return None
    expected, prefix, section = REPORTS[product]
    if entry.kind != expected or not is_id(entry.ref, prefix) or not is_id(app.id, "app"):
        return None
    origin = ctx.settings.sohbat_web_url if product == "sohbat" else ctx.settings.tavan_web_url
    if not origin:
        return None
    try:
        parts = urlsplit(origin)
        if (
            not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or parts.path not in ("", "/")
        ):
            return None
        if parts.scheme != "https" and not (
            parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")
        ):
            return None
        if "\\" in origin or "@" in origin or any(c.isspace() for c in origin):
            return None
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        return None
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    locale = "/en" if ctx.locale == "en" else ""
    return (
        f"{parts.scheme}://{host}{port}{locale}/org/{section}/{entry.ref}?kadr_application={app.id}"
    )


async def summary(ctx: Ctx, app: Application, access: authz.Access) -> list[dict[str, Any]]:
    entries = await _latest(ctx, app)
    if not entries:
        return []
    eligible = await _eligible(ctx, app, access)
    return [
        {
            "id": entry.id,
            "kind": entry.kind,
            "at": entry.at,
            "product": entry.actor_id,
            "revision": entry.meta.get("revision")
            if entry.kind == "tavan.attempt.scored"
            else None,
            "review": eligible and _destination(ctx, app, entry) is not None,
        }
        for entry in entries
    ]


async def review(ctx: Ctx, app: Application, access: authz.Access, activity_id: str) -> str:
    if not await _eligible(ctx, app, access):
        raise not_found("activity")
    entry = next((row for row in await _latest(ctx, app) if row.id == activity_id), None)
    if entry is None or not entry.actor_id or not (target := _destination(ctx, app, entry)):
        raise not_found("activity")
    try:
        installed = await ctx.platform.installed_products(ctx.tenant)
    except PlatformError as exc:
        if exc.status in {403, 404}:
            raise not_found("activity") from exc
        raise ProblemError(503, "installation-check-unavailable") from exc
    if not {"kadr", entry.actor_id}.issubset(installed):
        raise not_found("activity")
    ctx.audit("shared.review_requested", app.id, {"product": entry.actor_id, "activity": entry.id})
    return target


async def record(ctx: Ctx, notice: SharedActivity) -> bool:
    if notice.tenant_id != ctx.tenant or notice.emitted_at > ctx.now + timedelta(minutes=2):
        return False
    try:
        installed = await ctx.platform.installed_products(ctx.tenant)
    except PlatformError as exc:
        if exc.status in {403, 404}:
            return False
        raise ProblemError(503, "installation-check-unavailable") from exc
    if not {"kadr", notice.product}.issubset(installed):
        return False
    resource = "vaght" if notice.product == "vaght" else notice.subject
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:resource, 0))"),
        {"resource": f"kadr:{ctx.tenant}:{resource}"},
    )
    query = (
        select(Application)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .where(
            Application.tenant_id == ctx.tenant,
            Candidate.tenant_id == ctx.tenant,
            Application.id == notice.application_id,
            Application.status == "active",
            Candidate.deleted_at.is_(None),
            Candidate.merged_into.is_(None),
            Application.created_at <= notice.occurred_at,
        )
        .with_for_update()
    )
    if notice.guest_account:
        query = query.where(Candidate.resana_user_id == notice.guest_account)
    application = await ctx.session.scalar(query)
    if application is None:
        return False
    accepted = await ctx.session.scalar(
        insert(ProcessedEvent)
        .values(consumer=f"shared:{notice.product}:{ctx.tenant}", event_id=notice.event_id)
        .on_conflict_do_nothing()
        .returning(ProcessedEvent.event_id)
    )
    if not accepted:
        return False
    recorded = await _project(ctx, application, notice)
    if recorded is None:
        ctx.session.add(
            PendingVaghtUpdate(
                tenant_id=ctx.tenant,
                event_id=notice.event_id,
                application_id=application.id,
                candidate_id=application.candidate_id,
                depends_on=notice.previous_booking or notice.subject,
                subject=notice.subject,
                kind=notice.kind,
                party=notice.party,
                reverted=notice.reverted,
                occurred_at=notice.occurred_at,
                expires_at=ctx.now + WAIT_WINDOW,
            )
        )
        return False
    if recorded and (notice.kind in BINDINGS or notice.party):
        await _recover(ctx, application, notice.subject)
    return recorded


async def _recover(ctx: Ctx, application: Application, booking_id: str) -> None:
    queue = deque([booking_id])
    while queue:
        parent = queue.popleft()
        waiting = await ctx.session.scalars(
            select(PendingVaghtUpdate)
            .where(
                PendingVaghtUpdate.tenant_id == ctx.tenant,
                PendingVaghtUpdate.application_id == application.id,
                PendingVaghtUpdate.depends_on == parent,
            )
            .order_by(PendingVaghtUpdate.occurred_at, PendingVaghtUpdate.event_id)
            .with_for_update()
        )
        for row in waiting:
            if row.expires_at <= ctx.now or row.candidate_id != application.candidate_id:
                await ctx.session.delete(row)
                continue
            notice = SharedActivity(
                tenant_id=ctx.tenant,
                event_id=row.event_id,
                kind=row.kind,
                application_id=application.id,
                subject=row.subject,
                previous_booking=parent if row.kind == BOOKING_MOVE else None,
                emitted_at=row.occurred_at,
                occurred_at=row.occurred_at,
                party=row.party,
                reverted=row.reverted,
            )
            result = await _project(ctx, application, notice)
            if result is None:
                continue
            await ctx.session.delete(row)
            if result and row.kind == BOOKING_MOVE:
                queue.append(row.subject)


async def _project(ctx: Ctx, application: Application, notice: SharedActivity) -> bool | None:
    subjects = [notice.subject]
    if notice.previous_booking:
        subjects.append(notice.previous_booking)
    history = (
        await ctx.session.scalars(
            select(Activity)
            .where(
                Activity.tenant_id == ctx.tenant,
                Activity.ref.in_(subjects),
                Activity.actor_type == "service",
                Activity.actor_id == notice.product,
            )
            .order_by(Activity.at.desc(), Activity.id.desc())
        )
    ).all()
    if any(row.application_id != application.id for row in history):
        return False
    prior = [row for row in history if row.ref == notice.subject]
    if notice.product == "vaght":
        if notice.kind in BINDINGS and any(row.kind in BINDINGS for row in prior):
            return False
        if notice.kind != BOOKING_ROOT:
            parent = notice.previous_booking or notice.subject
            binding = next(
                (row for row in history if row.ref == parent and row.kind in BINDINGS), None
            )
            if not binding:
                return None
            if binding.at > notice.occurred_at:
                return False
        if notice.reverted and not any(
            row.kind.startswith(f"vaght.booking.{notice.party}_") for row in prior
        ):
            return None
    for entry in prior:
        if notice.party:
            if entry.kind.startswith(f"vaght.booking.{notice.party}_"):
                if entry.at >= notice.occurred_at:
                    return False
                if entry.kind == notice.label:
                    return None
                break
        elif entry.kind == notice.label:
            if entry.at >= notice.occurred_at or not notice.revision:
                return False
            if entry.meta.get("revision", 0) >= notice.revision:
                return False
        elif notice.product == "vaght" and entry.at > notice.occurred_at:
            return False

    row = ctx.activity(
        notice.label,
        application_id=application.id,
        job_id=application.job_id,
        ref=notice.subject,
        actor={"type": "service", "id": notice.product},
        meta={"revision": notice.revision} if notice.revision else {},
    )
    row.at = notice.occurred_at
    return True
