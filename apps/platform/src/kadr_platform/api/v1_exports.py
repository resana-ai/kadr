from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from kadr_platform.deps import Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.models import User
from kadr_platform.services import exports, files

router = APIRouter(prefix="/platform/v1", tags=["exports"])

Format = Literal["xlsx", "csv", "pdf", "json"]


class ExportIn(BaseModel):
    dataset: str = Field(min_length=3, max_length=120)
    format: Format = "xlsx"
    arguments: dict[str, Any] = Field(default_factory=dict)
    locale: Literal["fa", "en"] | None = None
    calendar: Literal["jalali", "gregorian"] | None = None
    columns: list[str] = Field(default_factory=list, max_length=60)
    title: str | None = Field(default=None, max_length=200)

    def options(self) -> dict[str, Any]:
        return {"locale": self.locale, "calendar": self.calendar, "columns": self.columns}


class ScheduleIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    dataset: str = Field(min_length=3, max_length=120)
    format: Format = "xlsx"
    arguments: dict[str, Any] = Field(default_factory=dict)
    locale: Literal["fa", "en"] | None = None
    calendar: Literal["jalali", "gregorian"] | None = None
    cadence: Literal["daily", "weekly", "monthly"] = "weekly"
    weekday: int = Field(default=5, ge=0, le=6)
    day: int = Field(default=1, ge=1, le=31)
    hour: int = Field(default=8, ge=0, le=23)
    recipients: list[str] = Field(default_factory=list, max_length=20)
    enabled: bool = True

    def values(self) -> dict[str, Any]:
        data = self.model_dump(exclude={"locale", "calendar"})
        data["options"] = {"locale": self.locale, "calendar": self.calendar}
        return data


class SchedulePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    format: Format | None = None
    arguments: dict[str, Any] | None = None
    cadence: Literal["daily", "weekly", "monthly"] | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    day: int | None = Field(default=None, ge=1, le=31)
    hour: int | None = Field(default=None, ge=0, le=23)
    recipients: list[str] | None = Field(default=None, max_length=20)
    enabled: bool | None = None


def _user(who: Any) -> User:
    if who.user is None:
        raise ProblemError(403, "forbidden", "exports are made for a person")
    user: User = who.user
    return user


@router.get("/exports/datasets")
async def datasets(
    who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None, locale: str = "en"
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    items = await exports.catalog(session, rt, user=_user(who), org_id=org_id, locale=locale)
    return {"items": items}


@router.post("/exports", status_code=202)
async def create_export(
    body: ExportIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    job = await exports.create_job(
        session,
        rt,
        user=_user(who),
        org_id=org_id,
        dataset=body.dataset,
        fmt=body.format,
        arguments=body.arguments,
        options=body.options(),
        title=body.title,
        via=f"api:{who.client_id}"[:80],
    )
    return exports.view(rt, job)


@router.get("/exports")
async def list_exports(
    who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None, everyone: bool = False
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    rows = await exports.listing(session, user=_user(who), org_id=org_id, everyone=everyone)
    return {"items": [exports.view(rt, r, with_link=False) for r in rows]}


@router.get("/exports/{export_id}")
async def get_export(export_id: str, who: UserCaller, session: Db, rt: Rt) -> dict[str, Any]:
    return exports.view(rt, await exports.load(session, user=_user(who), job_id=export_id))


@router.get("/exports/{export_id}/download", response_model=None)
async def download_export(export_id: str, who: UserCaller, session: Db, rt: Rt) -> Response:
    job = await exports.load(session, user=_user(who), job_id=export_id)
    if job.status != "done" or not job.file_id:
        raise ProblemError(409, "not_ready", f"the export is {job.status}")
    return RedirectResponse(files.signed_url(rt, job.file_id, 300, download=True), 303)


@router.delete("/exports/{export_id}", status_code=204)
async def delete_export(export_id: str, who: UserCaller, session: Db, rt: Rt) -> Response:
    await exports.delete(session, rt, user=_user(who), job_id=export_id)
    return Response(status_code=204)


@router.get("/export-schedules")
async def list_schedules(who: UserCaller, session: Db, org: OrgHeader = None) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    rows = await exports.schedules(session, user=_user(who), org_id=org_id)
    return {"items": [exports.schedule_view(r) for r in rows]}


@router.post("/export-schedules", status_code=201)
async def create_schedule(
    body: ScheduleIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await exports.create_schedule(
        session, rt, user=_user(who), org_id=org_id, values=body.values()
    )
    return exports.schedule_view(row)


@router.patch("/export-schedules/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    body: SchedulePatch,
    who: UserCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    row = await exports.update_schedule(
        session,
        rt,
        user=_user(who),
        org_id=org_id,
        schedule_id=schedule_id,
        values=body.model_dump(exclude_unset=True),
    )
    return exports.schedule_view(row)


@router.delete("/export-schedules/{schedule_id}", status_code=204)
async def delete_schedule(
    schedule_id: str, who: UserCaller, session: Db, org: OrgHeader = None
) -> Response:
    org_id = await org_scope(session, who, org)
    await exports.delete_schedule(session, user=_user(who), org_id=org_id, schedule_id=schedule_id)
    return Response(status_code=204)


@router.post("/export-schedules/{schedule_id}/run", status_code=202)
async def run_schedule(
    schedule_id: str, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    job = await exports.run_schedule_now(
        session, rt, user=_user(who), org_id=org_id, schedule_id=schedule_id
    )
    return exports.view(rt, job)
