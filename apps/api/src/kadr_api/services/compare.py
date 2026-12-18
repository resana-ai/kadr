from typing import Any

from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError
from kadr_api.models import Candidate, Criterion, Interview, Job, Scorecard, Stage
from kadr_api.services import authz, screening
from kadr_api.services.applications import display_name, is_anonymous

MAX_COMPARED = 4
QUOTE_LIMIT = 280
RECOMMENDATIONS = ("strong_yes", "yes", "no", "strong_no")


def _quote(item: dict[str, Any]) -> str | None:
    evidence = item.get("evidence") or []
    first = evidence[0] if evidence and isinstance(evidence[0], dict) else {}
    text = str(first.get("quote") or "").strip()
    return text[:QUOTE_LIMIT] or None


async def compare(ctx: Ctx, job: Job, application_ids: list[str]) -> dict[str, Any]:
    ids = list(dict.fromkeys(i.strip() for i in application_ids if i.strip()))
    if not 2 <= len(ids) <= MAX_COMPARED:
        raise ProblemError(
            422, "validation-error", f"choose two to {MAX_COMPARED} applications to compare"
        )
    criteria = list(
        (
            await ctx.session.scalars(
                select(Criterion)
                .where(Criterion.job_id == job.id, Criterion.suggested.is_(False))
                .order_by(Criterion.position, Criterion.id)
            )
        ).all()
    )
    columns = []
    for application_id in ids:
        app, owner, access = await authz.load_application(ctx, application_id)
        if owner.id != job.id:
            raise ProblemError(422, "validation-error", "every application must belong to this job")
        stage = await ctx.session.get(Stage, app.stage_id)
        anonymous = await is_anonymous(ctx, app, stage)
        candidate = await ctx.session.get(Candidate, app.candidate_id)
        result = await screening.current_result(ctx, app.id)
        judged = {
            str(item.get("criterion_id")): item
            for item in (screening.shown_criteria(result, candidate, anonymous) if result else [])
            if isinstance(item, dict)
        }
        verdicts = {}
        met = {"must": 0, "nice": 0}
        for criterion in criteria:
            item = judged.get(criterion.id)
            verdict = str(item.get("verdict") or "unknown") if item else "unknown"
            verdicts[criterion.id] = {"verdict": verdict, "quote": _quote(item) if item else None}
            if verdict == "met" and criterion.kind in met:
                met[criterion.kind] += 1
        panel: dict[str, Any] | None = None
        if access.allows(Action.APPLICATION_MOVE):
            meetings = (
                await ctx.session.scalars(
                    select(Interview).where(
                        Interview.application_id == app.id, Interview.status != "cancelled"
                    )
                )
            ).all()
            cards = (
                await ctx.session.scalars(
                    select(Scorecard).where(Scorecard.application_id == app.id)
                )
            ).all()
            panel = {
                "interviews": len(meetings),
                "scorecards": len(cards),
                "expected": sum(len(m.interviewers) for m in meetings),
                "recommendations": {
                    key: sum(1 for card in cards if card.recommendation == key)
                    for key in RECOMMENDATIONS
                },
            }
        columns.append(
            {
                "application_id": app.id,
                "display_name": display_name(app, candidate, anonymous, ctx.locale),
                "anonymous": anonymous,
                "status": app.status,
                "stage": {
                    "id": stage.id,
                    "name": stage.name,
                    "name_en": stage.name_en,
                    "category": stage.category,
                }
                if stage
                else None,
                "band": (result.override_band or result.band) if result else app.band,
                "screening_status": app.screening_status,
                "needs_review": app.needs_review,
                "knockout_flags": len(app.knockout_flags or []),
                "source": {"type": app.source_type, "channel": app.source_channel},
                "applied_at": app.applied_at,
                "days_in_pipeline": max((ctx.now - app.applied_at).days, 0),
                "days_in_stage": max((ctx.now - app.stage_entered_at).days, 0),
                "met": met,
                "verdicts": verdicts,
                "panel": panel,
            }
        )
    return {
        "job": {"id": job.id, "title": job.title, "title_en": job.title_en},
        "criteria": [
            {"id": c.id, "text": c.text, "kind": c.kind, "weight": c.weight} for c in criteria
        ],
        "totals": {
            "must": sum(1 for c in criteria if c.kind == "must"),
            "nice": sum(1 for c in criteria if c.kind == "nice"),
        },
        "candidates": columns,
        "max": MAX_COMPARED,
    }
