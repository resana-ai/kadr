import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import Ctx, tenant_ctx
from kadr_api.db import system_session
from kadr_api.domain import inclusive
from kadr_api.models import Criterion, Job
from kadr_api.services import job_brief
from kadr_api.settings import get_settings
from kadr_common.ids import new_id
from kadr_common.platform import PlatformClient, PlatformError

log = structlog.get_logger(__name__)

WAITS = (timedelta(0), timedelta(minutes=1), timedelta(minutes=5))
LEASE = timedelta(minutes=10)
DRAFT_TIMEOUT_SECONDS = 165.0
AT_ONCE = 4


@dataclass
class Written:
    text: dict[str, Any]
    prompt_version: str
    model: str | None
    criteria: list[dict[str, Any]] = field(default_factory=list)
    knockouts: list[dict[str, Any]] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Wanted:
    tenant: str
    text: str
    languages: list[str]
    title: str
    title_en: str | None
    employment_type: str
    remote_type: str
    city: str | None


def wanted(job: Job, text: str, languages: Sequence[str]) -> Wanted:
    return Wanted(
        job.tenant_id,
        text,
        list(dict.fromkeys(languages)) or ["en"],
        job.title,
        job.title_en,
        job.employment_type,
        job.remote_type,
        job.city,
    )


def usable(form: type[BaseModel], items: Any) -> list[dict[str, Any]]:
    kept = []
    for item in items if isinstance(items, list) else []:
        try:
            form.model_validate(item)
        except ValidationError:
            log.warning("job.draft_part_unusable", part=form.__name__)
            continue
        kept.append(item)
    return kept


async def compose(platform: PlatformClient, want: Wanted) -> Written:
    from kadr_api.schemas.jobs import CriterionIn, KnockoutIn

    first = want.languages[0]
    if get_settings().compact_job_draft and (
        lines := job_brief.lines_for(want.text, want.languages)
    ):
        result = await platform.ai(
            "prompts/kadr/job_brief",
            {
                "title": want.title_en if first == "en" and want.title_en else want.title,
                "lines": "\n".join(f"{n}. {line}" for n, line in enumerate(lines, start=1)),
            },
            org_id=want.tenant,
            locale=first,
        )
        description, criteria = job_brief.render(lines, first, result.output)
        return Written(
            {f"description_{first}": description},
            result.prompt_version,
            result.model_version,
            criteria=criteria,
        )
    draft = await platform.ai(
        "prompts/kadr/job_writer",
        {
            "raw_text": want.text,
            "title": want.title_en if first == "en" and want.title_en else want.title,
            "languages": want.languages,
            "employment_type": want.employment_type,
            "remote_type": want.remote_type,
            "city": want.city,
        },
        org_id=want.tenant,
        locale=first,
    )
    out = Written(draft.output, draft.prompt_version, draft.model_version)
    asked = {
        "criteria": platform.ai(
            "prompts/kadr/criteria_suggester",
            {"text": draft.output.get(f"description_{first}") or want.text, "title": want.title},
            org_id=want.tenant,
            locale=first,
        ),
        "wording": platform.ai(
            "prompts/kadr/inclusive_check", {"text": want.text}, org_id=want.tenant
        ),
    }
    for name, answer in zip(
        asked, await asyncio.gather(*asked.values(), return_exceptions=True), strict=True
    ):
        if isinstance(answer, PlatformError):
            out.missing.append(name)
        elif isinstance(answer, BaseException):
            raise answer
        elif name == "criteria":
            suggested = answer.output.get("criteria", [])
            out.criteria = [
                c
                for c in usable(CriterionIn, suggested)
                if not inclusive.check(str(c.get("text") or ""))
            ][:15]
            if suggested and not out.criteria:
                out.missing.append(name)
            out.knockouts = [
                k
                for k in usable(KnockoutIn, answer.output.get("knockouts", []))
                if k.get("justification") and not inclusive.check(str(k.get("question") or ""))
            ][:3]
        else:
            out.flags = answer.output
    return out


def ask(ctx: Ctx, job: Job, text: str, languages: Sequence[str], raw_in: str | None = None) -> None:
    job.draft_due_at = ctx.now
    job.ai_meta = {
        **job.ai_meta,
        "draft": {
            "state": "preparing",
            "asked_at": ctx.now.isoformat(),
            "tries": 0,
            "text": text,
            "languages": list(dict.fromkeys(languages)) or ["en"],
            "raw_in": raw_in,
            "placed": {"fa": job.description_fa or "", "en": job.description_en or ""},
        },
    }


def state_of(job: Job) -> dict[str, Any] | None:
    draft = job.ai_meta.get("draft")
    if not draft:
        return None
    return {
        "state": draft["state"],
        "asked_at": draft["asked_at"],
        "missing": draft.get("missing", []),
        "kept": draft.get("kept", []),
    }


def said(job: Job) -> str | None:
    draft = state_of(job)
    if draft is None:
        return None
    if draft["state"] == "preparing":
        return (
            "The job is saved with the person's own words. The ad text and the suggested criteria "
            "are being prepared in the background; get_job shows them. Do not create the job again."
        )
    if draft["state"] == "failed":
        return (
            "The AI model gave no answer, so the ad is still the person's own words. "
            "prepare_job_draft starts it again, or write the text with update_job."
        )
    return None


async def write_waiting(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, now: datetime
) -> int:
    async with system_session(sessionmaker) as session:
        rows = (
            await session.execute(
                select(Job.id, Job.tenant_id)
                .where(Job.draft_due_at <= now)
                .order_by(Job.draft_due_at)
                .limit(AT_ONCE)
            )
        ).all()
    if not rows:
        return 0
    done = await asyncio.gather(
        *(_write(sessionmaker, platform, tenant, job_id, now) for job_id, tenant in rows),
        return_exceptions=True,
    )
    for (job_id, _), said in zip(rows, done, strict=True):
        if isinstance(said, asyncio.CancelledError):
            raise said
        if isinstance(said, BaseException):
            log.error("job.draft_broken", job_id=job_id, exc_info=said)
    return sum(said is True for said in done)


async def _write(
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    tenant: str,
    job_id: str,
    now: datetime,
) -> bool:
    async with sessionmaker() as session, session.begin():
        await tenant_ctx(None, session, tenant, platform)
        job = await _locked(session, job_id)
        if job is None or job.draft_due_at is None or job.draft_due_at > now:
            return False
        if job.status != "draft":
            job.draft_due_at = None
            return False
        draft = dict(job.ai_meta["draft"])
        if draft["tries"] >= len(WAITS):
            _again(job, draft, now)
            return False
        draft["tries"] += 1
        job.draft_due_at = now + LEASE
        job.ai_meta = {**job.ai_meta, "draft": draft}
        want = wanted(job, draft["text"], draft["languages"])
    try:
        async with asyncio.timeout(DRAFT_TIMEOUT_SECONDS):
            written = await compose(platform, want)
    except TimeoutError:
        log.warning("job.draft_timeout", job_id=job_id, tries=draft["tries"])
        written = None
    except PlatformError as exc:
        log.warning("job.draft_unavailable", job_id=job_id, status=exc.status, tries=draft["tries"])
        written = None
    async with sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(None, session, tenant, platform)
        job = await _locked(session, job_id, wait=True)
        if job is None:
            return False
        current = job.ai_meta.get("draft") or {}
        if (
            current.get("asked_at") != draft["asked_at"]
            or current.get("state") != "preparing"
            or current.get("tries") != draft["tries"]
        ):
            return False
        if written is None:
            _again(job, draft, now)
            return False
        await _place(ctx, job, draft, written, want)
    return True


async def _locked(session: AsyncSession, job_id: str, *, wait: bool = False) -> Job | None:
    return (
        await session.scalars(
            select(Job).where(Job.id == job_id).with_for_update(skip_locked=not wait)
        )
    ).one_or_none()


def _again(job: Job, draft: dict[str, Any], now: datetime) -> None:
    if draft["tries"] < len(WAITS):
        job.draft_due_at = now + WAITS[draft["tries"]]
    else:
        draft["state"] = "failed"
        job.draft_due_at = None
        job.bump()
    job.ai_meta = {**job.ai_meta, "draft": draft}


async def _place(ctx: Ctx, job: Job, draft: dict[str, Any], written: Written, want: Wanted) -> None:
    from kadr_api.schemas.jobs import (
        AiDraftOut,
        CriterionIn,
        DraftComparison,
        InclusiveFlag,
        KnockoutIn,
    )
    from kadr_api.services.jobs import job_text, located_flags, merge_flags, rule_flags

    kept: list[str] = []
    job.draft_due_at = None
    title_changed = job.title != want.title or job.title_en != want.title_en
    if title_changed:
        kept = ["title", "text", "criteria"]
    elif job.status != "draft":
        kept = ["text", "criteria"]
    else:
        for lang in draft["languages"]:
            name = f"description_{lang}"
            text = str(written.text.get(name) or "").strip()
            if not text:
                continue
            if (getattr(job, name) or "") == draft["placed"][lang]:
                setattr(job, name, text)
            else:
                kept.append("text")
        raw_in = draft["raw_in"]
        if (
            raw_in
            and raw_in not in draft["languages"]
            and (getattr(job, f"description_{raw_in}") or "") == draft["placed"][raw_in]
            and any(str(written.text.get(f"description_{x}") or "") for x in draft["languages"])
        ):
            setattr(job, f"description_{raw_in}", "" if raw_in == "fa" else None)
        have = await ctx.session.scalar(
            select(Criterion.id).where(Criterion.job_id == job.id).limit(1)
        )
        if have:
            kept.append("criteria")
        else:
            _add_criteria(ctx, job, written.criteria)
        rule = [InclusiveFlag.model_validate(f) for f in rule_flags(job)]
        found = located_flags(written.flags, job_text(job))
        job.inclusive_flags = [f.model_dump() for f in merge_flags(rule, found)]
        job.content_version += 1
    comparison = DraftComparison(
        based_on_title=want.title,
        original_text=want.text,
        suggestion=AiDraftOut(
            available=True,
            description_fa=str(written.text.get("description_fa") or "")
            if "fa" in want.languages
            else None,
            description_en=str(written.text.get("description_en") or "")
            if "en" in want.languages
            else None,
            suggested_criteria=[CriterionIn.model_validate(c) for c in written.criteria],
            suggested_knockouts=[KnockoutIn.model_validate(k) for k in written.knockouts],
            prompt_version=written.prompt_version,
            missing=written.missing,
        ),
    )
    job.ai_meta = {
        **job.ai_meta,
        "missing_fields": written.text.get("missing_fields", []),
        "job_writer": written.prompt_version,
        "model": written.model,
        "draft": {
            "state": "ready",
            "asked_at": draft["asked_at"],
            "missing": written.missing,
            "kept": sorted(set(kept)),
            "comparison": comparison.model_dump(mode="json") if job.status == "draft" else None,
        },
    }
    job.bump()
    ctx.activity("job.ai_draft", job_id=job.id, meta={"prompt_version": written.prompt_version})


def _add_criteria(ctx: Ctx, job: Job, criteria: list[dict[str, Any]]) -> None:
    from kadr_api.schemas.jobs import CriterionIn

    for position, raw in enumerate(criteria):
        crit = CriterionIn.model_validate(raw)
        ctx.session.add(
            Criterion(
                id=new_id("crt"),
                tenant_id=ctx.tenant,
                job_id=job.id,
                text=crit.text,
                kind=crit.kind,
                weight=crit.weight,
                skill_ref=crit.skill_ref,
                position=position,
                suggested=True,
            )
        )
