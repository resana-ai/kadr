import json
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import select

from kadr_platform.api.v1_copilot import (
    AutomationIn,
    AutomationPatch,
    DecisionIn,
    RunIn,
    SettingsIn,
)
from kadr_platform.errors import ProblemError
from kadr_platform.models import Product
from kadr_platform.services import automations, copilot, orgs, skills, team
from kadr_platform.web.core import Visit, check_csrf, redirect, render

router = APIRouter(include_in_schema=False)

EXAMPLES = ("example_job", "example_onboarding", "example_pipeline", "example_referrals")
PRODUCT_EXAMPLES = {
    "kadr": "example_job",
    "pazira": "example_onboarding",
    "moaref": "example_referrals",
    "fori": "example_fori",
}
PRODUCT_NAMES = {
    "kadr": ("Kadr", "کادر"),
    "pazira": ("Pazira", "پذیرا"),
    "moaref": ("Moaref", "معرف"),
    "fori": ("Fori", "فوری"),
    "ahanroba": ("Ahanroba", "آهن‌ربا"),
    "niroo": ("Niroo", "نیرو"),
    "tavan": ("Tavan", "توان"),
    "sohbat": ("Sohbat", "صحبت"),
    "tik": ("Tik", "تیک"),
    "vaght": ("Vaght", "وقت"),
    "shafaf": ("Shafaf", "شفاف"),
}
STATUSES = ("running", "waiting_approval", "done", "failed")
CLASSES = ("read", "write", "outward", "critical")
MODEL_KEYS = (
    ("resana-chat", "model_balanced"),
    ("resana-reasoning", "model_deep"),
    ("resana-fast", "model_fast"),
)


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


def _examples(source: str) -> list[str]:
    first = PRODUCT_EXAMPLES.get(source)
    keys = [first] if first else []
    keys += [k for k in EXAMPLES if k != first]
    return keys[:4]


@router.get("/copilot", response_model=None)
async def page(
    v: Visit,
    org: str = "",
    source: Annotated[str, Query(alias="from")] = "",
    goal: str = "",
    agent: str = "",
    skill: str = "",
) -> Response:
    if v.user is None:
        query = v.request.url.query
        target = f"/copilot?{query}" if query else "/copilot"
        return redirect(v, f"/signin?{urlencode({'next': target})}")
    mine = await orgs.my_orgs(v.session, v.me.id)
    if not mine:
        return render(
            v,
            "copilot.html",
            orgs=[],
            org=None,
            settings=None,
            runs=[],
            products=[],
            product_names={},
        )
    org_id = await _org(v, org or None)
    current = next(o for o in mine if str(o["id"]) == org_id)
    config = await copilot.settings_for(v.session, org_id)
    runs = await copilot.recent(v.session, org_id=org_id, user=v.me)
    products = [
        {
            "id": p.id,
            "name": p.name_fa if v.t.locale == "fa" else p.name_en,
            "tools": len(p.actions),
            "actions": sorted((p.actions or {}).items()),
        }
        for p in (await v.session.scalars(select(Product).order_by(Product.id))).all()
        if p.actions and (p.gateway or {}).get("base_url")
    ]
    role = await copilot.role_in(v.session, org_id, v.me.id)
    reachable = {str(p["id"]) for p in products}
    specialists = [
        a
        for a in await team.listing(v.session, org_id, v.t.locale)
        if a["enabled"] and (a["read_only"] or not a["products"] or set(a["products"]) & reachable)
    ]
    playbooks = [s for s in await skills.listing(v.session, org_id, v.t.locale) if s["enabled"]]
    return render(
        v,
        "copilot.html",
        orgs=mine,
        org=current,
        can_configure=role in copilot.ADMIN_ROLES,
        settings=copilot.settings_view(config),
        settings_json=json.dumps(copilot.settings_view(config), ensure_ascii=False),
        runs=[copilot.view(r) for r in runs[:8]],
        products=products,
        examples=[v.t(f"copilot.{key}") for key in _examples(source)],
        came_from=PRODUCT_NAMES[source][1 if v.t.locale == "fa" else 0]
        if source in PRODUCT_NAMES
        else None,
        preset_goal=" ".join(goal.split())[:2000],
        preset_agent=agent if any(a["slug"] == agent for a in specialists) else "",
        preset_skill=skill if any(s["slug"] == skill for s in playbooks) else "",
        team_agents=[{"slug": a["slug"], "name": a["name"]} for a in specialists],
        team_skills=[{"slug": s["slug"], "name": s["name"]} for s in playbooks],
        agent_names={a["slug"]: a["name"] for a in specialists},
        skill_names={s["slug"]: s["name"] for s in playbooks},
        autonomy_label=v.t(f"copilot.autonomy_{config.autonomy}"),
        product_names={p["id"]: p["name"] for p in products},
        status_labels={s: v.t(f"copilot.status_{s}") for s in STATUSES},
        class_labels={c: v.t(f"copilot.class_{c}") for c in CLASSES},
        automations=[
            automations.view(a, v.t.locale) for a in await automations.listing(v.session, org_id)
        ],
        automation_catalog=automations.catalog(v.t.locale),
        models=[
            {"id": m, "name": v.t(f"copilot.{key}"), "hint": v.t(f"copilot.{key}_hint")}
            for m, key in MODEL_KEYS
        ],
    )


@router.post("/copilot/api/runs", response_model=None)
async def start(request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    try:
        body = RunIn.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(422, "validation_error", "describe the goal in a few words") from exc
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    run = await copilot.start(
        v.session,
        v.rt,
        org_id=org_id,
        user=v.me,
        goal=body.goal,
        locale=body.locale,
        agent=body.agent,
        skill=body.skill,
    )
    return _json(await copilot.detail(v.session, run), 202)


@router.get("/copilot/api/runs/{run_id}", response_model=None)
async def get_run(run_id: str, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    return _json(await copilot.detail(v.session, await copilot.load(v.session, run_id, v.me)))


@router.post("/copilot/api/runs/{run_id}/decisions", response_model=None)
async def decide(run_id: str, request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    body = DecisionIn.model_validate(await _body(request))
    run = await copilot.load(v.session, run_id, v.me)
    run = await copilot.decide(
        v.session, v.rt, run=run, user=v.me, approval_id=body.approval_id, decision=body.decision
    )
    return _json(await copilot.detail(v.session, run), 202)


@router.get("/copilot/api/briefing", response_model=None)
async def briefing(v: Visit, org: str = "", refresh: bool = False) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    org_id = await _org(v, org or None)
    view = await copilot.briefing(
        v.session, v.rt, user=v.me, org_id=org_id, locale=v.t.locale, refresh=refresh
    )
    return _json(view)


@router.post("/copilot/api/settings", response_model=None)
async def save(request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    values = SettingsIn.model_validate(raw).model_dump(exclude_unset=True)
    row = await copilot.save_settings(v.session, org_id=org_id, user=v.me, values=values)
    await v.session.commit()
    return _json(copilot.settings_view(row))


@router.post("/copilot/api/automations", response_model=None)
async def create_automation(request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    try:
        body = AutomationIn.model_validate(raw)
    except ValidationError as exc:
        raise ProblemError(422, "validation_error", "name, trigger and instruction") from exc
    row = await automations.create(v.session, org_id=org_id, user=v.me, values=body.model_dump())
    await v.session.commit()
    return _json(automations.view(row, v.t.locale), 201)


@router.patch("/copilot/api/automations/{automation_id}", response_model=None)
async def update_automation(automation_id: str, request: Request, v: Visit) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    values = AutomationPatch.model_validate(raw).model_dump(exclude_unset=True)
    row = await automations.update(
        v.session, org_id=org_id, user=v.me, automation_id=automation_id, values=values
    )
    await v.session.commit()
    return _json(automations.view(row, v.t.locale))


@router.delete("/copilot/api/automations/{automation_id}", response_model=None)
async def delete_automation(
    automation_id: str, request: Request, v: Visit, org: str = ""
) -> Response:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    org_id = await _org(v, org or None)
    await automations.delete(v.session, org_id=org_id, user=v.me, automation_id=automation_id)
    await v.session.commit()
    return Response(status_code=204)
