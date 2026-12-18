from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError
from kadr_api.models import Application, HiringTeamMember, Interview, Job, Scorecard
from kadr_api.services import authz
from kadr_api.services.org import members_by_id, settings_dict

COUNTED = ("scheduled", "completed", "proposed")
CAN_INTERVIEW = frozenset(
    {Role.OWNER, Role.ADMIN, Role.RECRUITER, Role.HIRING_MANAGER, Role.INTERVIEWER}
)
MAX_SLOTS = 40


async def week_of(ctx: Ctx, moment: datetime) -> tuple[datetime, datetime]:
    zone = ZoneInfo(str((await settings_dict(ctx)).get("timezone") or "Asia/Tehran"))
    day = moment.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    start = day - timedelta(days=(day.weekday() + 2) % 7)
    return start, start + timedelta(days=7)


async def load(ctx: Ctx, people: Iterable[str], moment: datetime) -> dict[str, dict[str, int]]:
    start, end = await week_of(ctx, moment)
    out = {p: {"interviews": 0, "minutes": 0, "waiting": 0, "owed_scorecards": 0} for p in people}
    rows = (
        await ctx.session.scalars(
            select(Interview).where(
                Interview.status.in_(COUNTED),
                or_(
                    Interview.starts_at.is_(None),
                    Interview.starts_at >= min(start, ctx.now - timedelta(days=30)),
                ),
            )
        )
    ).all()
    submitted = {
        (str(interview_id), str(person))
        for interview_id, person in (
            await ctx.session.execute(
                select(Scorecard.interview_id, Scorecard.interviewer_id).where(
                    Scorecard.interview_id.in_([r.id for r in rows] or ["-"])
                )
            )
        ).all()
    }
    for row in rows:
        for person in row.interviewers:
            if person not in out:
                continue
            mine = out[person]
            if row.status == "proposed":
                mine["waiting"] += 1
            elif row.starts_at is not None and start <= row.starts_at < end:
                mine["interviews"] += 1
                mine["minutes"] += row.duration_min
            if (
                row.status != "proposed"
                and row.ends_at is not None
                and row.ends_at < ctx.now
                and (row.id, person) not in submitted
            ):
                mine["owed_scorecards"] += 1
    return out


async def weekly_limit(ctx: Ctx) -> int:
    return int((await settings_dict(ctx)).get("interviewer_weekly_limit") or 0)


async def ensure_room_for(ctx: Ctx, people: list[str], moment: datetime | None) -> None:
    limit = await weekly_limit(ctx)
    if not limit:
        return
    counts = await load(ctx, people, moment or ctx.now + timedelta(hours=2))
    full = [p for p in people if counts[p]["interviews"] + counts[p]["waiting"] >= limit]
    if full:
        members = await members_by_id(ctx)
        names = ", ".join(members[p].name for p in full if p in members)
        raise ProblemError(409, "interviewer-limit", names, people=full, limit=limit)


async def suggest(
    ctx: Ctx, app: Application, job: Job, *, duration_min: int, start: datetime, end: datetime
) -> dict[str, Any]:
    from kadr_api.services.interviews import busy_map
    from kadr_api.services.messaging import calendar

    await authz.ensure_job(ctx, job, Action.APPLICATION_MOVE, app)
    team = set(
        (
            await ctx.session.scalars(
                select(HiringTeamMember.user_id).where(HiringTeamMember.job_id == job.id)
            )
        ).all()
    )
    members = {
        k: m for k, m in (await members_by_id(ctx)).items() if m.active and m.role in CAN_INTERVIEW
    }
    counts = await load(ctx, members, start)
    busy = await busy_map(ctx, list(members), start, end)
    work = await calendar(ctx)
    limit = await weekly_limit(ctx)
    length = timedelta(minutes=duration_min)
    slots: list[tuple[datetime, datetime]] = []
    moment = work.first_business_minute_after(start)
    while moment + length <= end and len(slots) < MAX_SLOTS:
        slots.append((moment, moment + length))
        moment = work.first_business_minute_after(moment + length)
    people: list[dict[str, Any]] = []
    for user_id, member in members.items():
        taken = busy.get(user_id, [])
        free = sum(all(b <= t0 or a >= t1 for a, b in taken) for t0, t1 in slots)
        reason = None
        if user_id == app.referrer_user_id:
            reason = "referred"
        elif limit and counts[user_id]["interviews"] + counts[user_id]["waiting"] >= limit:
            reason = "at_limit"
        elif not free:
            reason = "no_free_time"
        people.append(
            {
                "user_id": user_id,
                "name": member.name,
                "role": member.role,
                "on_team": user_id in team,
                **counts[user_id],
                "free_slots": free,
                "blocked": reason,
            }
        )
    people.sort(
        key=lambda p: (
            p["blocked"] is not None,
            not p["on_team"],
            p["interviews"] + p["waiting"],
            p["owed_scorecards"],
            -p["free_slots"],
            p["name"],
        )
    )
    chosen = [p["user_id"] for p in people if p["blocked"] is None and p["on_team"]][:2]
    return {"items": people, "suggested": chosen, "weekly_limit": limit or None}
