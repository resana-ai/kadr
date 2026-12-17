import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import Ctx, tenant_ctx
from kadr_api.db import system_session
from kadr_api.domain.notifications import job_name, notice
from kadr_api.models import (
    ActionDraft,
    Application,
    CandidateFile,
    DsrTask,
    ExportJob,
    Interview,
    Job,
    JobPosting,
    Offer,
    Org,
    ReviewRequest,
    SchedulingLink,
    Scorecard,
    Stage,
)
from kadr_api.models.system import PendingVaghtUpdate
from kadr_api.services import drafting, inbox, messaging, publishing, silence
from kadr_api.services.applications import finalize_rejection
from kadr_api.services.automation import run_due
from kadr_api.services.fields import read_waiting
from kadr_api.services.org import settings_dict
from kadr_api.services.privacy import apply_retention, report_core_dsr, run_dsr
from kadr_api.services.rediscovery import look_for_open_jobs
from kadr_common.platform import PlatformClient

log = structlog.get_logger(__name__)

JobFn = Callable[[Ctx], Awaitable[int]]


async def tenants(session: AsyncSession) -> list[str]:
    return list((await session.scalars(select(Org.id))).all())


async def per_tenant(
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    fn: JobFn,
    now: datetime,
) -> int:
    async with system_session(sessionmaker) as session:
        ids = await tenants(session)
    total = 0
    for tenant_id in ids:
        try:
            async with sessionmaker() as session, session.begin():
                ctx = await tenant_ctx(None, session, tenant_id, platform)
                ctx.now = now
                total += await fn(ctx)
        except Exception:
            log.exception("job.tenant_failed", job=fn.__name__, tenant=tenant_id)
    return total


async def scheduled_rejections(ctx: Ctx) -> int:

    rows = (
        await ctx.session.scalars(
            select(Application).where(
                Application.status == "rejection_scheduled",
                Application.rejection_send_at <= ctx.now,
            )
        )
    ).all()
    for app in rows:
        job = await ctx.session.get(Job, app.job_id)
        if job is not None:
            await finalize_rejection(ctx, app, job)
    return len(rows)


async def sla_marks(ctx: Ctx) -> int:
    rows = (
        await ctx.session.execute(
            select(Application, Stage)
            .join(Stage, Stage.id == Application.stage_id)
            .where(Application.status == "active", Stage.sla_hours.is_not(None))
        )
    ).all()
    changed = 0
    for app, stage in rows:
        breached = (ctx.now - app.stage_entered_at) > timedelta(hours=stage.sla_hours or 0)
        if breached != app.sla_breached:
            app.sla_breached = breached
            changed += 1
    return changed


async def interview_reminders(ctx: Ctx) -> int:
    cal = await messaging.calendar(ctx)
    rows = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.status == "scheduled",
                Interview.starts_at > ctx.now,
                Interview.starts_at <= ctx.now + timedelta(hours=25),
            )
        )
    ).all()
    sent = 0
    for interview in rows:
        if not (interview.starts_at is not None):
            raise RuntimeError("invariant violated")
        for label, lead in (("24h", timedelta(hours=24)), ("1h", timedelta(hours=1))):
            due = cal.reminder_before(interview.starts_at, lead)
            if label in interview.reminders_sent or ctx.now < due:
                continue
            app = await ctx.session.get(Application, interview.application_id)
            if app is None:
                continue
            where = interview.meeting_url or ("the office" if app.locale == "en" else "دفتر شرکت")
            await messaging.message_candidate(
                ctx,
                app,
                "reminder",
                channels=("sms",),
                extra={
                    "interview": {
                        "when": messaging.format_when(interview.starts_at, app.locale),
                        "where": where,
                    }
                },
            )
            ctx.notify(
                interview.interviewers,
                "interview_reminder",
                notice(
                    "interview_reminder",
                    when={
                        "en": messaging.format_when(interview.starts_at, "en"),
                        "fa": messaging.format_when(interview.starts_at, "fa"),
                    },
                ),
                link=f"/interviews/{interview.id}",
            )
            interview.reminders_sent = [*interview.reminders_sent, label]
            sent += 1
    return sent


async def scheduling_link_followups(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(SchedulingLink).where(SchedulingLink.chosen_slot_id.is_(None))
        )
    ).all()
    count = 0
    for link in rows:
        interview = await ctx.session.get(Interview, link.interview_id)
        if interview is None or interview.status != "proposed":
            continue
        app = await ctx.session.get(Application, interview.application_id)
        if app is None:
            continue
        if (
            link.reminded_at is None
            and ctx.now - link.created_at >= timedelta(hours=24)
            and ctx.now < link.expires_at
        ):
            await messaging.message_candidate(
                ctx,
                app,
                "invite",
                channels=("sms",),
                extra={"link": {"deadline": messaging.hours(48)}},
                portal_path="/schedule",
            )
            link.reminded_at = ctx.now
            count += 1
        if not link.expired_alerted and ctx.now >= link.expires_at:
            job = await ctx.session.get(Job, interview.job_id)
            ctx.notify(
                [app.owner_id or (job.owner_id if job else "")],
                "schedule_link_expired",
                notice("schedule_link_expired"),
                link=f"/applications/{app.id}",
            )
            link.expired_alerted = True
            count += 1
    return count


async def scorecard_reminders(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.status.in_(["scheduled", "completed"]),
                Interview.ends_at <= ctx.now,
                Interview.ends_at >= ctx.now - timedelta(days=3),
            )
        )
    ).all()
    count = 0
    for interview in rows:
        if not (interview.ends_at is not None):
            raise RuntimeError("invariant violated")
        if interview.status == "scheduled":
            interview.status = "completed"
        done = set(
            (
                await ctx.session.scalars(
                    select(Scorecard.interviewer_id).where(Scorecard.interview_id == interview.id)
                )
            ).all()
        )
        missing = [u for u in interview.interviewers if u not in done]
        for label, after in (("sc2h", timedelta(hours=2)), ("sc24h", timedelta(hours=24))):
            if (
                missing
                and label not in interview.reminders_sent
                and ctx.now - interview.ends_at >= after
            ):
                ctx.notify(
                    missing,
                    "scorecard_reminder",
                    notice("scorecard_reminder"),
                    link=f"/interviews/{interview.id}/scorecard",
                )
                interview.reminders_sent = [*interview.reminders_sent, label]
                count += 1
    return count


async def offer_expiry(ctx: Ctx) -> int:
    rows = (await ctx.session.scalars(select(Offer).where(Offer.status == "sent"))).all()
    count = 0
    for offer in rows:
        app = await ctx.session.get(Application, offer.application_id)
        job = await ctx.session.get(Job, offer.job_id)
        if app is None or job is None:
            continue
        if (
            "48h" not in offer.reminders_sent
            and offer.expires_at - ctx.now <= timedelta(hours=48)
            and ctx.now < offer.expires_at
        ):
            await messaging.message_candidate(
                ctx,
                app,
                "custom",
                channels=("email",),
                subject={"en": "Your offer is about to expire", "fa": "یادآوری پیشنهاد همکاری"},
                body={
                    "en": "Hi {{candidate.first_name}}, the time to reply to your offer for {{job.title}} is almost up: {{portal.url}}",
                    "fa": "{{candidate.first_name}} عزیز، مهلت جواب به پیشنهاد همکاری «{{job.title}}» دارد تمام می‌شود: {{portal.url}}",
                },
                portal_path="/offer",
            )
            ctx.notify(
                [offer.created_by],
                "offer_expiring",
                notice("offer_expiring", job=job_name(job)),
                link=f"/offers/{offer.id}",
            )
            ctx.emit(
                "kadr.offer.expiring",
                {
                    "offer_id": offer.id,
                    "application_id": app.id,
                    "job_id": job.id,
                    "expires_at": offer.expires_at.isoformat(),
                    "status": "expiring",
                },
            )
            offer.reminders_sent = [*offer.reminders_sent, "48h"]
            count += 1
        if ctx.now >= offer.expires_at:
            offer.status = "expired"
            ctx.notify(
                [offer.created_by, job.owner_id],
                "offer_result",
                notice("offer_expired", job=job_name(job)),
                link=f"/offers/{offer.id}",
            )
            ctx.emit(
                "kadr.offer.expiring",
                {
                    "offer_id": offer.id,
                    "application_id": app.id,
                    "job_id": job.id,
                    "expires_at": offer.expires_at.isoformat(),
                    "status": "expired",
                },
            )
            ctx.activity(
                "offer.expired",
                application_id=app.id,
                job_id=job.id,
                ref=offer.id,
                actor={"type": "system", "id": "kadr-automation"},
            )
            count += 1
    return count


async def still_reviewing(ctx: Ctx) -> int:

    days = int((await settings_dict(ctx)).get("still_reviewing_days", 14))
    cut = ctx.now - timedelta(days=days)
    rows = (
        await ctx.session.scalars(
            select(Application).where(
                Application.status == "active",
                Application.last_activity_at < cut,
                Application.still_reviewing_sent_at.is_(None),
            )
        )
    ).all()
    for app in rows:
        await messaging.message_candidate(ctx, app, "still_reviewing", channels=("email",))
        app.still_reviewing_sent_at = ctx.now
    return len(rows)


async def silent_candidates(ctx: Ctx) -> int:
    return await silence.look(ctx)


async def review_request_reminders(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(select(ReviewRequest).where(ReviewRequest.status != "resolved"))
    ).all()
    count = 0
    for row in rows:
        age = (ctx.now - row.created_at).days
        for day in (3, 6):
            if age >= day and day not in row.reminders_sent:
                ctx.notify(
                    [row.reviewer_id or ""],
                    "review_request",
                    notice("review_due", days=7 - day),
                    link=f"/applications/{row.application_id}",
                )
                row.reminders_sent = [*row.reminders_sent, day]
                count += 1
    return count


async def guided_reminders(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(
                JobPosting.status == "awaiting_manual",
                JobPosting.reminder_sent_at.is_(None),
                JobPosting.created_at <= ctx.now - timedelta(hours=24),
            )
        )
    ).all()
    for posting in rows:
        job = await ctx.session.get(Job, posting.job_id)
        ctx.notify(
            [job.owner_id if job else ""],
            "guided_unposted",
            notice("guided_unposted", job=job_name(job), channel=posting.channel_label),
            link=f"/jobs/{posting.job_id}/publish",
        )
        posting.reminder_sent_at = ctx.now
    return len(rows)


async def scheduled_careers(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(
                JobPosting.mode.in_(("careers", "feed")),
                JobPosting.status == "scheduled",
                JobPosting.scheduled_at <= ctx.now,
            )
        )
    ).all()
    for posting in rows:
        posting.status = "published"
        posting.posted_at = ctx.now
    return len(rows)


async def expire_drafts(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(ActionDraft).where(
                ActionDraft.status == "pending", ActionDraft.expires_at <= ctx.now
            )
        )
    ).all()
    for draft in rows:
        draft.status = "expired"
        person = str(draft.payload.get("for_user") or draft.requested_by_id)
        inbox.forget_values(draft)
        ctx.notify([person], "draft_expired", notice("draft_expired"))
    return len(rows)


async def process_dsr(ctx: Ctx) -> int:
    rows = (await ctx.session.scalars(select(DsrTask).where(DsrTask.status == "open"))).all()
    for task in rows:
        await run_dsr(ctx, task)
    return len(rows)


async def retention(ctx: Ctx) -> int:
    stats = await apply_retention(ctx)
    return stats["deleted"] + stats["pool_expired"]


async def purge(ctx: Ctx) -> int:
    res = await ctx.session.execute(
        delete(ExportJob).where(ExportJob.created_at < ctx.now - timedelta(days=7))
    )
    pending = await ctx.session.execute(
        delete(PendingVaghtUpdate).where(
            PendingVaghtUpdate.tenant_id == ctx.tenant,
            PendingVaghtUpdate.expires_at <= ctx.now,
        )
    )
    return sum(int(getattr(result, "rowcount", 0) or 0) for result in (res, pending))


REPARSE_ATTEMPTS = 4


async def reparse_failed(ctx: Ctx) -> int:
    rows = (
        await ctx.session.scalars(
            select(CandidateFile)
            .where(
                CandidateFile.parse_status == "parse_failed",
                CandidateFile.parse_attempts < REPARSE_ATTEMPTS,
                CandidateFile.core_file_id.is_not(None),
            )
            .limit(100)
        )
    ).all()
    sent = 0
    for row in rows:
        wait = timedelta(minutes=10 * 2 ** max(row.parse_attempts - 1, 0))
        if row.parsed_at and row.parsed_at > ctx.now - wait:
            continue
        row.parse_status = "pending"
        ctx.command(
            "intake_items",
            row.application_id or row.candidate_id,
            {
                "command": "reparse",
                "application_id": row.application_id,
                "file_id": row.id,
                "core_file_id": row.core_file_id,
                "source": "retry",
            },
        )
        sent += 1
    return sent


async def automations(ctx: Ctx) -> int:
    return await run_due(ctx)


async def read_fields(ctx: Ctx) -> int:
    return await read_waiting(ctx)


async def earlier_applicants(ctx: Ctx) -> int:
    return await look_for_open_jobs(ctx)


TENANT_JOBS: dict[str, JobFn] = {
    "automations": automations,
    "read_fields": read_fields,
    "earlier_applicants": earlier_applicants,
    "silent_candidates": silent_candidates,
    "scheduled_rejections": scheduled_rejections,
    "sla_marks": sla_marks,
    "interview_reminders": interview_reminders,
    "scheduling_link_followups": scheduling_link_followups,
    "scorecard_reminders": scorecard_reminders,
    "offer_expiry": offer_expiry,
    "still_reviewing": still_reviewing,
    "review_request_reminders": review_request_reminders,
    "guided_reminders": guided_reminders,
    "reparse_failed": reparse_failed,
    "scheduled_careers": scheduled_careers,
    "expire_drafts": expire_drafts,
    "process_dsr": process_dsr,
    "retention": retention,
    "purge": purge,
}

FAST = ("scheduled_rejections", "scheduled_careers", "process_dsr")
REGULAR = (
    "automations",
    "silent_candidates",
    "sla_marks",
    "interview_reminders",
    "scheduling_link_followups",
    "scorecard_reminders",
    "offer_expiry",
    "review_request_reminders",
    "guided_reminders",
    "expire_drafts",
    "reparse_failed",
)

WITH_MODEL = ("job_drafts", "posting_texts", "read_fields", "earlier_applicants")


async def run_named(
    name: str,
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    now: datetime | None = None,
) -> int:
    moment = now or datetime.now(UTC)
    if name == "dispatch_messages":
        return await messaging.dispatch_due(sessionmaker, platform, now=moment)
    if name == "job_drafts":
        return await drafting.write_waiting(sessionmaker, platform, moment)
    if name == "posting_texts":
        return await publishing.write_waiting_texts(sessionmaker, platform, moment)
    if name == "purge_idempotency":
        async with system_session(sessionmaker) as session:
            res = await session.execute(
                text(
                    "DELETE FROM kadr_api.idempotency_keys WHERE created_at < now() - interval '24 hours'"
                )
            )
            return int(getattr(res, "rowcount", 0) or 0)
    done = await per_tenant(sessionmaker, platform, TENANT_JOBS[name], moment)
    if name == "process_dsr":
        done += await report_core_dsr(sessionmaker, platform, moment)
    return done


class Scheduler:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        platform: PlatformClient,
        *,
        fast: float = 2.0,
        regular: float = 30.0,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._platform = platform
        self._fast = fast
        self._regular = regular
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        await asyncio.gather(
            self._loop(("dispatch_messages", *FAST), self._fast),
            self._loop(REGULAR, self._regular),
            self._loop(WITH_MODEL[:2], self._fast),
            self._loop(WITH_MODEL[2:], self._regular),
        )

    async def _loop(self, names: tuple[str, ...], pause: float) -> None:
        while not self._stop.is_set():
            for name in names:
                await self._safe(name)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=pause)

    async def _safe(self, name: str) -> Any:
        try:
            return await run_named(name, self._sessionmaker, self._platform)
        except Exception:
            log.exception("scheduler.job_failed", job=name)
            return 0
