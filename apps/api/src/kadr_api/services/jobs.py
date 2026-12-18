import asyncio
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import delete, func, select, text, update

from kadr_api.context import Ctx
from kadr_api.domain import inclusive
from kadr_api.domain.lifecycle import (
    ACTIVE_JOB_STATUSES,
    REOPEN_WINDOW_DAYS,
    JobStatus,
    PostingMode,
    PostingStatus,
    can_transition_job,
)
from kadr_api.domain.notifications import job_name, notice
from kadr_api.domain.permissions import Action, Role, TeamRole
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Application,
    ApplicationForm,
    Approval,
    Criterion,
    Department,
    HiringTeamMember,
    Job,
    JobPosting,
    JobTemplate,
    KnockoutQuestion,
    Location,
    Pipeline,
    Stage,
)
from kadr_api.schemas.jobs import (
    AiDraftIn,
    AiDraftOut,
    ApplicationFormIO,
    ChannelChoice,
    CriterionIn,
    InclusiveCheckOut,
    InclusiveFlag,
    JobCreate,
    JobPatch,
    KnockoutIn,
    PrepareIn,
    Salary,
    TeamIn,
)
from kadr_api.services import approvals, authz, drafting
from kadr_api.services.allowance import checked_plan
from kadr_api.services.org import (
    approvers,
    ensure_org,
    members_by_id,
    search_compact_for,
    settings_dict,
)
from kadr_api.services.publishing import close_postings_locally, publish, reactivate_careers
from kadr_common.ids import new_id, short_code
from kadr_common.platform import PlatformError
from kadr_common.text import clean_fa, detect_locale, transliterate

log = structlog.get_logger(__name__)

WORDING_WAIT = 45

DEFAULT_FIELDS: list[dict[str, Any]] = [
    {"key": "name", "required": True},
    {"key": "phone", "required": True},
    {"key": "email", "required": False},
    {"key": "resume", "required": True},
    {"key": "cover_letter", "required": False},
    {"key": "city", "required": False},
]


def slugify(title: str, title_en: str | None = None) -> str:
    base = (title_en or "").strip() or transliterate(title)
    clean = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in base.lower())
    clean = "-".join(p for p in clean.split("-") if p)[:60] or "job"
    return f"{clean}-{short_code(4).lower()}"


async def copy_pipeline(ctx: Ctx, source_id: str | None, job_id: str) -> Pipeline:
    source: Pipeline | None = None
    if source_id:
        source = await ctx.session.get(Pipeline, source_id)
    if source is None:
        source = await ctx.session.scalar(
            select(Pipeline).where(Pipeline.is_template.is_(True), Pipeline.is_default.is_(True))
        )
    if source is None:
        await ensure_org(ctx)
        source = await ctx.session.scalar(select(Pipeline).where(Pipeline.is_template.is_(True)))
    if not (source is not None):
        raise RuntimeError("invariant violated")
    pipe = Pipeline(
        id=new_id("pipe"), tenant_id=ctx.tenant, name=source.name, is_template=False, job_id=job_id
    )
    ctx.session.add(pipe)
    for stage in source.stages:
        ctx.session.add(
            Stage(
                id=new_id("stg"),
                tenant_id=ctx.tenant,
                pipeline_id=pipe.id,
                name=stage.name,
                name_en=stage.name_en,
                position=stage.position,
                category=stage.category,
                core_status=stage.core_status,
                sla_hours=stage.sla_hours,
                anonymous=stage.anonymous,
                kit=stage.kit,
            )
        )
    await ctx.session.flush()
    await ctx.session.refresh(pipe, ["stages"])
    return pipe


def apply_salary(job: Job, salary: Salary | None) -> None:
    if salary is None:
        return
    job.salary_min = salary.min.amount if salary.min else None
    job.salary_max = salary.max.amount if salary.max else None
    money = salary.min or salary.max
    job.salary_currency = money.currency if money else "IRR"
    job.salary_period = salary.period
    job.salary_visible = salary.visible
    if job.salary_min and job.salary_max and job.salary_min > job.salary_max:
        raise ProblemError(422, "validation-error", "salary min is greater than max")


def rule_flags(job: Job) -> list[dict[str, Any]]:
    text = job_text(job)
    return [f.as_dict() for f in inclusive.check(text)]


async def create_job(ctx: Ctx, body: JobCreate) -> Job:
    await ensure_org(ctx)
    authz.ensure_org_action(ctx, Action.JOB_CREATE_DRAFT)
    template: JobTemplate | None = None
    if body.template_id:
        template = await ctx.session.get(JobTemplate, body.template_id)
        if template is None:
            raise not_found("template")
    job = Job(
        id=new_id("job"),
        tenant_id=ctx.tenant,
        slug=slugify(body.title, body.title_en),
        title=clean_fa(body.title),
        title_en=(body.title_en or "").strip() or None,
        department_id=body.department_id or (template.department_id if template else None),
        location_id=body.location_id,
        city=body.city,
        remote_type=body.remote_type,
        employment_type=body.employment_type,
        seniority=body.seniority,
        headcount=body.headcount,
        description_fa=body.description_fa or (template.description_fa if template else ""),
        description_en=body.description_en or (template.description_en if template else None),
        status=JobStatus.DRAFT,
        owner_id=ctx.principal.sub,
        created_by=ctx.principal.sub,
        template_id=body.template_id,
        inclusive_flags=[],
        inclusive_overrides=[],
        ai_meta={},
        pending_channels=[],
    )
    apply_salary(job, body.salary)
    if body.location_id and not job.city:
        loc = await ctx.session.get(Location, body.location_id)
        job.city = loc.city if loc else None
    settings = await settings_dict(ctx)
    job.salary_visible = job.salary_visible and bool(settings.get("show_salary", True))
    job.auto_screen = bool(settings.get("auto_screen", True))
    job.auto_ack = bool(settings.get("auto_ack", True))
    ctx.session.add(job)
    pipe = await copy_pipeline(ctx, template.pipeline_id if template else None, job.id)
    job.pipeline_id = pipe.id
    if body.copy_from_job_id:
        await _copy_job_parts(ctx, body.copy_from_job_id, job)
    elif template:
        await replace_criteria(
            ctx, job, [CriterionIn.model_validate(c) for c in template.criteria], bump=False
        )
        await replace_knockouts(
            ctx, job, [KnockoutIn.model_validate(k) for k in template.knockouts]
        )
        for member in template.default_team:
            await _add_team(ctx, job, member["user_id"], member["role_in_job"])
    creator_role = authz.role(ctx)
    team_role = (
        TeamRole.HIRING_MANAGER if creator_role == Role.HIRING_MANAGER else TeamRole.OWNER_RECRUITER
    )
    await _add_team(ctx, job, ctx.principal.sub, team_role)
    ctx.session.add(
        ApplicationForm(
            job_id=job.id,
            tenant_id=ctx.tenant,
            fields=DEFAULT_FIELDS,
            questions=[],
            self_id_enabled=bool(settings.get("self_id_form", True)),
        )
    )
    if body.raw_text:
        raw_in = place_raw_text(job, body.raw_text)
        drafting.ask(ctx, job, body.raw_text, body.languages, raw_in)
    job.inclusive_flags = rule_flags(job)
    job.search_compact = search_compact_for(job.title, job.title_en)
    ctx.activity(
        "job.created",
        job_id=job.id,
        meta={"from": "template" if template else ("raw_text" if body.raw_text else "scratch")},
    )
    ctx.audit("job.created", job.id)
    await ctx.session.flush()
    return job


def place_raw_text(job: Job, raw_text: str) -> str:
    text = "\n".join(line.rstrip() for line in raw_text.strip().splitlines())
    if detect_locale(text) == "fa":
        job.description_fa = "\n".join(clean_fa(line) for line in text.splitlines())
        return "fa"
    job.description_en = text
    return "en"


def job_text(job: Job) -> str:
    return "\n".join(
        p for p in (job.title, job.title_en, job.description_en, job.description_fa) if p
    )


async def _copy_job_parts(ctx: Ctx, source_id: str, job: Job) -> None:
    source = await ctx.session.get(Job, source_id)
    if source is None:
        raise not_found("job")
    job.description_fa = job.description_fa or source.description_fa
    job.description_en = job.description_en or source.description_en
    crits = (
        await ctx.session.scalars(
            select(Criterion).where(Criterion.job_id == source_id).order_by(Criterion.position)
        )
    ).all()
    await replace_criteria(
        ctx,
        job,
        [
            CriterionIn.model_validate(
                {"text": c.text, "kind": c.kind, "weight": c.weight, "skill_ref": c.skill_ref}
            )
            for c in crits
        ],
        bump=False,
    )
    kos = (
        await ctx.session.scalars(
            select(KnockoutQuestion).where(KnockoutQuestion.job_id == source_id)
        )
    ).all()
    await replace_knockouts(
        ctx,
        job,
        [
            KnockoutIn.model_validate(
                {
                    "question": k.question,
                    "answer_type": k.answer_type,
                    "expected": k.expected,
                    "justification": k.justification,
                }
            )
            for k in kos
        ],
    )
    team = (
        await ctx.session.scalars(
            select(HiringTeamMember).where(HiringTeamMember.job_id == source_id)
        )
    ).all()
    for member in team:
        if member.user_id != ctx.principal.sub:
            await _add_team(ctx, job, member.user_id, member.role_in_job)


async def _add_team(ctx: Ctx, job: Job, user_id: str, role_in_job: str) -> None:
    existing = await ctx.session.scalar(
        select(HiringTeamMember).where(
            HiringTeamMember.job_id == job.id, HiringTeamMember.user_id == user_id
        )
    )
    if existing is not None:
        existing.role_in_job = role_in_job
        return
    ctx.session.add(
        HiringTeamMember(
            id=f"{job.id}:{user_id}",
            tenant_id=ctx.tenant,
            job_id=job.id,
            user_id=user_id,
            role_in_job=role_in_job,
            added_by=ctx.principal.sub,
            added_at=ctx.now,
        )
    )
    ctx.cache.pop(f"team:{job.id}:{user_id}", None)


async def replace_criteria(
    ctx: Ctx, job: Job, items: list[CriterionIn], *, bump: bool = True
) -> None:
    if len(items) > 15:
        raise ProblemError(422, "validation-error", "at most 15 criteria per job")
    await ctx.session.execute(delete(Criterion).where(Criterion.job_id == job.id))
    for position, item in enumerate(items):
        ctx.session.add(
            Criterion(
                id=item.id or new_id("crt"),
                tenant_id=ctx.tenant,
                job_id=job.id,
                text=clean_fa(item.text),
                kind=item.kind,
                weight=item.weight,
                skill_ref=item.skill_ref,
                position=position,
                suggested=False,
            )
        )
    if bump:
        job.criteria_version += 1
        job.criteria_confirmed_by = None
        job.criteria_confirmed_at = None


async def replace_knockouts(ctx: Ctx, job: Job, items: list[KnockoutIn]) -> None:
    if len(items) > 5:
        raise ProblemError(422, "validation-error", "at most 5 knock-out questions per job")
    await ctx.session.execute(delete(KnockoutQuestion).where(KnockoutQuestion.job_id == job.id))
    for position, item in enumerate(items):
        ctx.session.add(
            KnockoutQuestion(
                id=item.id or new_id("kq"),
                tenant_id=ctx.tenant,
                job_id=job.id,
                question=clean_fa(item.question),
                answer_type=item.answer_type,
                expected=item.expected,
                justification=item.justification,
                position=position,
            )
        )
    await ctx.session.flush()
    form = await ctx.session.get(ApplicationForm, job.id)
    if form is not None:
        kept = [q for q in form.questions if not q.get("knockout_ref")]
        ko_rows = (
            await ctx.session.scalars(
                select(KnockoutQuestion)
                .where(KnockoutQuestion.job_id == job.id)
                .order_by(KnockoutQuestion.position)
            )
        ).all()
        kept.extend(
            {
                "id": f"q_{ko.id}",
                "type": ko.answer_type,
                "label_fa": ko.question,
                "label_en": None,
                "options": [],
                "required": True,
                "knockout_ref": ko.id,
            }
            for ko in ko_rows
        )
        form.questions = kept
        form.bump()


CONTENT_FIELDS = (
    "title",
    "description_fa",
    "description_en",
    "salary",
    "remote_type",
    "employment_type",
    "location_id",
    "city",
)


POSTED_FIELDS = (*CONTENT_FIELDS, "title_en", "seniority", "headcount")
SYNCED_MODES = (PostingMode.RESANA, PostingMode.API, PostingMode.OWN_CHANNEL)


async def push_channel_updates(ctx: Ctx, job: Job, *, skills_only: bool = False) -> int:
    modes = (PostingMode.RESANA,) if skills_only else SYNCED_MODES
    rows = (
        await ctx.session.scalars(
            select(JobPosting).where(
                JobPosting.job_id == job.id,
                JobPosting.mode.in_([m.value for m in modes]),
                JobPosting.status.in_([PostingStatus.PUBLISHED, PostingStatus.PENDING_REVIEW]),
            )
        )
    ).all()
    for posting in rows:
        ctx.command(
            "publication_commands",
            job.id,
            {"command": "update", "job_id": job.id, "publication_id": posting.id},
        )
    return len(rows)


async def patch_job(ctx: Ctx, job: Job, body: JobPatch, if_match: str | None) -> Job:
    await ctx.session.refresh(job, with_for_update=True)
    access = await authz.access_to_job(ctx, job)
    is_draft_editor = (
        job.status == JobStatus.DRAFT and access.on_team and access.role == Role.HIRING_MANAGER
    )
    if not is_draft_editor:
        await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if job.status == JobStatus.ARCHIVED:
        raise conflict("archived jobs are read-only")
    check_etag(if_match, job.version)
    data = body.model_dump(exclude_unset=True)
    content_changed = any(k in data for k in CONTENT_FIELDS) and not body.typo_only
    for field in (
        "title_en",
        "department_id",
        "location_id",
        "city",
        "remote_type",
        "employment_type",
        "seniority",
        "headcount",
        "description_fa",
        "description_en",
        "auto_screen",
        "auto_ack",
    ):
        if field in data:
            setattr(job, field, data[field])
    if "title" in data and body.title:
        job.title = clean_fa(body.title)
    if job.published_at is None and ("title" in data or "title_en" in data):
        job.slug = slugify(job.title, job.title_en)
    if "salary" in data:
        apply_salary(job, body.salary)
    if body.criteria is not None:
        await replace_criteria(ctx, job, body.criteria)
    if body.knockouts is not None:
        await replace_knockouts(ctx, job, body.knockouts)
    if body.inclusive_overrides is not None:
        if authz.role(ctx) not in (Role.OWNER, Role.ADMIN) and body.inclusive_overrides:
            raise ProblemError(
                403, "forbidden", "only an admin can record a bona fide occupational requirement"
            )
        job.inclusive_overrides = [
            {
                **o.model_dump(mode="json"),
                "by": o.by or ctx.principal.sub,
                "at": (o.at or ctx.now).isoformat(),
            }
            for o in body.inclusive_overrides
        ]
        ctx.audit("job.inclusive_override", job.id, {"count": len(body.inclusive_overrides)})
    if (
        body.headcount is not None
        and job.hired_count >= job.headcount
        and job.status == JobStatus.OPEN
    ):
        await mark_filled(ctx, job)
    awaiting_approval = False
    if content_changed:
        job.content_version += 1
        job.inclusive_flags = rule_flags(job)
        settings = await settings_dict(ctx)
        if (
            settings.get("job_approval")
            and job.approved_version is not None
            and job.status in ACTIVE_JOB_STATUSES
        ):
            await _request_approval(
                ctx,
                job,
                [ChannelChoice.model_validate(c) for c in job.pending_channels],
                reason="content_changed",
            )
            awaiting_approval = True
    if (
        not awaiting_approval
        and job.status in ACTIVE_JOB_STATUSES
        and any(k in data for k in POSTED_FIELDS)
    ):
        await push_channel_updates(ctx, job)
    job.search_compact = search_compact_for(job.title, job.title_en)
    job.bump()
    ctx.activity("job.updated", job_id=job.id, meta={"fields": sorted(data)})
    await ctx.session.flush()
    return job


def check_etag(if_match: str | None, version: int) -> None:
    if if_match is None:
        raise ProblemError(428, "precondition-required")
    if if_match.strip().strip("W/") != f'"{version}"':
        raise ProblemError(412, "version-conflict", current_version=version)


async def ai_draft(ctx: Ctx, job: Job, body: AiDraftIn) -> AiDraftOut:
    languages = list(dict.fromkeys(body.languages)) or ["en"]
    raw = body.raw_text or job_text(job)
    rule = [InclusiveFlag.model_validate(f.as_dict()) for f in inclusive.check(raw)]
    try:
        written = await drafting.compose(ctx.platform, drafting.wanted(job, raw, languages))
    except PlatformError as exc:
        log.warning("job.ai_draft_unavailable", job_id=job.id, status=exc.status, detail=exc.detail)
        job.ai_meta = {**job.ai_meta, "assistant_unavailable_at": ctx.now.isoformat()}
        return AiDraftOut(available=False, inclusive_flags=rule)
    out = written.text
    job.ai_meta = {
        **job.ai_meta,
        "missing_fields": out.get("missing_fields", []),
        "job_writer": written.prompt_version,
        "model": written.model,
    }
    ctx.activity("job.ai_draft", job_id=job.id, meta={"prompt_version": written.prompt_version})
    return AiDraftOut(
        available=True,
        title=out.get("title") or job.title,
        description_fa=out.get("description_fa") if "fa" in languages else None,
        description_en=out.get("description_en") if "en" in languages else None,
        missing_fields=list(out.get("missing_fields", [])),
        inclusive_flags=merge_flags(rule, located_flags(written.flags, raw)),
        suggested_criteria=[CriterionIn.model_validate(c) for c in written.criteria],
        suggested_knockouts=[KnockoutIn.model_validate(k) for k in written.knockouts],
        prompt_version=written.prompt_version,
        missing=written.missing,
    )


async def prepare_again(ctx: Ctx, job: Job, body: PrepareIn) -> Job:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if job.status != JobStatus.DRAFT:
        raise conflict("only a draft job can be prepared again")
    before = job.ai_meta.get("draft") or {}
    text = (body.raw_text or before.get("text") or job_text(job)).strip()
    languages = body.languages or before.get("languages") or [detect_locale(text)]
    drafting.ask(ctx, job, text, languages)
    job.bump()
    return job


def located_flags(output: dict[str, Any], source: str) -> list[InclusiveFlag]:
    flags = []
    for item in output.get("flags", []):
        snippet = str(item.get("text") or "").strip()
        start = source.find(snippet) if len(snippet) >= 2 else -1
        if start < 0:
            continue
        flags.append(
            InclusiveFlag(
                span=[start, start + len(snippet)],
                text=snippet,
                category=str(item.get("category") or "other"),
                suggestion=str(item.get("suggestion") or ""),
                source="ai",
            )
        )
    return flags


def merge_flags(rule: list[InclusiveFlag], ai: list[InclusiveFlag]) -> list[InclusiveFlag]:
    seen = {(f.category, f.text) for f in rule}
    return rule + [f for f in ai if (f.category, f.text) not in seen]


async def inclusive_check(ctx: Ctx, job: Job) -> InclusiveCheckOut:
    flags = [InclusiveFlag.model_validate(f) for f in rule_flags(job)]
    ai_ok = True
    try:
        text = job_text(job)
        async with asyncio.timeout(WORDING_WAIT):
            res = await ctx.platform.ai(
                "prompts/kadr/inclusive_check", {"text": text}, org_id=ctx.tenant
            )
        flags = merge_flags(flags, located_flags(res.output, text))
    except PlatformError, TimeoutError:
        ai_ok = False
    job.inclusive_flags = [f.model_dump() for f in flags]
    open_flags = inclusive.unresolved(job.inclusive_flags, job.inclusive_overrides)
    return InclusiveCheckOut(
        flags=flags,
        unresolved=[InclusiveFlag.model_validate(f) for f in open_flags],
        ai_available=ai_ok,
    )


async def confirm_criteria(ctx: Ctx, job: Job) -> Job:
    access = await authz.access_to_job(ctx, job)
    if not (access.on_team or access.role in (Role.OWNER, Role.ADMIN)) or access.role in (
        Role.INTERVIEWER,
        Role.VIEWER,
    ):
        raise ProblemError(403, "not-on-hiring-team")
    count = await ctx.session.scalar(
        select(func.count()).select_from(Criterion).where(Criterion.job_id == job.id)
    )
    if not count:
        raise ProblemError(422, "validation-error", "add at least one criterion before confirming")
    rows = (await ctx.session.scalars(select(Criterion).where(Criterion.job_id == job.id))).all()
    for row in rows:
        row.suggested = False
    if not job.criteria_confirmed_by and job.status in ACTIVE_JOB_STATUSES:
        await push_channel_updates(ctx, job, skills_only=True)
    job.criteria_confirmed_by = ctx.principal.sub
    job.criteria_confirmed_at = ctx.now
    job.bump()
    ctx.activity(
        "job.criteria_confirmed", job_id=job.id, meta={"criteria_version": job.criteria_version}
    )
    ctx.audit("job.criteria_confirmed", job.id, {"criteria_version": job.criteria_version})
    return job


async def _request_approval(
    ctx: Ctx,
    job: Job,
    channels: list[ChannelChoice],
    *,
    reason: str = "submit",
    approver_ids: list[str] | None = None,
) -> Approval:
    await ctx.session.execute(
        update(Approval)
        .where(Approval.subject_id == job.id, Approval.status == "pending")
        .values(status="cancelled")
    )
    await approvals.refresh_members(ctx)
    active = await approvals.active_ids(ctx)
    ids = [i for i in approver_ids or [] if i in active]
    ids = ids or await approvers(ctx, "job_approver_ids")
    if not ids:
        raise ProblemError(409, "approver-missing", "nobody in the workspace can approve this job")
    approval = Approval(
        id=new_id("apv"),
        tenant_id=ctx.tenant,
        subject_type="job",
        subject_id=job.id,
        subject_version=job.content_version,
        approver_ids=ids,
        rule="any",
        status="pending",
        decisions=[],
        requested_by=ctx.principal.sub,
        payload={"channels": [c.model_dump(mode="json") for c in channels], "reason": reason},
    )
    ctx.session.add(approval)
    job.pending_channels = [c.model_dump(mode="json") for c in channels]
    ctx.notify(
        ids,
        "approval_requested",
        notice("job_approval_requested", job=job_name(job)),
        link=f"/approvals?focus={approval.id}",
    )
    ctx.emit(
        "kadr.job.approval_requested",
        {"job_id": job.id, "approval_id": approval.id, "approver_ids": list(ids)},
    )
    ctx.activity("job.approval_requested", job_id=job.id, ref=approval.id)
    return approval


async def submit(ctx: Ctx, job: Job, channels: list[ChannelChoice]) -> dict[str, Any]:
    access = await authz.access_to_job(ctx, job)
    if not access.allows(Action.JOB_CREATE_DRAFT) or not (
        access.on_team or access.role in (Role.OWNER, Role.ADMIN)
    ):
        raise ProblemError(403, "not-on-hiring-team")
    if not can_transition_job("submit", job.status):
        raise conflict(f"cannot submit a job in status {job.status}")
    settings = await settings_dict(ctx)
    if settings.get("job_approval"):
        approval = await _request_approval(ctx, job, channels)
        job.status = JobStatus.PENDING_APPROVAL
        job.bump()
        return {"status": "pending_approval", "approval_id": approval.id}
    if access.role == Role.HIRING_MANAGER:
        owners = [
            m.user_id
            for m in await team(ctx, job)
            if m.role_in_job in ("owner_recruiter", "recruiter")
        ]
        approval = await _request_approval(
            ctx, job, channels, reason="hm_handoff", approver_ids=owners or None
        )
        job.status = JobStatus.PENDING_APPROVAL
        job.bump()
        return {"status": "pending_approval", "approval_id": approval.id}

    result = await publish(ctx, job, channels)
    return {"status": job.status, "publications": [p.id for p in result]}


async def decide(
    ctx: Ctx, job: Job, *, approve: bool, comment: str | None, channels: list[ChannelChoice] | None
) -> Approval:
    approval = await ctx.session.scalar(
        select(Approval)
        .where(Approval.subject_id == job.id, Approval.status == "pending")
        .order_by(Approval.created_at.desc())
    )
    if approval is None:
        raise conflict("no pending approval for this job")
    if ctx.principal.sub not in approval.approver_ids:
        raise ProblemError(403, "forbidden", "you are not an approver of this job")
    if not ctx.principal.is_human:
        raise ProblemError(403, "requires-human")
    approval.decisions = [
        *approval.decisions,
        {
            "by": ctx.principal.sub,
            "decision": "approved" if approve else "changes_requested",
            "comment": comment,
            "at": ctx.now.isoformat(),
        },
    ]
    approval.decided_at = ctx.now
    if not approve:
        approval.status = "changes_requested"
        if job.status == JobStatus.PENDING_APPROVAL:
            job.status = JobStatus.DRAFT
        ctx.notify(
            [approval.requested_by],
            "approval_result",
            notice("job_changes_requested", job=job_name(job)),
            comment or "",
            link=f"/jobs/{job.id}/edit",
        )
        ctx.activity(
            "job.changes_requested", job_id=job.id, ref=approval.id, meta={"comment": bool(comment)}
        )
        job.bump()
        return approval
    approval.status = "approved"
    job.approved_version = job.content_version
    ctx.notify(
        [approval.requested_by],
        "approval_result",
        notice("job_approved", job=job_name(job)),
        link=f"/jobs/{job.id}",
    )
    ctx.activity("job.approved", job_id=job.id, ref=approval.id)
    ctx.audit("job.approved", job.id, {"version": job.content_version})
    chosen = (
        channels
        if channels is not None
        else [ChannelChoice.model_validate(c) for c in approval.payload.get("channels", [])]
    )
    if job.status == JobStatus.PENDING_APPROVAL:
        job.status = JobStatus.DRAFT
        if chosen:
            await publish(ctx, job, chosen, via_approval=True)
    elif job.status in ACTIVE_JOB_STATUSES:
        await push_channel_updates(ctx, job)
    job.bump()
    return approval


async def active_job_count(ctx: Ctx) -> int:
    count = await ctx.session.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.status.in_([s.value for s in ACTIVE_JOB_STATUSES]))
    )
    return int(count or 0)


async def ensure_plan_allows_activation(ctx: Ctx, job: Job) -> None:
    if job.status in ACTIVE_JOB_STATUSES:
        return
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:what, 0))"),
        {"what": f"kadr-active-jobs:{ctx.tenant}"},
    )
    limit = (await checked_plan(ctx, "active_jobs")).limits["active_jobs"]
    if limit is None:
        return
    current = await active_job_count(ctx)
    if current >= limit:
        raise ProblemError(
            402,
            "plan-limit-reached",
            "active job limit of your plan reached",
            limit=limit,
            current=current,
            resource="active_jobs",
        )


async def transition(ctx: Ctx, job: Job, action: str) -> Job:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if not can_transition_job(action, job.status):
        raise conflict(f"cannot {action} a job in status {job.status}")
    if action == "pause":
        job.status = JobStatus.PAUSED
        ctx.command("publication_commands", job.id, {"command": "pause", "job_id": job.id})
    elif action == "resume":
        job.status = JobStatus.OPEN
        ctx.command("publication_commands", job.id, {"command": "resume", "job_id": job.id})
    elif action == "archive":
        job.status = JobStatus.ARCHIVED
        ctx.emit(
            "kadr.job.closed",
            {
                "job_id": job.id,
                "tenant_id": ctx.tenant,
                "reason": "archived",
                "closed_at": ctx.now.isoformat(),
            },
        )
    ctx.activity(f"job.{action}", job_id=job.id)
    ctx.audit(f"job.{action}", job.id)
    job.bump()
    return job


async def close(ctx: Ctx, job: Job, reason: str) -> list[dict[str, str]]:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if not can_transition_job("close", job.status):
        raise conflict(f"cannot close a job in status {job.status}")
    job.status = JobStatus.CLOSED
    job.closed_at = ctx.now
    job.closed_reason = reason

    await close_postings_locally(ctx, job)
    ctx.command("publication_commands", job.id, {"command": "close_all", "job_id": job.id})
    ctx.emit(
        "kadr.job.closed",
        {
            "job_id": job.id,
            "tenant_id": ctx.tenant,
            "reason": reason,
            "closed_at": ctx.now.isoformat(),
        },
    )
    ctx.activity("job.closed", job_id=job.id, meta={"reason": reason})
    ctx.audit("job.closed", job.id, {"reason": reason})
    job.bump()
    rows = (
        await ctx.session.execute(
            select(Application.id, Application.status).where(
                Application.job_id == job.id, Application.status == "active"
            )
        )
    ).all()
    return [{"application_id": r[0], "status": r[1]} for r in rows]


async def mark_filled(ctx: Ctx, job: Job) -> None:
    job.status = JobStatus.FILLED
    job.closed_at = ctx.now
    job.closed_reason = "filled"

    await close_postings_locally(ctx, job)
    ctx.command("publication_commands", job.id, {"command": "close_all", "job_id": job.id})
    ctx.emit(
        "kadr.job.closed",
        {
            "job_id": job.id,
            "tenant_id": ctx.tenant,
            "reason": "filled",
            "closed_at": ctx.now.isoformat(),
        },
    )
    ctx.activity("job.filled", job_id=job.id)


async def reopen(ctx: Ctx, job: Job, headcount: int | None) -> Job:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if not can_transition_job("reopen", job.status):
        raise conflict(f"cannot reopen a job in status {job.status}")
    if (
        job.status == JobStatus.CLOSED
        and job.closed_at
        and ctx.now - job.closed_at > timedelta(days=REOPEN_WINDOW_DAYS)
    ):
        raise conflict("a closed job can be reopened within 90 days only")
    if job.status == JobStatus.FILLED:
        if headcount is None or headcount <= job.hired_count:
            raise ProblemError(
                422, "validation-error", "reopening a filled job needs a higher headcount"
            )
        job.headcount = headcount
    await ensure_plan_allows_activation(ctx, job)
    job.status = JobStatus.OPEN
    job.closed_at = None
    job.closed_reason = None

    await reactivate_careers(ctx, job)
    ctx.activity("job.reopened", job_id=job.id)
    job.bump()
    return job


async def delete_draft(ctx: Ctx, job: Job) -> None:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    if job.status != JobStatus.DRAFT:
        raise conflict("published jobs can only be closed or archived")
    has_apps = await ctx.session.scalar(
        select(func.count()).select_from(Application).where(Application.job_id == job.id)
    )
    if has_apps:
        raise conflict("a job with applications cannot be deleted")
    for model in (Criterion, KnockoutQuestion, HiringTeamMember):
        await ctx.session.execute(delete(model).where(model.job_id == job.id))
    await ctx.session.execute(delete(ApplicationForm).where(ApplicationForm.job_id == job.id))
    await ctx.session.delete(job)
    ctx.audit("job.deleted", job.id)


async def duplicate(ctx: Ctx, job: Job) -> Job:
    authz.ensure_org_action(ctx, Action.JOB_CREATE_DRAFT)
    copy = await create_job(
        ctx,
        JobCreate.model_validate(
            {
                "title": f"{job.title} ({'کپی' if ctx.locale == 'fa' else 'copy'})",
                "title_en": f"{job.title_en} (copy)" if job.title_en else None,
                "department_id": job.department_id,
                "location_id": job.location_id,
                "city": job.city,
                "remote_type": job.remote_type,
                "employment_type": job.employment_type,
                "seniority": job.seniority,
                "headcount": job.headcount,
                "copy_from_job_id": job.id,
            }
        ),
    )
    form = await ctx.session.get(ApplicationForm, job.id)
    new_form = await ctx.session.get(ApplicationForm, copy.id)
    if form and new_form:
        new_form.fields = list(form.fields)
        new_form.questions = [q for q in form.questions if not q.get("knockout_ref")] + [
            q for q in new_form.questions if q.get("knockout_ref")
        ]
    copy.salary_min, copy.salary_max, copy.salary_period, copy.salary_visible = (
        job.salary_min,
        job.salary_max,
        job.salary_period,
        job.salary_visible,
    )
    copy.title_en = job.title_en
    from kadr_api.services.automation import copy_rules

    await copy_rules(ctx, job, copy)
    return copy


async def team(ctx: Ctx, job: Job) -> list[HiringTeamMember]:
    return list(
        (
            await ctx.session.scalars(
                select(HiringTeamMember).where(HiringTeamMember.job_id == job.id)
            )
        ).all()
    )


async def set_team(ctx: Ctx, job: Job, body: TeamIn) -> list[HiringTeamMember]:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    members = await members_by_id(ctx)
    for item in body.members:
        if item["user_id"] not in members:
            raise ProblemError(
                422, "validation-error", f"{item['user_id']} is not a member of the organisation"
            )
    before = {m.user_id: m.role_in_job for m in await team(ctx, job)}
    await ctx.session.execute(delete(HiringTeamMember).where(HiringTeamMember.job_id == job.id))
    await ctx.session.flush()
    for item in body.members:
        await _add_team(ctx, job, item["user_id"], item["role_in_job"])
    owner = next(
        (m["user_id"] for m in body.members if m["role_in_job"] == "owner_recruiter"), None
    )
    if owner:
        job.owner_id = owner
    after = {m["user_id"]: m["role_in_job"] for m in body.members}
    try:
        removed = [
            {"user": f"user:{u}", "relation": r, "object": f"job:{job.id}"}
            for u, r in before.items()
            if after.get(u) != r
        ]
        added = [
            {"user": f"user:{u}", "relation": r, "object": f"job:{job.id}"}
            for u, r in after.items()
            if before.get(u) != r
        ]
        if removed:
            await ctx.platform.write_relations(ctx.tenant, removed, delete=True)
        if added:
            await ctx.platform.write_relations(ctx.tenant, added)
    except PlatformError:
        log.warning("team.relations_mirror_failed", job_id=job.id)
    newcomers = [u for u in after if u not in before]
    ctx.notify(
        newcomers,
        "team_added",
        notice("team_added", job=job_name(job)),
        link=f"/jobs/{job.id}",
    )
    ctx.activity(
        "job.team_changed",
        job_id=job.id,
        meta={"added": newcomers, "removed": [u for u in before if u not in after]},
    )
    for key in list(ctx.cache):
        if key.startswith(f"team:{job.id}:"):
            ctx.cache.pop(key)
    return await team(ctx, job)


async def get_form(ctx: Ctx, job: Job) -> ApplicationForm:
    form = await ctx.session.get(ApplicationForm, job.id)
    if form is None:
        form = ApplicationForm(
            job_id=job.id,
            tenant_id=ctx.tenant,
            fields=DEFAULT_FIELDS,
            questions=[],
            self_id_enabled=True,
        )
        ctx.session.add(form)
        await ctx.session.flush()
    return form


async def put_form(
    ctx: Ctx, job: Job, body: ApplicationFormIO, if_match: str | None
) -> ApplicationForm:
    await authz.ensure_job(ctx, job, Action.JOB_MANAGE)
    form = await get_form(ctx, job)
    if if_match is not None:
        check_etag(if_match, form.version)
    keys = {f.key for f in body.fields}
    for needed in ("name", "phone"):
        if needed not in keys:
            raise ProblemError(422, "validation-error", f"the '{needed}' field is always collected")
    questions = []
    for q in body.questions:
        data = q.model_dump()
        data["id"] = q.id or new_id("q")
        questions.append(data)
    kept_ko = [q for q in form.questions if q.get("knockout_ref")]
    form.fields = [f.model_dump() for f in body.fields]
    form.questions = [q for q in questions if not q.get("knockout_ref")] + kept_ko
    form.self_id_enabled = body.self_id_enabled
    form.bump()
    return form


async def get_department_name(ctx: Ctx, dep_id: str | None) -> str | None:
    if not dep_id:
        return None
    dep = await ctx.session.get(Department, dep_id)
    return dep.name if dep else None
