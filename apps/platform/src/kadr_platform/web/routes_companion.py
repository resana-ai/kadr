from typing import Annotated

from fastapi import APIRouter, Form
from fastapi.responses import Response
from sqlalchemy import select

from kadr_platform.companion import service as companion
from kadr_platform.errors import ProblemError
from kadr_platform.models import CompanionDevice, Org
from kadr_platform.services import orgs
from kadr_platform.web.core import Visit, Visitor, check_csrf, redirect, render

router = APIRouter(include_in_schema=False)
Text = Annotated[str, Form()]


def _gate(v: Visitor) -> Response | None:
    if v.user is None:
        return redirect(v, "/signin?next=/account/companion")
    return None


async def _page(v: Visitor, *, code: dict[str, object] | None = None, error: str = "") -> Response:
    memberships = [m for m in await orgs.my_orgs(v.session, v.me.id) if m.get("role")]
    rows = (
        await v.session.execute(
            select(CompanionDevice, Org)
            .join(Org, Org.id == CompanionDevice.org_id)
            .where(CompanionDevice.user_id == v.me.id, CompanionDevice.revoked_at.is_(None))
            .order_by(CompanionDevice.created_at.desc())
        )
    ).all()
    devices = [
        {
            "id": device.id,
            "name": device.name,
            "browser": " ".join(p for p in (device.browser, device.version) if p),
            "org": org.name,
            "online": companion.online(device),
            "last_seen_at": device.last_seen_at,
        }
        for device, org in rows
    ]
    return render(
        v,
        "account/companion.html",
        section="companion",
        orgs=memberships,
        devices=devices,
        code=code,
        error=error,
        core=str(v.request.base_url).rstrip("/"),
    )


@router.get("/account/companion", response_model=None)
async def page(v: Visit) -> Response:
    if gate := _gate(v):
        return gate
    return await _page(v)


@router.post("/account/companion/pair", response_model=None)
async def pair(v: Visit, csrf: Text, org_id: Text) -> Response:
    check_csrf(v, csrf)
    if gate := _gate(v):
        return gate
    mine = {m["id"] for m in await orgs.my_orgs(v.session, v.me.id) if m.get("role")}
    if org_id not in mine:
        return await _page(v, error=v.t("companion.not_member"))
    try:
        code = await companion.start_pairing(v.session, v.rt, org_id=org_id, user=v.me)
    except ProblemError as exc:
        return await _page(v, error=v.t("companion.too_many") if exc.status == 429 else exc.detail)
    return await _page(v, code=code)


@router.post("/account/companion/{device_id}/unpair", response_model=None)
async def unpair(device_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    if gate := _gate(v):
        return gate
    device = await v.session.get(CompanionDevice, device_id)
    if device is not None and device.user_id == v.me.id and device.revoked_at is None:
        await companion.revoke(v.session, device.org_id, device.id, actor=v.me)
    return redirect(v, "/account/companion")
