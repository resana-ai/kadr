from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import func, or_, select

from kadr_api.context import Ctx
from kadr_api.domain import automations as rules
from kadr_api.domain import inclusive
from kadr_api.domain.lifecycle import StageCategory
from kadr_api.domain.notifications import job_name, notice, stage_name
from kadr_api.domain.permissions import Action, Role
from kadr_api.errors import ProblemError, not_found
from kadr_api.models import (
    ActionDraft,
    Activity,
    Application,
    AutomationRule,
    AutomationRun,
    Candidate,
    CustomField,
    CustomFieldValue,
    HiringTeamMember,
    Interview,
    Job,
    Member,
    Offer,
    Pipeline,
    ScreeningResult,
    Stage,
    Tag,
)
from kadr_api.services import authz
from kadr_api.services.messaging import find_template, message_candidate, preview_context
from kadr_common.ids import new_id
from kadr_common.platform import PlatformError

log = structlog.get_logger(__name__)

DRAFT_TTL = timedelta(days=7)
EVENT_WINDOW = timedelta(days=3)
MAX_CHAIN = 3
BATCH = 200
SAMPLE = 20
QUIET_SOURCES = ("import", "csv", "zip")
MOVABLE = frozenset(
    {
        StageCategory.APPLIED,
        StageCategory.SCREEN,
        StageCategory.ASSESSMENT,
        StageCategory.INTERVIEW,
    }
)
SPEC_FIELDS = tuple(rules.RuleSpec.model_fields)
PROMPT = "prompts/kadr/automation_writer"


def spec_of(row: AutomationRule) -> rules.RuleSpec:
    return rules.RuleSpec.model_validate({k: getattr(row, k) for k in SPEC_FIELDS})


def rule_view(row: AutomationRule, runs: int = 0, last: datetime | None = None) -> dict[str, Any]:
    return {
        "id": row.id,
        **{k: getattr(row, k) for k in SPEC_FIELDS},
        "created_by": row.created_by,
        "created_at": row.created_at,
        "runs": runs,
        "last_run_at": last,
    }


def _same_name(a: Stage, b: Stage) -> bool:
    return " ".join(a.name.split()).casefold() == " ".join(b.name.split()).casefold()


async def _all_stages(ctx: Ctx) -> dict[str, tuple[Stage, str | None]]:
    if "automation_stages" not in ctx.cache:
        rows = (
            await ctx.session.execute(
                select(Stage, Pipeline.job_id).join(Pipeline, Pipeline.id == Stage.pipeline_id)
            )
        ).all()
        ctx.cache["automation_stages"] = {s.id: (s, job_id) for s, job_id in rows}
    value: dict[str, tuple[Stage, str | None]] = ctx.cache["automation_stages"]
    return value


async def stage_covers(ctx: Ctx, wanted_id: str | None, stage: Stage) -> bool:
    if wanted_id == stage.id:
        return True
    found = (await _all_stages(ctx)).get(wanted_id or "")
    if found is None or found[1] is not None:
        return False
    return found[0].category == stage.category and _same_name(found[0], stage)


async def _covered_stages(ctx: Ctx, wanted_id: str | None) -> list[str]:
    return [
        stage.id
        for stage, _ in (await _all_stages(ctx)).values()
        if await stage_covers(ctx, wanted_id, stage)
    ]


async def _target_stage(ctx: Ctx, wanted_id: str, job: Job) -> Stage | None:
    for stage, _ in (await _all_stages(ctx)).values():
        if stage.pipeline_id == job.pipeline_id and await stage_covers(ctx, wanted_id, stage):
            return stage
    return None


async def ensure_manage(ctx: Ctx, job_id: str | None) -> Job | None:
    if job_id is None:
        authz.ensure_org_action(ctx, Action.SETTINGS_MANAGE)
        return None
    job, _ = await authz.load_job(ctx, job_id, Action.JOB_MANAGE)
    return job


async def checked_spec(ctx: Ctx, spec: rules.RuleSpec) -> rules.RuleSpec:
    stages = await _all_stages(ctx)
    if spec.stage_id:
        found = stages.get(spec.stage_id)
        if found is None:
            raise not_found("stage")
        if found[0].category in (StageCategory.HIRED, StageCategory.REJECTED):
            raise ProblemError(422, "validation-error", "closed stages have no automations")
        if spec.job_id is None:
            spec.job_id = found[1]
        elif found[1] not in (None, spec.job_id):
            raise ProblemError(422, "validation-error", "this stage belongs to another job")
    for action in spec.actions:
        if isinstance(action, rules.MoveToStage):
            target = stages.get(action.stage_id)
            if target is None or target[1] not in (None, spec.job_id):
                raise ProblemError(422, "validation-error", "choose a stage of this job")
            if target[0].category not in MOVABLE:
                raise ProblemError(
                    422, "validation-error", "offers, hires and rejections need a person"
                )
        if isinstance(action, rules.AssignOwner):
            member = await ctx.session.scalar(
                select(Member).where(Member.user_id == action.user_id, Member.active.is_(True))
            )
            if member is None:
                raise ProblemError(422, "validation-error", "this person is not a member")
        if isinstance(action, (rules.SendMessage, rules.InviteToSchedule)) and action.template_id:
            for channel in action.channels:
                await find_template(
                    ctx, action.template_kind, channel, template_id=action.template_id
                )
    keys = {c.field.removeprefix("custom.") for c in spec.conditions if "custom." in c.field}
    if keys:
        known = set(
            await ctx.session.scalars(select(CustomField.key).where(CustomField.key.in_(keys)))
        )
        if keys - known:
            raise ProblemError(422, "validation-error", f"unknown field {sorted(keys - known)[0]}")
    return spec


def ensure_reads_people(ctx: Ctx, application_id: str | None = None) -> None:
    if application_id is None and authz.role(ctx) == Role.INTERVIEWER:
        raise ProblemError(403, "forbidden", "interviewers see the people they meet")


async def list_rules(
    ctx: Ctx, *, stage_id: str | None = None, job_id: str | None = None, scope: str = "all"
) -> list[dict[str, Any]]:
    stmt = select(AutomationRule).order_by(AutomationRule.created_at.desc())
    if stage_id:
        stmt = stmt.where(AutomationRule.stage_id == stage_id)
    if scope == "org":
        stmt = stmt.where(AutomationRule.job_id.is_(None))
    if job_id:
        await authz.load_job(ctx, job_id)
        stmt = stmt.where(or_(AutomationRule.job_id == job_id, AutomationRule.job_id.is_(None)))
    visible = await authz.visible_job_ids(ctx)
    rows = [
        r
        for r in (await ctx.session.scalars(stmt)).all()
        if r.job_id is None or visible is None or r.job_id in visible
    ]
    stats = {
        rule_id: (count, last)
        for rule_id, count, last in (
            await ctx.session.execute(
                select(AutomationRun.rule_id, func.count(), func.max(AutomationRun.created_at))
                .where(AutomationRun.rule_id.in_([r.id for r in rows] or ["-"]))
                .group_by(AutomationRun.rule_id)
            )
        ).all()
    }
    return [rule_view(r, *stats.get(r.id, (0, None))) for r in rows]


async def get_rule(ctx: Ctx, rule_id: str, *, manage: bool = False) -> AutomationRule:
    row = await ctx.session.get(AutomationRule, rule_id)
    if row is None or row.tenant_id != ctx.tenant:
        raise not_found("rule")
    if manage:
        await ensure_manage(ctx, row.job_id)
    elif row.job_id:
        await authz.load_job(ctx, row.job_id)
    return row


async def save_rule(
    ctx: Ctx, spec: rules.RuleSpec, row: AutomationRule | None = None
) -> AutomationRule:
    spec = await checked_spec(ctx, spec)
    await ensure_manage(ctx, spec.job_id)
    created = row is None
    if row is None:
        row = AutomationRule(
            id=new_id("run"),
            tenant_id=ctx.tenant,
            created_by=ctx.principal.sub,
            active_since=ctx.now,
            created_at=ctx.now,
        )
        ctx.session.add(row)
    elif (
        (spec.enabled and not row.enabled)
        or spec.trigger != row.trigger
        or spec.after_hours != row.after_hours
        or spec.stage_id != row.stage_id
    ):
        row.active_since = ctx.now
    if not ctx.principal.is_human:
        spec.enabled = False
    for key, value in spec.model_dump().items():
        setattr(row, key, value)
    ctx.audit(
        "automation.created" if created else "automation.updated",
        row.id,
        {"trigger": row.trigger, "job_id": row.job_id, "enabled": row.enabled},
    )
    return row


async def delete_rule(ctx: Ctx, row: AutomationRule) -> None:
    ctx.audit("automation.deleted", row.id, {"trigger": row.trigger, "job_id": row.job_id})
    await ctx.session.delete(row)


async def copy_rules(ctx: Ctx, source: Job, target: Job) -> int:
    stages = [s for s, _ in (await _all_stages(ctx)).values()]
    ctx.cache.pop("automation_stages", None)
    fresh = [s for s, _ in (await _all_stages(ctx)).values() if s.pipeline_id == target.pipeline_id]
    twin = {
        old.id: new.id
        for old in stages
        if old.pipeline_id == source.pipeline_id
        for new in fresh
        if new.position == old.position
    }
    rows = (
        await ctx.session.scalars(select(AutomationRule).where(AutomationRule.job_id == source.id))
    ).all()
    for row in rows:
        data = {k: getattr(row, k) for k in SPEC_FIELDS}
        data["job_id"] = target.id
        data["stage_id"] = twin.get(row.stage_id or "", row.stage_id)
        data["actions"] = [
            {**a, "stage_id": twin.get(a["stage_id"], a["stage_id"])} if a.get("stage_id") else a
            for a in row.actions
        ]
        ctx.session.add(
            AutomationRule(
                id=new_id("run"),
                tenant_id=ctx.tenant,
                created_by=ctx.principal.sub,
                active_since=ctx.now,
                **data,
            )
        )
    return len(rows)


async def facts_for(ctx: Ctx, apps: Iterable[Application]) -> dict[str, dict[str, Any]]:
    apps = list(apps)
    ids = [a.id for a in apps]
    candidates = {
        c.id: c.city
        for c in (
            await ctx.session.scalars(
                select(Candidate).where(Candidate.id.in_({a.candidate_id for a in apps} or {"-"}))
            )
        ).all()
    }
    out: dict[str, dict[str, Any]] = {
        a.id: {
            "band": a.band,
            "knockout": bool(a.knockout_flags),
            "source": [v for v in (a.source_type, a.source_channel) if v],
            "city": candidates.get(a.candidate_id),
            "tag": list(a.tags or []),
            "locale": a.locale,
            "reviewed": a.first_reviewed_at is not None,
            "resume": a.resume_file_id is not None,
        }
        for a in apps
    }
    rows = (
        await ctx.session.execute(
            select(CustomFieldValue.application_id, CustomField.key, CustomFieldValue.value)
            .join(CustomField, CustomField.id == CustomFieldValue.field_id)
            .where(
                CustomFieldValue.application_id.in_(ids or ["-"]),
                CustomFieldValue.status == "confirmed",
            )
        )
    ).all()
    for app_id, key, value in rows:
        out[app_id][f"custom.{key}"] = value
    return out


async def _held(ctx: Ctx, row: AutomationRule) -> bool:
    if row.approval:
        return True
    return not ctx.principal.is_human and not ctx.cache.get("automation_runner")


async def _act(
    ctx: Ctx,
    row: AutomationRule,
    action: rules.RuleAction,
    app: Application,
    job: Job,
    stage: Stage,
    hold_until: datetime,
) -> dict[str, Any]:
    result: dict[str, Any] = {"rule_id": row.id, "action": action.type}
    if isinstance(action, (rules.SendMessage, rules.InviteToSchedule)):
        if await _held(ctx, row):
            draft = ActionDraft(
                id=new_id("drf"),
                tenant_id=ctx.tenant,
                kind="automation_message",
                subject_id=app.id,
                job_id=job.id,
                payload={
                    "rule_id": row.id,
                    "rule_name": row.name,
                    "action": action.model_dump(),
                    "stage_id": stage.id,
                },
                requested_by_type=ctx.principal.actor_type,
                requested_by_id=ctx.principal.agent_id or ctx.principal.sub,
                status="pending",
                expires_at=ctx.now + DRAFT_TTL,
            )
            ctx.session.add(draft)
            return {**result, "draft_id": draft.id}
        sent = await message_candidate(
            ctx,
            app,
            action.template_kind,
            channels=tuple(action.channels),
            allow_fallback=False,
            send_at=hold_until,
            template_id=action.template_id,
            body=getattr(action, "body", None),
            subject=getattr(action, "subject", None),
            hold_reason="undo_window",
        )
        if not sent:
            return {**result, "skipped": "no address or template for this channel"}
        return {**result, "messages": [m.id for m in sent]}
    if isinstance(action, rules.NotifyTeam):
        people = [app.owner_id or job.owner_id]
        if action.to == "team":
            people = list(
                (
                    await ctx.session.scalars(
                        select(HiringTeamMember.user_id).where(HiringTeamMember.job_id == job.id)
                    )
                ).all()
            )
        text = (
            notice("stage_rule", stage=stage_name(stage))
            if row.trigger == "stage_entered"
            else notice("automation", job=job_name(job))
        )
        ctx.notify(
            people,
            "stage_rule",
            text,
            action.note or row.name or "",
            link=f"/applications/{app.id}",
        )
        return {**result, "people": len(set(people))}
    if isinstance(action, rules.AddTag):
        if action.tag in (app.tags or []):
            return {**result, "skipped": "already tagged"}
        app.tags = [*(app.tags or []), action.tag]
        known = await ctx.session.scalar(select(Tag.id).where(Tag.name == action.tag))
        if known is None:
            ctx.session.add(Tag(id=new_id("tag"), tenant_id=ctx.tenant, name=action.tag))
        return {**result, "tag": action.tag}
    if isinstance(action, rules.AssignOwner):
        app.owner_id = action.user_id
        return {**result, "user_id": action.user_id}
    if isinstance(action, rules.AskReview):
        app.needs_review = True
        return result
    from kadr_api.services.applications import move

    target = await _target_stage(ctx, action.stage_id, job)
    if target is None or target.id == app.stage_id:
        return {**result, "skipped": "this job has no such stage" if target is None else "there"}
    if int(ctx.cache.get("automation_depth", 0)) >= MAX_CHAIN:
        return {**result, "skipped": "too many automatic moves in a row"}
    await move(ctx, app, job, target.id, note=row.name or None)
    return {**result, "stage_id": target.id}


async def _run(
    ctx: Ctx,
    row: AutomationRule,
    app: Application,
    job: Job,
    stage: Stage,
    key: str,
    hold_until: datetime,
    facts: dict[str, Any] | None = None,
) -> AutomationRun | None:
    done = await ctx.session.scalar(
        select(AutomationRun.id).where(AutomationRun.rule_id == row.id, AutomationRun.key == key)
    )
    if done:
        return None
    try:
        spec = spec_of(row)
    except ValidationError as exc:
        log.warning("automation.unreadable", rule_id=row.id, errors=exc.error_count())
        return None
    if facts is None:
        facts = (await facts_for(ctx, [app]))[app.id]
    ok, checks = rules.evaluate(spec.conditions, facts, spec.match)
    if not ok:
        return None
    run = AutomationRun(
        id=new_id("arn"),
        tenant_id=ctx.tenant,
        rule_id=row.id,
        key=key,
        application_id=app.id,
        job_id=job.id,
        trigger=row.trigger,
        status="done",
        checks=[c.as_dict() for c in checks],
        results=[],
        created_at=ctx.now,
    )
    results: list[dict[str, Any]] = []
    depth = int(ctx.cache.get("automation_depth", 0))
    ctx.cache["automation_depth"] = depth + 1
    try:
        async with ctx.session.begin_nested():
            results.extend(
                [
                    await _act(ctx, row, action, app, job, stage, hold_until)
                    for action in sorted(spec.actions, key=lambda a: a.type == "move_to_stage")
                ]
            )
    except ProblemError as exc:
        await ctx.session.refresh(app)
        run.status, run.error, results = "failed", (exc.detail or exc.slug)[:500], []
        log.warning("automation.failed", rule_id=row.id, slug=exc.slug)
    finally:
        ctx.cache["automation_depth"] = depth
    run.results = results
    if run.status == "done" and any(r.get("draft_id") for r in results):
        run.status = "waiting"
    elif run.status == "done" and results and all(r.get("skipped") for r in results):
        run.status = "skipped"
    ctx.session.add(run)
    ctx.activity(
        "automation.ran",
        application_id=app.id,
        job_id=job.id,
        ref=run.id,
        actor={"type": "system", "id": "kadr-automation"},
        meta={"rule_id": row.id, "name": row.name, "status": run.status},
    )
    return run


async def on_stage(
    ctx: Ctx, app: Application, job: Job, stage: Stage, *, hold_until: datetime
) -> list[dict[str, Any]]:
    rows = (
        await ctx.session.scalars(
            select(AutomationRule)
            .where(
                AutomationRule.trigger == "stage_entered",
                AutomationRule.enabled.is_(True),
                or_(AutomationRule.job_id.is_(None), AutomationRule.job_id == job.id),
            )
            .order_by(AutomationRule.created_at)
        )
    ).all()
    held: list[dict[str, Any]] = []
    for row in rows:
        if app.stage_id != stage.id:
            break
        if not await stage_covers(ctx, row.stage_id, stage):
            continue
        run = await _run(ctx, row, app, job, stage, f"{app.id}:{ctx.now.isoformat()}", hold_until)
        if run is not None:
            held.extend(r for r in run.results if r.get("draft_id"))
    return held


async def undo_runs(ctx: Ctx, app: Application, since: datetime) -> int:
    rows = (
        await ctx.session.scalars(
            select(AutomationRun).where(
                AutomationRun.application_id == app.id,
                AutomationRun.trigger == "stage_entered",
                AutomationRun.created_at >= since,
                AutomationRun.status.in_(["done", "waiting"]),
            )
        )
    ).all()
    for run in rows:
        run.status = "undone"
        for result in run.results:
            if result.get("draft_id"):
                draft = await ctx.session.get(ActionDraft, result["draft_id"])
                if draft is not None and draft.status == "pending":
                    draft.status = "discarded"
    return len(rows)


async def _due(ctx: Ctx, row: AutomationRule) -> list[tuple[str, str]]:
    since = max(row.active_since, ctx.now - EVENT_WINDOW)
    wait = timedelta(hours=row.after_hours or 0)
    stmt: Any
    if row.trigger == "application_received":
        stmt = select(Application.id, Application.applied_at).where(
            Application.created_at >= since, Application.source_type.not_in(QUIET_SOURCES)
        )
    elif row.trigger == "screening_done":
        stmt = (
            select(Application.id, ScreeningResult.updated_at)
            .join(ScreeningResult, ScreeningResult.application_id == Application.id)
            .where(ScreeningResult.current.is_(True), ScreeningResult.updated_at >= since)
        )
    elif row.trigger == "time_in_stage":
        stmt = select(Application.id, Application.stage_entered_at).where(
            Application.stage_id.in_(await _covered_stages(ctx, row.stage_id) or ["-"]),
            Application.stage_entered_at <= ctx.now - wait,
        )
        if not row.include_existing:
            stmt = stmt.where(Application.stage_entered_at >= row.active_since - wait)
    elif row.trigger == "interview_finished":
        stmt = (
            select(Application.id, Interview.ends_at)
            .join(Interview, Interview.application_id == Application.id)
            .where(
                Interview.status.in_(["scheduled", "completed"]),
                Interview.ends_at <= ctx.now,
                Interview.ends_at >= since,
            )
        )
    else:
        stmt = (
            select(Application.id, Offer.sent_at)
            .join(Offer, Offer.application_id == Application.id)
            .where(Offer.status == "sent", Offer.sent_at <= ctx.now - wait)
        )
        if not row.include_existing:
            stmt = stmt.where(Offer.sent_at >= row.active_since - wait)
    if row.job_id:
        stmt = stmt.where(Application.job_id == row.job_id)
    pairs = (await ctx.session.execute(stmt.where(Application.status == "active"))).all()
    keyed = {
        f"{app_id}:{at.isoformat()}" if row.trigger != "screening_done" else f"{app_id}:s": app_id
        for app_id, at in pairs
        if at is not None
    }
    ran = set(
        (
            await ctx.session.scalars(
                select(AutomationRun.key).where(
                    AutomationRun.rule_id == row.id, AutomationRun.key.in_(list(keyed) or ["-"])
                )
            )
        ).all()
    )
    return [(app_id, key) for key, app_id in keyed.items() if key not in ran]


async def run_due(ctx: Ctx) -> int:
    ctx.cache["automation_runner"] = True
    rows = (
        await ctx.session.scalars(
            select(AutomationRule).where(
                AutomationRule.enabled.is_(True), AutomationRule.trigger != "stage_entered"
            )
        )
    ).all()
    count = 0
    for row in rows:
        due = await _due(ctx, row)
        apps = {
            a.id: a
            for a in (
                await ctx.session.scalars(
                    select(Application).where(Application.id.in_([d[0] for d in due] or ["-"]))
                )
            ).all()
        }
        facts = await facts_for(ctx, apps.values())
        for app_id, key in due:
            if count >= BATCH:
                return count
            app = apps[app_id]
            job = await ctx.session.get(Job, app.job_id)
            stage = await ctx.session.get(Stage, app.stage_id)
            if job is None or stage is None or app.status != "active":
                continue
            if await _run(ctx, row, app, job, stage, key, ctx.now, facts[app_id]):
                count += 1
    return count


async def _past(ctx: Ctx, spec: rules.RuleSpec, start: datetime) -> list[tuple[str, datetime]]:
    stages = set(await _covered_stages(ctx, spec.stage_id)) if spec.stage_id else set()
    if spec.trigger in rules.STAGED:
        apps = (
            await ctx.session.scalars(
                select(Application).where(
                    Application.job_id.in_(await _job_scope(ctx, spec.job_id)),
                    or_(Application.applied_at >= start, Application.last_activity_at >= start),
                )
            )
        ).all()
        history: dict[str, list[tuple[datetime, str | None, str]]] = defaultdict(list)
        for row in (
            await ctx.session.scalars(
                select(Activity).where(
                    Activity.application_id.in_([a.id for a in apps] or ["-"]),
                    Activity.kind.in_(
                        [
                            "application.moved",
                            "application.move_undone",
                            "application.rejected",
                            "application.hired",
                            "application.withdrawn",
                        ]
                    ),
                )
            )
        ).all():
            history[row.application_id or ""].append(
                (row.at, row.meta.get("from"), str(row.meta.get("to") or "closed"))
            )
        found = []
        for app in apps:
            for visit in rules.visits(
                app.applied_at, app.stage_id, app.stage_entered_at, history[app.id]
            ):
                at: datetime | None = visit.entered
                if visit.stage_id not in stages:
                    continue
                if spec.trigger == "time_in_stage":
                    at = rules.waited(visit, spec.after_hours or 0, ctx.now)
                elif visit.entered == min(app.applied_at, visit.entered) and not any(
                    to == visit.stage_id and when == visit.entered
                    for when, _, to in history[app.id]
                ):
                    at = None
                if at is not None and at >= start:
                    found.append((app.id, at))
        return found
    scope = Application.job_id.in_(await _job_scope(ctx, spec.job_id))
    stmt: Any
    if spec.trigger == "application_received":
        stmt = select(Application.id, Application.applied_at).where(
            Application.applied_at >= start, Application.source_type.not_in(QUIET_SOURCES)
        )
    elif spec.trigger == "screening_done":
        stmt = (
            select(Application.id, ScreeningResult.updated_at)
            .join(ScreeningResult, ScreeningResult.application_id == Application.id)
            .where(ScreeningResult.current.is_(True), ScreeningResult.updated_at >= start)
        )
    elif spec.trigger == "interview_finished":
        stmt = (
            select(Application.id, Interview.ends_at)
            .join(Interview, Interview.application_id == Application.id)
            .where(
                Interview.status.in_(["scheduled", "completed"]),
                Interview.ends_at >= start,
                Interview.ends_at <= ctx.now,
            )
        )
    else:
        wait = timedelta(hours=spec.after_hours or 0)
        stmt = (
            select(Application.id, Offer.sent_at + wait)
            .join(Offer, Offer.application_id == Application.id)
            .where(
                Offer.sent_at >= start - wait,
                func.coalesce(Offer.responded_at, ctx.now) >= Offer.sent_at + wait,
            )
        )
    return [
        (app_id, at) for app_id, at in (await ctx.session.execute(stmt.where(scope))).all() if at
    ]


async def _job_scope(ctx: Ctx, job_id: str | None) -> list[str]:
    if job_id:
        return [job_id]
    visible = await authz.visible_job_ids(ctx)
    if visible is not None:
        return list(visible) or ["-"]
    return list((await ctx.session.scalars(select(Job.id))).all()) or ["-"]


async def try_on_past(ctx: Ctx, spec: rules.RuleSpec, days: int = 90) -> dict[str, Any]:
    from kadr_api.services.applications import display_name, is_anonymous

    spec = await checked_spec(ctx, spec)
    await ensure_manage(ctx, spec.job_id)
    moments = await _past(ctx, spec, ctx.now - timedelta(days=days))
    apps = {
        a.id: a
        for a in (
            await ctx.session.scalars(
                select(Application).where(Application.id.in_({m[0] for m in moments} or {"-"}))
            )
        ).all()
    }
    facts = await facts_for(ctx, apps.values())
    rows = []
    blocked: dict[str, int] = defaultdict(int)
    for app_id, at in sorted(moments, key=lambda m: m[1], reverse=True):
        ok, checks = rules.evaluate(spec.conditions, facts[app_id], spec.match)
        if not ok:
            for check in checks:
                if not check.ok:
                    blocked[check.field] += 1
        rows.append((app_id, at, ok, checks))
    hits = [r for r in rows if r[2]]
    sample = []
    for app_id, at, ok, checks in [*hits, *(r for r in rows if not r[2])][:SAMPLE]:
        app = apps[app_id]
        job = await ctx.session.get(Job, app.job_id)
        candidate = await ctx.session.get(Candidate, app.candidate_id)
        sample.append(
            {
                "application_id": app.id,
                "job_id": app.job_id,
                "name": display_name(app, candidate, await is_anonymous(ctx, app), ctx.locale),
                "job_title": job.title if job else "",
                "job_title_en": job.title_en if job else None,
                "at": at,
                "matched": ok,
                "checks": [c.as_dict() for c in checks],
            }
        )
    preview = await _preview(ctx, spec, apps[hits[0][0]]) if hits else []
    return {
        "days": days,
        "examined": len(rows),
        "matched": len(hits),
        "people": len({h[0] for h in hits}),
        "blocked_by": dict(blocked),
        "messages": sum(
            1 for a in spec.actions if a.type in rules.OUTWARD for _ in getattr(a, "channels", [])
        )
        * len(hits),
        "sample": sample,
        "preview": preview,
        "sent": False,
    }


async def _preview(ctx: Ctx, spec: rules.RuleSpec, app: Application) -> list[dict[str, Any]]:
    from kadr_api.domain.messaging import render

    context = await preview_context(ctx, app)
    out: list[dict[str, Any]] = []
    for action in spec.actions:
        if not isinstance(action, (rules.SendMessage, rules.InviteToSchedule)):
            continue
        for channel in action.channels:
            body = getattr(action, "body", None)
            subject = getattr(action, "subject", None)
            if not body:
                tpl = await find_template(
                    ctx, action.template_kind, channel, app.locale, action.template_id
                )
                body, subject = (tpl.body, tpl.subject) if tpl else (None, None)
            out.append(
                {
                    "action": action.type,
                    "channel": channel,
                    "subject": render(subject, context, strict=False) if subject else None,
                    "body": render(body, context, strict=False) if body else None,
                }
            )
    return out


async def history(
    ctx: Ctx,
    *,
    rule_id: str | None = None,
    job_id: str | None = None,
    application_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    from kadr_api.services.applications import display_name, is_anonymous

    ensure_reads_people(ctx, application_id)
    stmt = select(AutomationRun).order_by(AutomationRun.created_at.desc()).limit(limit)
    if rule_id:
        stmt = stmt.where(AutomationRun.rule_id == rule_id)
    if job_id:
        await authz.load_job(ctx, job_id)
        stmt = stmt.where(AutomationRun.job_id == job_id)
    if application_id:
        await authz.load_application(ctx, application_id)
        stmt = stmt.where(AutomationRun.application_id == application_id)
    visible = await authz.visible_job_ids(ctx)
    if visible is not None:
        stmt = stmt.where(AutomationRun.job_id.in_(visible or {"-"}))
    runs = (await ctx.session.scalars(stmt)).all()
    apps = {
        a.id: a
        for a in await ctx.session.scalars(
            select(Application).where(Application.id.in_({r.application_id for r in runs}))
        )
    }
    rules = {
        r.id: r
        for r in await ctx.session.scalars(
            select(AutomationRule).where(AutomationRule.id.in_({r.rule_id for r in runs}))
        )
    }
    jobs = {
        j.id: j
        for j in await ctx.session.scalars(select(Job).where(Job.id.in_({r.job_id for r in runs})))
    }
    people = {
        c.id: c
        for c in await ctx.session.scalars(
            select(Candidate).where(Candidate.id.in_({a.candidate_id for a in apps.values()}))
        )
    }
    out = []
    for run in runs:
        app = apps.get(run.application_id)
        row = rules.get(run.rule_id)
        job = jobs.get(run.job_id)
        if app is None:
            continue
        candidate = people.get(app.candidate_id)
        out.append(
            {
                "id": run.id,
                "rule_id": run.rule_id,
                "rule_name": row.name if row else None,
                "trigger": run.trigger,
                "application_id": run.application_id,
                "job_id": run.job_id,
                "name": display_name(app, candidate, await is_anonymous(ctx, app), ctx.locale),
                "job_title": job.title if job else "",
                "job_title_en": job.title_en if job else None,
                "status": run.status,
                "checks": run.checks,
                "results": run.results,
                "error": run.error,
                "at": run.created_at,
            }
        )
    return out


async def options(ctx: Ctx, job_id: str | None) -> dict[str, Any]:
    job = await ensure_manage(ctx, job_id)
    stages = []
    for stage, owner in (await _all_stages(ctx)).values():
        if job is not None and stage.pipeline_id != job.pipeline_id:
            continue
        if job is None and owner is not None:
            continue
        pipe = await ctx.session.get(Pipeline, stage.pipeline_id)
        if job is None and not (pipe and pipe.is_template):
            continue
        stages.append(
            {
                "id": stage.id,
                "name": stage.name,
                "name_en": stage.name_en,
                "category": stage.category,
                "position": stage.position,
                "pipeline_id": stage.pipeline_id,
                "pipeline": pipe.name if pipe else "",
            }
        )
    fields = (
        await ctx.session.scalars(
            select(CustomField).where(
                CustomField.active.is_(True),
                or_(CustomField.job_id.is_(None), CustomField.job_id == (job_id or "-")),
            )
        )
    ).all()
    members = (await ctx.session.scalars(select(Member).where(Member.active.is_(True)))).all()
    tags = (await ctx.session.scalars(select(Tag.name).order_by(Tag.name).limit(200))).all()
    return {
        "stages": sorted(stages, key=lambda s: (s["pipeline_id"], s["position"])),
        "fields": [
            {
                "key": f"custom.{f.key}",
                "label": f.label,
                "label_en": f.label_en,
                "kind": f.kind,
                "options": f.options,
            }
            for f in fields
        ],
        "members": [{"user_id": m.user_id, "name": m.name} for m in members],
        "tags": list(tags),
    }


async def write_from_sentence(ctx: Ctx, sentence: str, job_id: str | None) -> dict[str, Any]:
    flags = inclusive.check(sentence)
    if flags:
        raise ProblemError(
            422,
            "protected-attribute",
            flags[0].suggestion,
            flags=[f.as_dict() for f in flags],
        )
    known = await options(ctx, job_id)
    refs = {f"s{i}": s for i, s in enumerate(known["stages"], 1)}
    try:
        answer = await ctx.platform.ai(
            PROMPT,
            {
                "sentence": sentence,
                "stages": [
                    {
                        "ref": ref,
                        "name": s["name"],
                        "name_en": s["name_en"],
                        "category": s["category"],
                    }
                    for ref, s in refs.items()
                ],
                "tags": known["tags"][:50],
                "fields": [
                    {k: f[k] for k in ("key", "label", "kind", "options")} for f in known["fields"]
                ],
            },
            org_id=ctx.tenant,
            locale=ctx.locale,
        )
    except PlatformError as exc:
        log.warning("automation.writer_unavailable", status=exc.status)
        return {"available": False, "rule": None, "problems": [], "left_out": []}
    out = answer.output
    base = {
        "available": True,
        "left_out": [str(x)[:300] for x in out.get("left_out") or []][:5],
        "prompt_version": answer.prompt_version,
        "model": answer.model_version,
    }
    draft = _from_model(out, refs, sentence, job_id)
    try:
        spec = await checked_spec(ctx, rules.RuleSpec.model_validate(draft))
    except ValidationError as exc:
        problems = [str(e["msg"]).removeprefix("Value error, ") for e in exc.errors()]
        return {**base, "rule": None, "problems": problems[:5]}
    except ProblemError as exc:
        return {**base, "rule": None, "problems": [exc.detail or exc.slug]}
    spec.enabled = False
    return {**base, "rule": spec.model_dump(), "problems": []}


def _from_model(
    out: dict[str, Any], refs: dict[str, dict[str, Any]], sentence: str, job_id: str | None
) -> dict[str, Any]:
    def stage(ref: Any) -> str | None:
        found = refs.get(str(ref or ""))
        return str(found["id"]) if found else None

    actions = []
    for item in out.get("actions") or []:
        kind = item.get("type")
        action: dict[str, Any] = {"type": kind}
        if kind == "send_message":
            custom = bool(item.get("body"))
            action["template_kind"] = "custom" if custom else item.get("template") or "reviewing"
            action["channels"] = item.get("channels") or ["email"]
            if custom:
                action["body"], action["subject"] = item["body"], item.get("subject") or None
        elif kind == "invite_to_schedule":
            action["channels"] = item.get("channels") or ["email"]
        elif kind == "notify_team":
            action["to"] = item.get("to") or "owner"
            action["note"] = item.get("note") or None
        elif kind == "add_tag":
            action["tag"] = item.get("tag") or ""
        elif kind == "move_to_stage":
            action["stage_id"] = stage(item.get("stage")) or ""
        actions.append(action)
    conditions = []
    for item in out.get("conditions") or []:
        value: Any = item.get("value")
        if item.get("field") in rules.YES_NO:
            value = str(value).strip().lower() in ("true", "yes", "1")
        elif item.get("op") in ("at_least", "at_most"):
            try:
                value = float(str(value))
            except ValueError:
                value = None
        conditions.append({"field": item.get("field"), "op": item.get("op"), "value": value})
    outward = any(a["type"] in rules.OUTWARD for a in actions)
    return {
        "name": str(out.get("name") or "")[:200],
        "trigger": out.get("trigger"),
        "stage_id": stage(out.get("stage")),
        "job_id": job_id,
        "after_hours": out.get("after_hours"),
        "match": out.get("match") or "all",
        "conditions": conditions,
        "actions": actions,
        "approval": outward,
        "sentence": sentence,
    }
