from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action
from kadr_api.models import (
    Activity,
    Application,
    Approval,
    Candidate,
    CandidateMessage,
    Interview,
    Job,
    JobPosting,
    Offer,
    ReviewRequest,
    SchedulingLink,
    Scorecard,
    Stage,
)
from kadr_api.services import authz
from kadr_api.services.applications import display_name, is_anonymous
from kadr_api.services.org import user_settings
from kadr_api.services.silence import ACTIVITY as SILENT

MOST = 4
HIDDEN = "advice_hidden"
HIDDEN_KEPT = 300
OFFER_SOON = timedelta(hours=72)
INVITATION_AGE = timedelta(days=2)
DECISION_AGE = timedelta(days=1)
QUIET_AD = timedelta(days=7)
LOOK_BACK = timedelta(days=30)


@dataclass
class Step:
    kind: str
    ref: str
    href: str
    job: dict[str, str | None]
    person: str | None = None
    count: int | None = None
    date: datetime | None = None
    interview_id: str | None = None
    order: int = field(default=9, repr=False)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.ref}"


class _Advice:
    def __init__(self, ctx: Ctx, job_id: str | None, application_id: str | None) -> None:
        self.ctx = ctx
        self.job_id = job_id
        self.application_id = application_id
        self.jobs: dict[str, Job] = {}
        self.steps: list[Step] = []

    def add(self, kind: str, ref: str, href: str, job: Job, order: int, **more: Any) -> None:
        names = {"title": job.title, "title_en": job.title_en}
        self.steps.append(Step(kind, ref, href, names, order=order, **more))

    async def load_jobs(self) -> None:
        visible = await authz.visible_job_ids(self.ctx)
        stmt = select(Job).where(Job.status.in_(("open", "paused")))
        if visible is not None:
            stmt = stmt.where(Job.id.in_(visible or {"-"}))
        if self.job_id:
            stmt = stmt.where(Job.id == self.job_id)
        self.jobs = {j.id: j for j in (await self.ctx.session.scalars(stmt)).all()}

    async def may(self, job: Job, action: Action, app: Application | None = None) -> bool:
        return (await authz.access_to_job(self.ctx, job, app)).allows(action)

    async def person(self, app: Application) -> str:
        hidden = await is_anonymous(self.ctx, app)
        candidate = None if hidden else await self.ctx.session.get(Candidate, app.candidate_id)
        return display_name(app, candidate, hidden, self.ctx.locale)

    async def application(self, application_id: str) -> tuple[Application, Job] | None:
        app = await self.ctx.session.get(Application, application_id)
        job = self.jobs.get(app.job_id) if app else None
        if app is None or job is None or app.status != "active":
            return None
        return app, job

    def about(self, stmt: Any, column: Any) -> Any:
        return stmt.where(column == self.application_id) if self.application_id else stmt

    async def my_scorecards(self, interviews: list[Interview]) -> None:
        me = self.ctx.principal.sub
        done = set(
            await self.ctx.session.scalars(
                select(Scorecard.interview_id).where(Scorecard.interviewer_id == me)
            )
        )
        for row in interviews:
            if row.status not in ("scheduled", "completed") or not row.ends_at:
                continue
            if me not in row.interviewers or row.ends_at > self.ctx.now or row.id in done:
                continue
            found = await self.application(row.application_id)
            if found is None:
                continue
            app, job = found
            self.add(
                "scorecard",
                row.id,
                f"/interviews/{row.id}/scorecard",
                job,
                1,
                person=await self.person(app),
                date=row.ends_at,
            )

    async def my_approvals(self) -> None:
        rows = (
            await self.ctx.session.scalars(
                select(Approval).where(Approval.status == "pending").order_by(Approval.created_at)
            )
        ).all()
        for row in rows:
            if self.ctx.principal.sub not in row.approver_ids:
                continue
            offer = (
                await self.ctx.session.get(Offer, row.subject_id)
                if row.subject_type == "offer"
                else None
            )
            job = await self.ctx.session.get(Job, offer.job_id if offer else row.subject_id)
            if job is None or (self.job_id and job.id != self.job_id):
                continue
            if self.application_id and (
                offer is None or offer.application_id != self.application_id
            ):
                continue
            self.add(
                "approve_offer" if offer else "approve_job",
                row.id,
                f"/approvals?focus={row.id}",
                job,
                0,
                date=row.created_at,
            )

    async def review_requests(self) -> None:
        stmt = select(ReviewRequest).where(
            ReviewRequest.reviewer_id == self.ctx.principal.sub, ReviewRequest.status != "resolved"
        )
        rows = await self.ctx.session.scalars(self.about(stmt, ReviewRequest.application_id))
        for row in rows.all():
            app = await self.ctx.session.get(Application, row.application_id)
            job = self.jobs.get(app.job_id) if app else None
            if app is None or job is None:
                continue
            self.add(
                "human_review",
                row.id,
                f"/applications/{app.id}",
                job,
                0,
                person=await self.person(app),
                date=row.due_at,
            )

    async def ending_offers(self) -> None:
        stmt = select(Offer).where(
            Offer.status == "sent",
            Offer.expires_at > self.ctx.now,
            Offer.expires_at <= self.ctx.now + OFFER_SOON,
        )
        for offer in (await self.ctx.session.scalars(self.about(stmt, Offer.application_id))).all():
            found = await self.application(offer.application_id)
            if found is None or not await self.may(found[1], Action.OFFER_MANAGE):
                continue
            self.add(
                "offer_ending",
                offer.id,
                f"/offers/{offer.id}",
                found[1],
                2,
                person=await self.person(found[0]),
                date=offer.expires_at,
            )

    async def interviews_and_decisions(self, interviews: list[Interview]) -> None:
        by_app: dict[str, list[Interview]] = {}
        for row in interviews:
            by_app.setdefault(row.application_id, []).append(row)
        for app_id, rows in by_app.items():
            found = await self.application(app_id)
            if found is None or not await self.may(found[1], Action.APPLICATION_MOVE):
                continue
            app, job = found
            proposed = [r for r in rows if r.status == "proposed"]
            for row in proposed:
                if row.updated_at > self.ctx.now - INVITATION_AGE:
                    continue
                link = await self.ctx.session.scalar(
                    select(SchedulingLink)
                    .where(SchedulingLink.interview_id == row.id)
                    .order_by(SchedulingLink.created_at.desc())
                    .limit(1)
                )
                open_link = link is not None and link.expires_at > self.ctx.now
                writes = await self.may(job, Action.MESSAGE_SEND)
                self.add(
                    "invitation_unanswered" if open_link else "invitation_expired",
                    row.id,
                    f"/applications/{app.id}",
                    job,
                    3,
                    person=await self.person(app),
                    date=row.updated_at,
                    interview_id=row.id if open_link and writes else None,
                )
            held = [r for r in rows if r.status in ("scheduled", "completed") and r.ends_at]
            ends = [r.ends_at for r in held if r.ends_at]
            if proposed or not ends or max(ends) > self.ctx.now - DECISION_AGE:
                continue
            last = max(ends)
            if app.stage_entered_at > last or not await self.cards_complete(held):
                continue
            self.add(
                "decide",
                f"{app.id}:{last:%Y%m%d%H%M}",
                f"/applications/{app.id}/debrief",
                job,
                2,
                person=await self.person(app),
                date=last,
            )

    async def cards_complete(self, held: list[Interview]) -> bool:
        cards = {
            (str(i), str(p))
            for i, p in await self.ctx.session.execute(
                select(Scorecard.interview_id, Scorecard.interviewer_id).where(
                    Scorecard.interview_id.in_([r.id for r in held])
                )
            )
        }
        return all((r.id, p) in cards for r in held for p in r.interviewers)

    async def silent_people(self) -> None:
        answered = (
            select(func.max(CandidateMessage.created_at))
            .where(
                CandidateMessage.application_id == Activity.application_id,
                CandidateMessage.direction == "in",
            )
            .scalar_subquery()
        )
        stmt = (
            select(Activity, answered)
            .where(Activity.kind == SILENT, Activity.at > self.ctx.now - LOOK_BACK)
            .order_by(Activity.at.desc())
            .limit(50)
        )
        covered = {s.href for s in self.steps}
        for activity, heard in await self.ctx.session.execute(
            self.about(stmt, Activity.application_id)
        ):
            if heard and heard > activity.at:
                continue
            found = await self.application(str(activity.application_id))
            if found is None or not await self.may(found[1], Action.MESSAGE_SEND):
                continue
            app, job = found
            href = f"/applications/{app.id}"
            if href in covered or app.stage_entered_at > activity.at:
                continue
            covered.add(href)
            since = activity.meta.get("since")
            self.add(
                "candidate_silent",
                activity.id,
                href,
                job,
                5,
                person=await self.person(app),
                date=datetime.fromisoformat(since) if since else activity.at,
            )

    async def job_steps(self) -> None:
        for job in self.jobs.values():
            if await self.may(job, Action.APPLICATION_MOVE):
                await self.backlog(job)
            if not await self.may(job, Action.JOB_MANAGE) or job.status != "open":
                continue
            applied = await self.ctx.session.scalar(
                select(func.count()).select_from(Application).where(Application.job_id == job.id)
            )
            if applied and not job.criteria_confirmed_by:
                self.add(
                    "criteria_unconfirmed",
                    f"{job.id}:{job.criteria_version}",
                    f"/jobs/{job.id}/edit",
                    job,
                    6,
                    count=int(applied),
                )
            if applied or not job.published_at or job.published_at > self.ctx.now - QUIET_AD:
                continue
            live = await self.ctx.session.scalar(
                select(func.count())
                .select_from(JobPosting)
                .where(JobPosting.job_id == job.id, JobPosting.status == "published")
            )
            self.add(
                "no_applicants",
                job.id,
                f"/jobs/{job.id}/publish",
                job,
                6,
                count=int(live or 0),
                date=job.published_at,
            )

    async def backlog(self, job: Job) -> None:
        waiting = (
            select(Application)
            .join(Stage, Stage.id == Application.stage_id)
            .where(
                Application.job_id == job.id,
                Application.needs_review.is_(True),
                Application.status == "active",
                Stage.category.in_(("applied", "screen")),
            )
        )
        count = await self.ctx.session.scalar(select(func.count()).select_from(waiting.subquery()))
        if not count:
            return
        oldest = await self.ctx.session.scalar(waiting.order_by(Application.applied_at).limit(1))
        if oldest is None:
            return
        self.add(
            "review_waiting",
            oldest.id,
            f"/jobs/{job.id}/review",
            job,
            4,
            count=int(count),
            date=oldest.applied_at,
        )

    async def collect(self) -> list[Step]:
        await self.load_jobs()
        stmt = select(Interview).where(Interview.job_id.in_(list(self.jobs) or ["-"]))
        interviews = list(
            (await self.ctx.session.scalars(self.about(stmt, Interview.application_id))).all()
        )
        await self.my_approvals()
        await self.review_requests()
        await self.my_scorecards(interviews)
        await self.ending_offers()
        await self.interviews_and_decisions(interviews)
        await self.silent_people()
        if not self.application_id:
            await self.job_steps()
        return sorted(self.steps, key=lambda s: (s.order, s.date or self.ctx.now))


async def next_steps(
    ctx: Ctx, *, job_id: str | None = None, application_id: str | None = None
) -> dict[str, Any]:
    if application_id:
        _, job, _ = await authz.load_application(ctx, application_id)
        job_id = job.id
    elif job_id:
        await authz.load_job(ctx, job_id)
    hidden = set((await user_settings(ctx)).data.get(HIDDEN) or [])
    steps = [s for s in await _Advice(ctx, job_id, application_id).collect() if s.key not in hidden]
    items = [
        {"key": s.key, **{k: v for k, v in asdict(s).items() if k not in ("ref", "order")}}
        for s in steps[:MOST]
    ]
    return {"items": items, "more": max(len(steps) - MOST, 0)}


async def hide(ctx: Ctx, key: str) -> None:
    row = await user_settings(ctx, for_update=True)
    kept = [k for k in (row.data.get(HIDDEN) or []) if k != key]
    row.data = {**row.data, HIDDEN: [*kept, key][-HIDDEN_KEPT:]}
