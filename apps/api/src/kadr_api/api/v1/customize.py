from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from kadr_api.api.common import Limit
from kadr_api.context import Ctx, get_ctx
from kadr_api.domain.automations import RuleSpec
from kadr_api.domain.custom_fields import FieldSpec
from kadr_api.domain.messaging import render
from kadr_api.domain.permissions import Action
from kadr_api.domain.report_specs import FIXED_GROUPS, ReportSpec
from kadr_api.errors import not_found
from kadr_api.security import AppsRead, AppsWrite, JobsRead, JobsWrite, ReportsRead
from kadr_api.services import authz, automation, fields, report_builder
from kadr_api.services.messaging import find_template, preview_context

router = APIRouter(prefix="/v1")


async def reader(principal: JobsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def writer(principal: JobsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def apps_reader(principal: AppsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def apps_writer(principal: AppsWrite, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


async def reports_ctx(principal: ReportsRead, ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx


Reader = Annotated[Ctx, Depends(reader)]
Writer = Annotated[Ctx, Depends(writer)]
AppsReader = Annotated[Ctx, Depends(apps_reader)]
AppsWriter = Annotated[Ctx, Depends(apps_writer)]
Reports = Annotated[Ctx, Depends(reports_ctx)]


class SentenceIn(BaseModel):
    sentence: str = Field(min_length=6, max_length=1000)
    job_id: str | None = None


class RuleTryIn(BaseModel):
    rule: RuleSpec
    days: int = Field(default=90, ge=7, le=365)


class RuleTestIn(BaseModel):
    application_id: str


@router.get("/automation-rules", tags=["automations"])
async def list_rules(
    ctx: Reader, stage_id: str | None = None, job_id: str | None = None, scope: str = "all"
) -> dict[str, Any]:
    return {
        "items": await automation.list_rules(ctx, stage_id=stage_id, job_id=job_id, scope=scope)
    }


@router.get("/automation-rules/options", tags=["automations"])
async def rule_options(ctx: Reader, job_id: str | None = None) -> dict[str, Any]:
    return await automation.options(ctx, job_id)


@router.post("/automation-rules", status_code=201, tags=["automations"])
async def create_rule(body: RuleSpec, ctx: Writer) -> dict[str, Any]:
    return automation.rule_view(await automation.save_rule(ctx, body))


@router.post("/automation-rules/write", tags=["automations"])
async def write_rule(body: SentenceIn, ctx: Writer) -> dict[str, Any]:
    return await automation.write_from_sentence(ctx, body.sentence, body.job_id)


@router.post("/automation-rules/try", tags=["automations"])
async def try_rule(body: RuleTryIn, ctx: Writer) -> dict[str, Any]:
    return await automation.try_on_past(ctx, body.rule, body.days)


@router.patch("/automation-rules/{rule_id}", tags=["automations"])
async def patch_rule(rule_id: str, body: RuleSpec, ctx: Writer) -> dict[str, Any]:
    row = await automation.get_rule(ctx, rule_id, manage=True)
    return automation.rule_view(await automation.save_rule(ctx, body, row))


@router.delete("/automation-rules/{rule_id}", status_code=204, tags=["automations"])
async def delete_rule(rule_id: str, ctx: Writer) -> Response:
    await automation.delete_rule(ctx, await automation.get_rule(ctx, rule_id, manage=True))
    return Response(status_code=204)


@router.post("/automation-rules/{rule_id}/test", tags=["automations"])
async def test_rule(rule_id: str, body: RuleTestIn, ctx: Writer) -> dict[str, Any]:
    row = await automation.get_rule(ctx, rule_id, manage=True)
    app, job, _ = await authz.load_application(ctx, body.application_id, Action.MESSAGE_SEND)
    if row.job_id and app.job_id != row.job_id:
        raise not_found("application")
    context = await preview_context(ctx, app)
    previews: list[dict[str, Any]] = []
    for action in row.actions:
        if action.get("type") not in ("send_message", "invite_to_schedule"):
            previews.append({"action": action.get("type"), "recipients": [job.owner_id]})
            continue
        for channel in action.get("channels", ["email"]):
            text = action.get("body")
            if not text:
                tpl = await find_template(
                    ctx,
                    str(action.get("template_kind", "custom")),
                    channel,
                    app.locale,
                    template_id=action.get("template_id"),
                )
                text = tpl.body if tpl else None
            previews.append(
                {
                    "action": action.get("type"),
                    "channel": channel,
                    "body": render(text, context, strict=False) if text else None,
                }
            )
    return {"dry_run": True, "sent": False, "previews": previews}


@router.get("/automation-runs", tags=["automations"])
async def rule_runs(
    ctx: AppsReader,
    rule_id: str | None = None,
    job_id: str | None = None,
    application_id: str | None = None,
    limit: Limit = 50,
) -> dict[str, Any]:
    return {
        "items": await automation.history(
            ctx, rule_id=rule_id, job_id=job_id, application_id=application_id, limit=limit
        )
    }


@router.get("/custom-fields", tags=["custom fields"])
async def list_fields(
    ctx: Reader, job_id: str | None = None, inactive: bool = False, scope: str = "all"
) -> dict[str, Any]:
    if job_id:
        await authz.load_job(ctx, job_id)
    rows = await fields.fields_for(ctx, job_id, inactive=inactive, only_org=scope == "org")
    return {"items": [fields.field_view(r) for r in rows]}


@router.post("/custom-fields", status_code=201, tags=["custom fields"])
async def create_field(body: FieldSpec, ctx: Writer) -> dict[str, Any]:
    return fields.field_view(await fields.save_field(ctx, body))


@router.post("/custom-fields/write", tags=["custom fields"])
async def write_fields(body: SentenceIn, ctx: Writer) -> dict[str, Any]:
    await fields.ensure_manage(ctx, body.job_id)
    return await fields.suggest(ctx, body.sentence)


@router.get("/custom-fields/proposed", tags=["custom fields"])
async def proposed_values(
    ctx: AppsReader, job_id: str | None = None, limit: Limit = 50
) -> dict[str, Any]:
    return {"items": await fields.proposed(ctx, job_id, limit)}


@router.patch("/custom-fields/{field_id}", tags=["custom fields"])
async def patch_field(field_id: str, body: FieldSpec, ctx: Writer) -> dict[str, Any]:
    row = await fields.get_field(ctx, field_id)
    await fields.ensure_manage(ctx, row.job_id)
    return fields.field_view(await fields.save_field(ctx, body, row))


@router.get("/applications/{application_id}/fields", tags=["custom fields"])
async def application_fields(application_id: str, ctx: AppsReader) -> dict[str, Any]:
    app, _, access = await authz.load_application(ctx, application_id)
    return {
        "items": await fields.values_view(ctx, app),
        "can_edit": access.allows(Action.COLLABORATE),
    }


class ValueIn(BaseModel):
    value: str | float | bool | None = None


@router.put("/applications/{application_id}/fields/{field_id}", tags=["custom fields"])
async def set_field(
    application_id: str, field_id: str, body: ValueIn, ctx: AppsWriter
) -> dict[str, Any]:
    app, _, _ = await authz.load_application(ctx, application_id, Action.COLLABORATE)
    await fields.set_value(ctx, app, await fields.get_field(ctx, field_id), body.value)
    await ctx.session.flush()
    return {"items": await fields.values_view(ctx, app), "can_edit": True}


@router.post("/applications/{application_id}/fields/read", tags=["custom fields"])
async def read_fields(application_id: str, ctx: AppsWriter) -> dict[str, Any]:
    app, _, _ = await authz.load_application(ctx, application_id, Action.COLLABORATE)
    result = await fields.read_resume(ctx, app)
    await ctx.session.flush()
    return {**result, "items": await fields.values_view(ctx, app)}


class ReportIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    spec: ReportSpec
    shared: bool = False
    sentence: str | None = Field(default=None, max_length=1000)


@router.get("/report-builder/options", tags=["reports"])
async def report_options(ctx: Reports) -> dict[str, Any]:
    known = await report_builder.field_keys(ctx)
    return {
        "groups": list(FIXED_GROUPS),
        "fields": [
            {
                "key": k,
                "label": f.label,
                "label_en": f.label_en,
                "kind": f.kind,
                "options": f.options,
            }
            for k, f in known.items()
        ],
    }


@router.post("/report-builder/run", tags=["reports"])
async def run_report(body: ReportSpec, ctx: Reports) -> dict[str, Any]:
    return await report_builder.run(ctx, body)


@router.post("/report-builder/write", tags=["reports"])
async def write_report(body: SentenceIn, ctx: Reports) -> dict[str, Any]:
    return await report_builder.write_from_sentence(ctx, body.sentence)


@router.post("/report-builder/csv", tags=["reports"])
async def report_csv(body: ReportSpec, ctx: Reports) -> Response:
    result = await report_builder.run(ctx, body)
    ctx.audit("report.exported", "report-builder", {"rows": len(result["rows"])})
    return Response(
        report_builder.to_csv(result, ctx.locale),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kadr-report.csv"'},
    )


@router.get("/saved-reports", tags=["reports"])
async def saved_reports(ctx: Reports) -> dict[str, Any]:
    return {"items": await report_builder.list_reports(ctx)}


@router.post("/saved-reports", status_code=201, tags=["reports"])
async def create_report(body: ReportIn, ctx: Reports) -> dict[str, Any]:
    row = await report_builder.save_report(ctx, **_saved(body))
    return report_builder.report_view(row, ctx.principal.sub)


@router.put("/saved-reports/{report_id}", tags=["reports"])
async def update_report(report_id: str, body: ReportIn, ctx: Reports) -> dict[str, Any]:
    row = await report_builder.get_report(ctx, report_id, edit=True)
    row = await report_builder.save_report(ctx, **_saved(body), row=row)
    return report_builder.report_view(row, ctx.principal.sub)


@router.delete("/saved-reports/{report_id}", status_code=204, tags=["reports"])
async def delete_report(report_id: str, ctx: Reports) -> Response:
    await ctx.session.delete(await report_builder.get_report(ctx, report_id, edit=True))
    return Response(status_code=204)


def _saved(body: ReportIn) -> dict[str, Any]:
    return {
        "name": body.name.strip(),
        "spec": body.spec,
        "shared": body.shared,
        "sentence": body.sentence,
    }
