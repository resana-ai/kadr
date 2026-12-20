import json
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import ValidationError
from sqlalchemy import select

from kadr_platform.api.v1_exports import ExportIn, ScheduleIn, SchedulePatch
from kadr_platform.errors import ProblemError
from kadr_platform.models import Membership, User
from kadr_platform.services import exports, files, orgs
from kadr_platform.web.core import Visit, check_csrf, redirect, render

router = APIRouter(include_in_schema=False)

UI_KEYS = (
    "export",
    "exporting",
    "schedule",
    "save_schedule",
    "download",
    "delete",
    "run_now",
    "queued",
    "running",
    "done",
    "failed",
    "expired",
    "rows",
    "no_exports",
    "no_schedules",
    "confirm_delete",
    "confirm_delete_schedule",
    "daily",
    "weekly",
    "monthly",
    "every_day",
    "every_week",
    "every_month",
    "at",
    "next_run",
    "enabled",
    "any",
    "yes",
    "no",
    "saved",
    "error",
    "pick_dataset",
    "fill_in",
)
WEEKDAYS = (0, 1, 2, 3, 4, 5, 6)


def _json(data: dict[str, Any], status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


async def _body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except ValueError as exc:
        raise ProblemError(422, "validation_error", "the body must be JSON") from exc
    if not isinstance(data, dict):
        raise ProblemError(422, "validation_error", "the body must be a JSON object")
    return data


async def _org(v: Any, org_id: str | None) -> str:
    mine = await orgs.my_orgs(v.session, v.me.id)
    ids = [str(o["id"]) for o in mine]
    if org_id and org_id in ids:
        return org_id
    if not org_id and ids:
        return ids[0]
    raise ProblemError(404, "not_found", "organization not found")


@router.get("/exports", response_model=None)
async def page(v: Visit, org: str = "", job: str = "", dataset: str = "") -> Response:
    if v.user is None:
        query = v.request.url.query
        target = f"/exports?{query}" if query else "/exports"
        return redirect(v, f"/signin?{urlencode({'next': target})}")
    mine = await orgs.my_orgs(v.session, v.me.id)
    if not mine:
        return render(v, "exports.html", org=None, orgs=[], data_json="{}")
    org_id = await _org(v, org or None)
    current = next(o for o in mine if str(o["id"]) == org_id)
    items = await exports.catalog(v.session, v.rt, user=v.me, org_id=org_id, locale=v.t.locale)
    jobs = await exports.listing(v.session, user=v.me, org_id=org_id)
    plans = await exports.schedules(v.session, user=v.me, org_id=org_id)
    people = (
        await v.session.execute(
            select(User.id, User.name, User.email)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org_id, User.disabled_at.is_(None))
            .order_by(User.name)
        )
    ).all()
    data = {
        "org": org_id,
        "me": v.me.id,
        "lang": v.t.locale,
        "datasets": items,
        "jobs": [exports.view(v.rt, j, with_link=False) for j in jobs],
        "schedules": [exports.schedule_view(s) for s in plans],
        "members": [{"id": i, "name": n, "email": e} for i, n, e in people],
        "focus": job,
        "preset": dataset,
        "weekdays": [v.t(f"exports.weekday_{d}") for d in WEEKDAYS],
        "t": {key: v.t(f"exports.{key}") for key in UI_KEYS},
    }
    return render(
        v,
        "exports.html",
        org=current,
        orgs=mine,
        data_json=json.dumps(data, ensure_ascii=False, default=str).replace("<", "\\u003c"),
    )


@router.post("/exports/api/jobs", response_model=None)
async def create(request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.pop("org_id", "") or "") or None)
    try:
        body = ExportIn.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(422, "validation_error", "choose what to export and a format") from exc
    job = await exports.create_job(
        v.session,
        v.rt,
        user=v.me,
        org_id=org_id,
        dataset=body.dataset,
        fmt=body.format,
        arguments=body.arguments,
        options=body.options(),
        title=body.title,
        via="web",
    )
    return _json(exports.view(v.rt, job, with_link=False), 202)


@router.get("/exports/api/jobs/{job_id}", response_model=None)
async def status(job_id: str, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    job = await exports.load(v.session, user=v.me, job_id=job_id)
    return _json(exports.view(v.rt, job, with_link=False))


@router.delete("/exports/api/jobs/{job_id}", response_model=None)
async def remove(job_id: str, request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    await exports.delete(v.session, v.rt, user=v.me, job_id=job_id)
    return Response(status_code=204)


@router.get("/exports/{job_id}/download", response_model=None)
async def download(job_id: str, v: Visit) -> Response:
    if v.user is None:
        return redirect(v, f"/signin?{urlencode({'next': f'/exports?job={job_id}'})}")
    job = await exports.load(v.session, user=v.me, job_id=job_id)
    if job.status != "done" or not job.file_id:
        raise ProblemError(409, "not_ready", f"the export is {job.status}")
    return RedirectResponse(files.signed_url(v.rt, job.file_id, 300, download=True), 303)


@router.post("/exports/api/schedules", response_model=None)
async def create_schedule(request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.pop("org_id", "") or "") or None)
    try:
        body = ScheduleIn.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(422, "validation_error", "check the schedule's fields") from exc
    row = await exports.create_schedule(
        v.session, v.rt, user=v.me, org_id=org_id, values=body.values()
    )
    return _json(exports.schedule_view(row), 201)


@router.patch("/exports/api/schedules/{schedule_id}", response_model=None)
async def update_schedule(schedule_id: str, request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.pop("org_id", "") or "") or None)
    values = SchedulePatch.model_validate(raw).model_dump(exclude_unset=True)
    row = await exports.update_schedule(
        v.session, v.rt, user=v.me, org_id=org_id, schedule_id=schedule_id, values=values
    )
    return _json(exports.schedule_view(row))


@router.delete("/exports/api/schedules/{schedule_id}", response_model=None)
async def delete_schedule(schedule_id: str, request: Request, v: Visit, org: str = "") -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    org_id = await _org(v, org or None)
    await exports.delete_schedule(v.session, user=v.me, org_id=org_id, schedule_id=schedule_id)
    return Response(status_code=204)


@router.post("/exports/api/schedules/{schedule_id}/run", response_model=None)
async def run_schedule(schedule_id: str, request: Request, v: Visit, org: str = "") -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    org_id = await _org(v, org or None)
    job = await exports.run_schedule_now(
        v.session, v.rt, user=v.me, org_id=org_id, schedule_id=schedule_id
    )
    return _json(exports.view(v.rt, job, with_link=False), 202)
