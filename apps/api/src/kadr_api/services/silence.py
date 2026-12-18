from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from kadr_api.context import Ctx
from kadr_api.domain.notifications import job_name, notice
from kadr_api.models import (
    Activity,
    Application,
    CandidateMessage,
    Interview,
    Job,
    Offer,
)
from kadr_api.services.org import settings_dict

ACTIVITY = "application.silent"
ACTIVITY_EVENT = "kadr.application.silent"
LONGEST = 60


async def _asks(ctx: Ctx, before: datetime) -> list[tuple[str, str, datetime]]:
    interviews = await ctx.session.execute(
        select(Interview.application_id, Interview.id, Interview.updated_at).where(
            Interview.status == "proposed", Interview.updated_at <= before
        )
    )
    offers = await ctx.session.execute(
        select(Offer.application_id, Offer.id, Offer.sent_at).where(
            Offer.status == "sent", Offer.sent_at <= before, Offer.expires_at > ctx.now
        )
    )
    written = await ctx.session.execute(
        select(CandidateMessage.application_id, CandidateMessage.id, CandidateMessage.sent_at)
        .ext(distinct_on(CandidateMessage.application_id))
        .where(
            CandidateMessage.direction == "out",
            CandidateMessage.kind == "custom",
            CandidateMessage.created_by.like("usr%"),
            CandidateMessage.sent_at.is_not(None),
            CandidateMessage.sent_at >= ctx.now - timedelta(days=LONGEST),
        )
        .order_by(CandidateMessage.application_id, CandidateMessage.sent_at.desc())
    )
    found = [(str(a), str(i), at) for a, i, at in (*interviews, *offers) if at]
    return found + [(str(a), str(i), at) for a, i, at in written if at and at <= before]


async def look(ctx: Ctx) -> int:
    days = int((await settings_dict(ctx)).get("candidate_silent_days", 5) or 0)
    if days <= 0:
        return 0
    asks = await _asks(ctx, ctx.now - timedelta(days=days))
    if not asks:
        return 0
    ids = {a for a, _, _ in asks}
    heard = {
        str(a): at
        for a, at in await ctx.session.execute(
            select(CandidateMessage.application_id, func.max(CandidateMessage.created_at))
            .where(CandidateMessage.direction == "in", CandidateMessage.application_id.in_(ids))
            .group_by(CandidateMessage.application_id)
        )
    }
    told = set(
        await ctx.session.scalars(
            select(Activity.ref).where(Activity.kind == ACTIVITY, Activity.application_id.in_(ids))
        )
    )
    waiting: dict[str, tuple[str, datetime]] = {}
    for app_id, ref, since in asks:
        if ref in told or (app_id in heard and heard[app_id] >= since):
            continue
        if app_id not in waiting or since > waiting[app_id][1]:
            waiting[app_id] = (ref, since)
    count = 0
    for app_id, (ref, since) in waiting.items():
        app = await ctx.session.get(Application, app_id)
        job = await ctx.session.get(Job, app.job_id) if app else None
        if app is None or job is None or app.status != "active":
            continue
        passed = (ctx.now - since).days
        ctx.notify(
            [app.owner_id or job.owner_id],
            "candidate_silent",
            notice("candidate_silent", job=job_name(job), days=passed),
            link=f"/applications/{app.id}",
        )
        ctx.emit(
            ACTIVITY_EVENT,
            {
                "application_id": app.id,
                "job_id": job.id,
                "waiting_since": since.isoformat(),
                "days": passed,
            },
        )
        ctx.activity(
            ACTIVITY,
            application_id=app.id,
            job_id=job.id,
            ref=ref,
            meta={"since": since.isoformat(), "days": passed},
            actor={"type": "system", "id": "kadr-automation"},
        )
        count += 1
    return count
