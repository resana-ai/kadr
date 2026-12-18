import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action
from kadr_api.domain.review import (
    ScorecardAttribute,
    ScorecardError,
    validate_scorecard,
    vote_tally,
)
from kadr_api.domain.scheduling import NoAvailableSlotsError, propose_slots
from kadr_api.errors import ProblemError, conflict, forbidden, not_found
from kadr_api.models import (
    Application,
    Candidate,
    Interview,
    Job,
    Location,
    Note,
    SchedulingLink,
    Scorecard,
    Stage,
    VoteRow,
)
from kadr_api.services import authz, panel
from kadr_api.services.collab import scorecard_visibility
from kadr_api.services.messaging import calendar, message_candidate, tell_applicant
from kadr_api.services.messaging import hours as messaging_hours
from kadr_api.services.org import members_by_id, settings_dict
from kadr_api.settings import get_settings
from kadr_common.ids import new_id, short_code
from kadr_common.jalali import format_datetime
from kadr_common.platform import PlatformError
from kadr_common.text import first_name

log = structlog.get_logger(__name__)

KINDS = ("phone_screen", "technical", "onsite", "panel", "final", "other")
MAX_CANDIDATE_RESCHEDULES = 2
RESCHEDULE_CUTOFF = timedelta(hours=4)
REMIND_AGAIN = timedelta(hours=24)
SCORECARD_EDIT_WINDOW = timedelta(hours=24)


def video_link(base: str) -> str:
    return f"{base.rstrip('/')}/Kadr-{short_code(14)}"


async def busy_map(
    ctx: Ctx,
    interviewer_ids: list[str],
    start: datetime,
    end: datetime,
    *,
    exclude: str | None = None,
) -> dict[str, list[tuple[datetime, datetime]]]:
    busy: dict[str, list[tuple[datetime, datetime]]] = {i: [] for i in interviewer_ids}
    try:
        external = await ctx.platform.free_busy(
            ctx.tenant, user_ids=interviewer_ids, start=start, end=end
        )
        for user_id, slots in external.items():
            busy.setdefault(user_id, []).extend((s.start, s.end) for s in slots)
    except PlatformError:
        log.info("availability.calendar_unavailable")
    rows = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.status == "scheduled",
                Interview.starts_at >= start - timedelta(hours=4),
                Interview.starts_at <= end,
            )
        )
    ).all()
    for row in rows:
        if row.id == exclude or row.starts_at is None or row.ends_at is None:
            continue
        for person in row.interviewers:
            if person in busy:
                busy[person].append((row.starts_at, row.ends_at))
    return busy


async def availability(
    ctx: Ctx,
    *,
    interviewer_ids: list[str],
    duration_min: int,
    start: datetime | None,
    end: datetime | None,
    count: int = 5,
) -> list[dict[str, Any]]:
    cal = await calendar(ctx)
    window_start = start or cal.first_business_minute_after(ctx.now + timedelta(hours=2))
    window_end = end or window_start + timedelta(days=7)
    busy = await busy_map(ctx, interviewer_ids, window_start, window_end)
    try:
        slots = propose_slots(
            cal,
            busy=busy,
            interviewers=interviewer_ids,
            duration=timedelta(minutes=duration_min),
            window_start=window_start,
            window_end=window_end,
            count=count,
            not_before=ctx.now + timedelta(hours=2),
        )
    except NoAvailableSlotsError as exc:
        raise ProblemError(
            409,
            "no-available-slots",
            "widen the window or add interviewers",
            suggestion={"to": (window_end + timedelta(days=7)).isoformat()},
        ) from exc
    holidays = cal.holidays
    return [
        {
            "start": s.start,
            "end": s.end,
            "label": format_datetime(s.start, ctx.locale),
            "near_holiday": (s.start.date() + timedelta(days=1)) in holidays,
        }
        for s in slots
    ]


async def create_interview(
    ctx: Ctx,
    app: Application,
    job: Job,
    *,
    kind: str,
    interviewer_ids: list[str],
    duration_min: int = 60,
    window_from: datetime | None = None,
    window_to: datetime | None = None,
    slots_count: int = 3,
    location_id: str | None = None,
    meeting_url: str | None = None,
    manual_slots: list[dict[str, datetime]] | None = None,
    over_limit: bool = False,
) -> tuple[Interview, SchedulingLink]:
    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    if kind not in KINDS:
        raise ProblemError(422, "validation-error", "unknown interview kind")
    if not 15 <= duration_min <= 180:
        raise ProblemError(422, "validation-error", "duration must be between 15 and 180 minutes")
    if app.status != "active":
        raise ProblemError(
            409, "invalid-stage-transition", "only active applications can be interviewed"
        )
    if app.referrer_user_id and app.referrer_user_id in interviewer_ids:
        raise ProblemError(
            422, "validation-error", "the referrer of this candidate cannot interview them"
        )
    members = await members_by_id(ctx)
    for person in interviewer_ids:
        if person not in members:
            raise ProblemError(422, "validation-error", f"{person} is not a member")
    if not over_limit:
        await panel.ensure_room_for(ctx, interviewer_ids, window_from)
    if manual_slots:
        if any(s["end"] <= s["start"] or s["start"] <= ctx.now for s in manual_slots):
            raise ProblemError(
                422, "validation-error", "slots must be in the future and end after they start"
            )
        slots = [
            {"id": new_id("slot"), "start": s["start"].isoformat(), "end": s["end"].isoformat()}
            for s in manual_slots
        ]
    else:
        proposed = await availability(
            ctx,
            interviewer_ids=interviewer_ids,
            duration_min=duration_min,
            start=window_from,
            end=window_to,
            count=slots_count,
        )
        slots = [
            {"id": new_id("slot"), "start": s["start"].isoformat(), "end": s["end"].isoformat()}
            for s in proposed
        ]
    settings = await settings_dict(ctx)
    if (
        not meeting_url
        and not location_id
        and kind != "phone_screen"
        and settings.get("auto_video_links", True)
    ):
        meeting_url = video_link(
            str(settings.get("video_meeting_base") or get_settings().video_meeting_base)
        )
    interview = Interview(
        id=new_id("int"),
        tenant_id=ctx.tenant,
        application_id=app.id,
        job_id=job.id,
        stage_id=app.stage_id,
        kind=kind,
        duration_min=duration_min,
        interviewers=interviewer_ids,
        location_id=location_id,
        meeting_url=meeting_url,
        status="proposed",
        created_by=ctx.principal.agent_id or ctx.principal.sub,
        calendar_event_ids=[],
        reminders_sent=[],
    )
    hours = int(settings.get("scheduling_link_hours", 72))
    link = SchedulingLink(
        id=new_id("slot"),
        tenant_id=ctx.tenant,
        interview_id=interview.id,
        slots=slots,
        expires_at=ctx.now + timedelta(hours=hours),
    )
    ctx.session.add_all([interview, link])
    await message_candidate(
        ctx,
        app,
        "invite",
        channels=("sms", "email"),
        extra={"link": {"deadline": messaging_hours(hours)}},
        portal_path="/schedule",
        require_contact=True,
    )
    ctx.notify(
        interviewer_ids,
        "interview_assigned",
        notice("interview_assigned", job=job_name(job)),
        link=f"/interviews/{interview.id}",
        interview={"id": interview.id, "version": interview.version or 1},
    )
    ctx.activity(
        "interview.proposed",
        application_id=app.id,
        job_id=job.id,
        ref=interview.id,
        meta={"kind": kind, "slots": len(slots)},
    )
    return interview, link


async def get_interview(ctx: Ctx, interview_id: str) -> tuple[Interview, Application, Job]:
    interview = await ctx.session.get(Interview, interview_id)
    if interview is None or interview.tenant_id != ctx.tenant:
        raise not_found("interview")
    app = await ctx.session.get(Application, interview.application_id)
    job = await ctx.session.get(Job, interview.job_id)
    if not (app is not None and job is not None):
        raise RuntimeError("invariant violated")
    if ctx.principal.sub not in interview.interviewers:
        await authz.ensure_job(ctx, job, Action.JOB_VIEW, app)
    return interview, app, job


async def book(
    ctx: Ctx, interview: Interview, link: SchedulingLink, slot_id: str, *, by_candidate: bool = True
) -> Interview:
    if ctx.now > link.expires_at:
        raise ProblemError(410, "portal-link-expired", "the scheduling link has expired")
    slot = next((s for s in link.slots if s["id"] == slot_id), None)
    if slot is None:
        raise not_found("slot")
    start, end = datetime.fromisoformat(slot["start"]), datetime.fromisoformat(slot["end"])
    busy = await busy_map(
        ctx,
        interview.interviewers,
        start - timedelta(hours=1),
        end + timedelta(hours=1),
        exclude=interview.id,
    )
    gap = timedelta(minutes=15)
    for person, spans in busy.items():
        if any(not (end + gap <= b0 or start >= b1 + gap) for b0, b1 in spans):
            link.slots = [s for s in link.slots if s["id"] != slot_id]
            raise ProblemError(
                409, "no-available-slots", "this time was just taken; choose another", person=person
            )
    rescheduled = interview.status == "scheduled" or interview.reschedule_count > 0
    interview.starts_at, interview.ends_at = start, end
    interview.status = "scheduled"
    link.chosen_slot_id = slot_id
    app = await ctx.session.get(Application, interview.application_id)
    job = await ctx.session.get(Job, interview.job_id)
    candidate = await ctx.session.get(Candidate, app.candidate_id) if app else None
    if not (app is not None and job is not None):
        raise RuntimeError("invariant violated")
    who = first_name(candidate.name) if candidate else ""
    title = f"Interview — {who} — {job.title_en or job.title}"
    try:
        res = await ctx.platform.create_calendar_event(
            ctx.tenant,
            {
                "title": title,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "attendee_user_ids": interview.interviewers,
                "location": interview.meeting_url or "",
                "description": f"{ctx.settings.public_base_url}/interviews/{interview.id}",
            },
            idempotency_key=f"{interview.id}:{slot_id}",
        )
        if res.get("event_id"):
            interview.calendar_event_ids = [*interview.calendar_event_ids, str(res["event_id"])]
    except PlatformError:
        log.info("calendar.event_skipped", interview_id=interview.id)
    interview.bump()
    actor = {"type": "candidate", "id": app.candidate_id} if by_candidate else None
    ctx.activity(
        "interview.scheduled",
        application_id=app.id,
        job_id=job.id,
        ref=interview.id,
        meta={"starts_at": start.isoformat()},
        actor=actor,
    )
    ctx.notify(
        [*interview.interviewers, app.owner_id or job.owner_id],
        "interview_scheduled",
        notice(
            "interview_scheduled",
            job=job_name(job),
            when={"en": format_datetime(start, "en"), "fa": format_datetime(start, "fa")},
        ),
        link=f"/interviews/{interview.id}",
        interview={"id": interview.id, "version": interview.version or 1},
    )
    await tell_applicant(
        ctx,
        app,
        job,
        "applicant_interview_moved" if rescheduled else "applicant_interview",
        "",
        interview={"id": interview.id, "version": interview.version},
        when={"en": format_datetime(start, "en"), "fa": format_datetime(start, "fa")},
    )
    ctx.emit(
        "kadr.interview.scheduled",
        {
            "interview_id": interview.id,
            "application_id": app.id,
            "job_id": job.id,
            "resana_application_id": app.resana_application_id,
            "kind": interview.kind,
            "starts_at": start.isoformat(),
            "status": "rescheduled" if rescheduled else "scheduled",
        },
    )
    return interview


async def candidate_reschedule(ctx: Ctx, interview: Interview) -> SchedulingLink:
    if interview.status not in ("scheduled", "proposed"):
        raise conflict("this interview cannot be rescheduled")
    if interview.reschedule_count >= MAX_CANDIDATE_RESCHEDULES:
        raise conflict("an interview can be rescheduled at most twice")
    if interview.starts_at and interview.starts_at - ctx.now < RESCHEDULE_CUTOFF:
        raise conflict("rescheduling closes 4 hours before the meeting")
    old_start = interview.starts_at
    proposed = await availability(
        ctx,
        interviewer_ids=interview.interviewers,
        duration_min=interview.duration_min,
        start=None,
        end=None,
        count=3,
    )
    link = SchedulingLink(
        id=new_id("slot"),
        tenant_id=ctx.tenant,
        interview_id=interview.id,
        slots=[
            {"id": new_id("slot"), "start": s["start"].isoformat(), "end": s["end"].isoformat()}
            for s in proposed
            if s["start"] != old_start
        ],
        expires_at=ctx.now + timedelta(hours=72),
    )
    ctx.session.add(link)
    interview.reschedule_count += 1
    interview.status = "proposed"
    interview.starts_at = None
    interview.ends_at = None
    interview.bump()
    ctx.activity(
        "interview.reschedule_requested",
        application_id=interview.application_id,
        job_id=interview.job_id,
        ref=interview.id,
        actor={"type": "candidate", "id": interview.application_id},
    )
    app = await ctx.session.get(Application, interview.application_id)
    job = await ctx.session.get(Job, interview.job_id)
    if app is None or job is None:
        raise RuntimeError("invariant violated")
    if old_start is not None:
        await tell_applicant(
            ctx,
            app,
            job,
            "applicant_interview_pending",
            "/schedule",
            interview={"id": interview.id, "version": interview.version},
        )
    ctx.notify(
        [*interview.interviewers, app.owner_id or job.owner_id],
        "interview_rescheduled",
        notice("interview_rescheduled", job=job_name(job)),
        link=f"/interviews/{interview.id}",
        interview={"id": interview.id, "version": interview.version or 1},
    )
    return link


async def remind(ctx: Ctx, interview: Interview, app: Application) -> SchedulingLink:
    link = await ctx.session.scalar(
        select(SchedulingLink)
        .where(SchedulingLink.interview_id == interview.id)
        .order_by(SchedulingLink.created_at.desc())
        .limit(1)
    )
    if interview.status != "proposed" or app.status != "active":
        raise conflict("this interview is not waiting for the candidate's choice")
    if link is None or link.expires_at <= ctx.now:
        raise conflict("the invitation has ended; propose new times")
    if link.reminded_at is not None and ctx.now - link.reminded_at < REMIND_AGAIN:
        raise conflict("the candidate was reminded within the last 24 hours")
    left = max(int((link.expires_at - ctx.now).total_seconds() // 3600), 1)
    sent = await message_candidate(
        ctx,
        app,
        "invite",
        channels=("sms", "email"),
        extra={"link": {"deadline": messaging_hours(left)}},
        portal_path="/schedule",
        require_contact=True,
    )
    if not sent:
        raise conflict("there is no phone or email to remind this candidate on")
    link.reminded_at = ctx.now
    interview.bump()
    ctx.activity(
        "interview.reminded", application_id=app.id, job_id=interview.job_id, ref=interview.id
    )
    return link


async def cancel(
    ctx: Ctx, interview: Interview, *, by_candidate: bool, reason: str | None = None
) -> Interview:
    if interview.status in ("cancelled", "completed"):
        raise conflict("interview already closed")
    if by_candidate and interview.starts_at and interview.starts_at - ctx.now < RESCHEDULE_CUTOFF:
        raise conflict("cancelling closes 4 hours before the meeting")
    interview.status = "cancelled"
    interview.bump()
    app = await ctx.session.get(Application, interview.application_id)
    job = await ctx.session.get(Job, interview.job_id)
    if not (app is not None and job is not None):
        raise RuntimeError("invariant violated")
    if not by_candidate:
        await message_candidate(
            ctx,
            app,
            "custom",
            channels=("email",),
            subject={
                "en": "Interview cancelled — {{job.title}}",
                "fa": "لغو مصاحبه — {{job.title}}",
            },
            body={
                "en": "Hi {{candidate.first_name}}, your interview for {{job.title}} was cancelled. We'll be in touch soon to arrange a new time.",
                "fa": "{{candidate.first_name}} عزیز، مصاحبه‌ی «{{job.title}}» لغو شد. به‌زودی با شما تماس می‌گیریم.",
            },
        )
    await tell_applicant(
        ctx,
        app,
        job,
        "applicant_interview_cancelled",
        None,
        interview={"id": interview.id, "version": interview.version},
    )
    ctx.activity(
        "interview.cancelled",
        application_id=app.id,
        job_id=job.id,
        ref=interview.id,
        meta={"by_candidate": by_candidate, "reason": reason},
    )
    ctx.notify(
        [*interview.interviewers, app.owner_id or job.owner_id],
        "interview_cancelled",
        notice("interview_cancelled", job=job_name(job)),
        link=None,
        interview={"id": interview.id, "version": interview.version or 1},
    )
    ctx.emit(
        "kadr.interview.scheduled",
        {
            "interview_id": interview.id,
            "application_id": app.id,
            "job_id": job.id,
            "resana_application_id": app.resana_application_id,
            "kind": interview.kind,
            "starts_at": interview.starts_at.isoformat() if interview.starts_at else None,
            "status": "cancelled",
        },
    )
    return interview


async def no_show(ctx: Ctx, interview: Interview) -> Interview:
    if interview.status != "scheduled" or not interview.starts_at or interview.starts_at > ctx.now:
        raise conflict("only a scheduled interview that has started can be marked as a no-show")
    if ctx.principal.sub not in interview.interviewers:
        app = await ctx.session.get(Application, interview.application_id)
        job = await ctx.session.get(Job, interview.job_id)
        if not (app is not None and job is not None):
            raise RuntimeError("invariant violated")
        await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    interview.status = "no_show"
    interview.bump()
    ctx.activity(
        "interview.no_show",
        application_id=interview.application_id,
        job_id=interview.job_id,
        ref=interview.id,
    )
    return interview


async def submit_scorecard(
    ctx: Ctx,
    interview: Interview,
    *,
    attributes: list[dict[str, Any]],
    recommendation: str,
    notes: str | None,
) -> Scorecard:
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human", "scorecards are written by the interviewer")
    if ctx.principal.sub not in interview.interviewers:
        raise forbidden("only an interviewer of this meeting can submit a scorecard")
    try:
        validate_scorecard(
            [
                ScorecardAttribute(a["name"], int(a["rating"]), str(a.get("evidence", "")))
                for a in attributes
            ],
            recommendation,
        )
    except ScorecardError as exc:
        raise ProblemError(422, "validation-error", str(exc)) from exc
    existing = await ctx.session.scalar(
        select(Scorecard).where(
            Scorecard.interview_id == interview.id, Scorecard.interviewer_id == ctx.principal.sub
        )
    )
    if existing is not None:
        raise conflict("you already submitted a scorecard; edit it instead")
    card = Scorecard(
        id=new_id("sc"),
        tenant_id=ctx.tenant,
        interview_id=interview.id,
        application_id=interview.application_id,
        interviewer_id=ctx.principal.sub,
        attributes=attributes,
        recommendation=recommendation,
        notes=notes,
        submitted_at=ctx.now,
        history=[],
    )
    ctx.session.add(card)
    if interview.status == "scheduled" and interview.ends_at and interview.ends_at <= ctx.now:
        interview.status = "completed"
    ctx.activity(
        "scorecard.submitted",
        application_id=interview.application_id,
        job_id=interview.job_id,
        ref=card.id,
    )
    ctx.push_live(
        "scorecard.submitted", job_id=interview.job_id, application_id=interview.application_id
    )
    return card


async def edit_scorecard(
    ctx: Ctx,
    scorecard_id: str,
    *,
    attributes: list[dict[str, Any]],
    recommendation: str,
    notes: str | None,
) -> Scorecard:
    card = await ctx.session.get(Scorecard, scorecard_id)
    if card is None:
        raise not_found("scorecard")
    if card.interviewer_id != ctx.principal.sub:
        raise forbidden("only the author can edit a scorecard")
    if ctx.now - card.submitted_at > SCORECARD_EDIT_WINDOW:
        raise conflict("scorecards can be edited within 24 hours of submission")
    try:
        validate_scorecard(
            [
                ScorecardAttribute(a["name"], int(a["rating"]), str(a.get("evidence", "")))
                for a in attributes
            ],
            recommendation,
        )
    except ScorecardError as exc:
        raise ProblemError(422, "validation-error", str(exc)) from exc
    card.history = [
        *card.history,
        {
            "attributes": card.attributes,
            "recommendation": card.recommendation,
            "at": ctx.now.isoformat(),
        },
    ]
    card.attributes, card.recommendation, card.notes = attributes, recommendation, notes
    return card


async def scorecards(ctx: Ctx, interview: Interview) -> dict[str, Any]:
    visible = await scorecard_visibility(ctx, interview)
    rows = (
        await ctx.session.scalars(select(Scorecard).where(Scorecard.interview_id == interview.id))
    ).all()
    members = await members_by_id(ctx)
    mine = next((r for r in rows if r.interviewer_id == ctx.principal.sub), None)
    items = rows if visible else ([mine] if mine else [])
    return {
        "hidden": not visible,
        "submitted": len(rows),
        "expected": len(interview.interviewers),
        "items": [
            {
                "id": r.id,
                "interviewer_id": r.interviewer_id,
                "interviewer": members[r.interviewer_id].name
                if r.interviewer_id in members
                else r.interviewer_id,
                "attributes": r.attributes,
                "recommendation": r.recommendation,
                "notes": r.notes,
                "submitted_at": r.submitted_at,
                "editable_until": r.submitted_at + SCORECARD_EDIT_WINDOW,
            }
            for r in items
        ],
    }


async def debrief(
    ctx: Ctx, app: Application, job: Job, patience: float | None = None
) -> dict[str, Any]:
    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.application_id == app.id, Interview.status != "cancelled"
            )
        )
    ).all()
    cards = (
        await ctx.session.scalars(select(Scorecard).where(Scorecard.application_id == app.id))
    ).all()
    members = await members_by_id(ctx)
    attributes: list[str] = []
    for card in cards:
        for attr in card.attributes:
            if attr["name"] not in attributes:
                attributes.append(attr["name"])
    matrix = [
        {
            "attribute": name,
            "ratings": [
                {
                    "scorecard_id": c.id,
                    "interviewer": members[c.interviewer_id].name
                    if c.interviewer_id in members
                    else c.interviewer_id,
                    "rating": next((a["rating"] for a in c.attributes if a["name"] == name), None),
                }
                for c in cards
            ],
        }
        for name in attributes
    ]
    votes = (
        await ctx.session.scalars(select(VoteRow).where(VoteRow.application_id == app.id))
    ).all()
    notes = (
        await ctx.session.scalars(
            select(Note).where(
                Note.application_id == app.id, Note.visibility == "team", Note.deleted_at.is_(None)
            )
        )
    ).all()
    summary: dict[str, Any] = {"available": False, "sentences": []}
    if cards:
        try:
            async with asyncio.timeout(patience):
                res = await ctx.platform.ai(
                    "prompts/kadr/debrief_summary",
                    {
                        "scorecards": [
                            {
                                "id": c.id,
                                "attributes": c.attributes,
                                "recommendation": c.recommendation,
                                "notes": c.notes or "",
                            }
                            for c in cards
                        ]
                    },
                    org_id=ctx.tenant,
                    locale=ctx.locale,
                )
            valid_ids = {c.id for c in cards}
            sentences = [
                s
                for s in res.output.get("sentences", [])
                if s.get("refs") and set(s["refs"]) <= valid_ids
            ]
            summary = {
                "available": True,
                "sentences": sentences,
                "prompt_version": res.prompt_version,
            }
        except PlatformError, TimeoutError:
            summary = {"available": False, "sentences": []}
    return {
        "application_id": app.id,
        "interviews": [
            {
                "id": i.id,
                "kind": i.kind,
                "starts_at": i.starts_at,
                "status": i.status,
                "interviewers": i.interviewers,
            }
            for i in interviews
        ],
        "matrix": matrix,
        "recommendations": vote_tally([c.recommendation for c in cards]),
        "votes": [
            {
                "user_id": v.user_id,
                "name": members[v.user_id].name if v.user_id in members else v.user_id,
                "vote": v.vote,
            }
            for v in votes
        ],
        "notes": [
            {"id": n.id, "author_id": n.author_id, "body": n.body, "at": n.created_at}
            for n in notes
        ],
        "summary": summary,
        "scorecards": [
            {
                "id": c.id,
                "interviewer": members[c.interviewer_id].name
                if c.interviewer_id in members
                else c.interviewer_id,
                "recommendation": c.recommendation,
            }
            for c in cards
        ],
    }


async def list_interviews(
    ctx: Ctx,
    *,
    mine: bool,
    job_id: str | None,
    status: str | None,
    start: datetime | None,
    end: datetime | None,
) -> list[Interview]:
    stmt = select(Interview)
    if job_id:
        stmt = stmt.where(Interview.job_id == job_id)
    if status:
        stmt = stmt.where(Interview.status == status)
    if start:
        stmt = stmt.where(Interview.starts_at >= start)
    if end:
        stmt = stmt.where(Interview.starts_at <= end)
    rows = list(
        (
            await ctx.session.scalars(
                stmt.order_by(
                    Interview.starts_at.asc().nulls_last(), Interview.created_at.desc()
                ).limit(300)
            )
        ).all()
    )
    visible = await authz.visible_job_ids(ctx)
    out = []
    for row in rows:
        mine_row = ctx.principal.sub in row.interviewers
        if mine and not mine_row:
            continue
        if visible is not None and row.job_id not in visible and not mine_row:
            continue
        out.append(row)
    return out


async def interview_view(
    ctx: Ctx, interview: Interview, *, with_kit: bool = True
) -> dict[str, Any]:
    app = await ctx.session.get(Application, interview.application_id)
    job = await ctx.session.get(Job, interview.job_id)
    candidate = await ctx.session.get(Candidate, app.candidate_id) if app else None
    stage = await ctx.session.get(Stage, interview.stage_id) if interview.stage_id else None
    location = (
        await ctx.session.get(Location, interview.location_id) if interview.location_id else None
    )
    members = await members_by_id(ctx)
    link = await ctx.session.scalar(
        select(SchedulingLink)
        .where(SchedulingLink.interview_id == interview.id)
        .order_by(SchedulingLink.created_at.desc())
    )
    own = await ctx.session.scalar(
        select(Scorecard.id).where(
            Scorecard.interview_id == interview.id, Scorecard.interviewer_id == ctx.principal.sub
        )
    )
    can_manage = job is not None and (await authz.access_to_job(ctx, job, app)).allows(
        Action.APPLICATION_MOVE
    )
    return {
        "id": interview.id,
        "application_id": interview.application_id,
        "job_id": interview.job_id,
        "job_title": job.title if job else "",
        "job_title_en": job.title_en if job else None,
        "candidate_name": candidate.name if candidate else "",
        "kind": interview.kind,
        "status": interview.status,
        "starts_at": interview.starts_at,
        "ends_at": interview.ends_at,
        "duration_min": interview.duration_min,
        "interviewers": [
            {"user_id": u, "name": members[u].name if u in members else u}
            for u in interview.interviewers
        ],
        "location": {
            "id": location.id,
            "name": location.name,
            "address": location.address,
            "map_url": location.map_url,
        }
        if location
        else None,
        "meeting_url": interview.meeting_url,
        "reschedule_count": interview.reschedule_count,
        "slots": link.slots if link and interview.status == "proposed" else [],
        "link_expires_at": link.expires_at if link else None,
        "kit": stage.kit if (with_kit and stage) else None,
        "my_scorecard_id": own,
        "is_interviewer": ctx.principal.sub in interview.interviewers,
        "can_cancel": can_manage and interview.status in ("proposed", "scheduled"),
        "can_mark_no_show": interview.status == "scheduled"
        and interview.starts_at is not None
        and interview.starts_at <= ctx.now
        and (can_manage or ctx.principal.sub in interview.interviewers),
        "version": interview.version,
    }


def _ics_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def candidate_ics(interview: Interview, *, summary: str, stamp: datetime) -> str:
    if interview.starts_at is None or interview.ends_at is None:
        raise ProblemError(409, "conflict", "the interview has no time yet")
    fmt = "%Y%m%dT%H%M%SZ"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Resana//Kadr//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{interview.id}@kadr.resana.ai",
        f"DTSTAMP:{stamp.astimezone(UTC).strftime(fmt)}",
        f"DTSTART:{interview.starts_at.astimezone(UTC).strftime(fmt)}",
        f"DTEND:{interview.ends_at.astimezone(UTC).strftime(fmt)}",
        f"SUMMARY:{_ics_text(summary)}",
    ]
    if interview.meeting_url:
        lines += [f"LOCATION:{_ics_text(interview.meeting_url)}", f"URL:{interview.meeting_url}"]
    lines += ["END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(lines)
