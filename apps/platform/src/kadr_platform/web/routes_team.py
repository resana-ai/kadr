import json
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import select

from kadr_platform.api.v1_team import (
    AgentIn,
    AgentPatch,
    ConnectorIn,
    ConnectorPatch,
    SkillIn,
    SkillPatch,
)
from kadr_platform.errors import ProblemError
from kadr_platform.models import Product
from kadr_platform.services import copilot, mcp_connectors, mcp_gateway, orgs, skills, team
from kadr_platform.web.core import Visit, check_csrf, redirect, render

router = APIRouter(include_in_schema=False)

TABS = ("agents", "skills", "connectors")
PRODUCT_NAMES = {
    "kadr": ("Kadr", "کادر"),
    "pazira": ("Pazira", "پذیرا"),
    "moaref": ("Moaref", "معرف"),
    "fori": ("Fori", "فوری"),
    "ahanroba": ("Ahanroba", "آهن‌ربا"),
    "niroo": ("Niroo", "نیرو"),
    "resana": ("Resana", "رسانا"),
}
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


def _name(product: str, locale: str, connectors: dict[str, str]) -> str:
    if product in PRODUCT_NAMES:
        return PRODUCT_NAMES[product][1 if locale == "fa" else 0]
    return connectors.get(product, product)


@router.get("/agents", response_model=None)
async def page(v: Visit, org: str = "", tab: str = "agents") -> Response:
    if v.user is None:
        query = v.request.url.query
        target = f"/agents?{query}" if query else "/agents"
        return redirect(v, f"/signin?{urlencode({'next': target})}")
    mine = await orgs.my_orgs(v.session, v.me.id)
    if not mine:
        return render(v, "team.html", orgs=[], org=None, tab="agents")
    org_id = await _org(v, org or None)
    current = next(o for o in mine if str(o["id"]) == org_id)
    locale = v.t.locale
    role = await copilot.role_in(v.session, org_id, v.me.id)
    connectors = await mcp_connectors.listing(v.session, org_id)
    labels = {row.slug: row.name for row in connectors}
    registered = [
        p.id
        for p in (await v.session.scalars(select(Product).order_by(Product.id))).all()
        if p.actions and (p.gateway or {}).get("base_url")
    ]
    scopes = [*registered, mcp_gateway.LOCAL, *(row.slug for row in connectors if row.enabled)]
    agents = await team.listing(v.session, org_id, locale)
    for agent in agents:
        agent["product_names"] = [_name(p, locale, labels) for p in agent["products"]]
        agent["reachable"] = bool(
            agent["read_only"] or not agent["products"] or set(agent["products"]) & set(scopes)
        )
    playbooks = await skills.listing(v.session, org_id, locale)
    for playbook in playbooks:
        playbook["product_names"] = [_name(p, locale, labels) for p in playbook["products"]]
    return render(
        v,
        "team.html",
        orgs=mine,
        org=current,
        tab=tab if tab in TABS else "agents",
        can_configure=role in copilot.ADMIN_ROLES,
        agents=agents,
        skills=playbooks,
        connectors=[mcp_connectors.view(row) for row in connectors],
        scopes=[{"id": s, "name": _name(s, locale, labels)} for s in scopes],
        skill_options=[{"slug": s["slug"], "name": s["name"]} for s in playbooks],
        models=[{"id": m, "name": v.t(f"copilot.{key}")} for m, key in MODEL_KEYS],
        limits_json=json.dumps(
            {
                "agents": team.MAX_CUSTOM,
                "skills": skills.MAX_CUSTOM,
                "connectors": mcp_connectors.MAX_CONNECTORS,
            }
        ),
    )


def _guard(v: Any, request: Request) -> Response | None:
    if v.user is None:
        return _json({"title": "sign in"}, 401)
    check_csrf(v, request.headers.get("x-csrf-token"))
    return None


def _parse(model: Any, raw: dict[str, Any], hint: str) -> Any:
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        field = ".".join(str(part) for part in first.get("loc", ()))
        raise ProblemError(422, "validation_error", f"{field}: {first.get('msg', hint)}") from exc


@router.post("/agents/api/skills", response_model=None)
async def create_skill(request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    body = _parse(SkillIn, raw, "name, description and instructions")
    skill = await skills.create(v.session, org_id=org_id, user=v.me, values=body.model_dump())
    await v.session.commit()
    return _json(skills.view(skill, v.t.locale), 201)


@router.patch("/agents/api/skills/{slug}", response_model=None)
async def update_skill(slug: str, request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    values = _parse(SkillPatch, raw, "check the fields").model_dump(exclude_unset=True)
    skill = await skills.update(v.session, org_id=org_id, user=v.me, slug=slug, values=values)
    await v.session.commit()
    return _json(skills.view(skill, v.t.locale))


@router.delete("/agents/api/skills/{slug}", response_model=None)
async def delete_skill(slug: str, request: Request, v: Visit, org: str = "") -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    org_id = await _org(v, org or None)
    await skills.delete(v.session, org_id=org_id, user=v.me, slug=slug)
    await v.session.commit()
    return Response(status_code=204)


@router.post("/agents/api/agents", response_model=None)
async def create_agent(request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    body = _parse(AgentIn, raw, "name, description and instructions")
    agent = await team.create(v.session, org_id=org_id, user=v.me, values=body.model_dump())
    await v.session.commit()
    return _json(team.view(agent, v.t.locale), 201)


@router.patch("/agents/api/agents/{slug}", response_model=None)
async def update_agent(slug: str, request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    values = _parse(AgentPatch, raw, "check the fields").model_dump(exclude_unset=True)
    agent = await team.update(v.session, org_id=org_id, user=v.me, slug=slug, values=values)
    await v.session.commit()
    return _json(team.view(agent, v.t.locale))


@router.delete("/agents/api/agents/{slug}", response_model=None)
async def delete_agent(slug: str, request: Request, v: Visit, org: str = "") -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    org_id = await _org(v, org or None)
    await team.delete(v.session, org_id=org_id, user=v.me, slug=slug)
    await v.session.commit()
    return Response(status_code=204)


@router.post("/agents/api/connectors", response_model=None)
async def create_connector(request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    body = _parse(ConnectorIn, raw, "name, slug and address")
    row = await mcp_connectors.create(
        v.session, v.rt, org_id=org_id, user=v.me, values=body.model_dump()
    )
    row = await mcp_connectors.refresh(v.session, v.rt, row)
    await v.session.commit()
    return _json(mcp_connectors.view(row), 201)


@router.patch("/agents/api/connectors/{slug}", response_model=None)
async def update_connector(slug: str, request: Request, v: Visit) -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    raw = await _body(request)
    org_id = await _org(v, str(raw.get("org_id") or "") or None)
    values = _parse(ConnectorPatch, raw, "check the fields").model_dump(exclude_unset=True)
    row = await mcp_connectors.update(
        v.session, v.rt, org_id=org_id, user=v.me, slug=slug, values=values
    )
    await v.session.commit()
    return _json(mcp_connectors.view(row))


@router.post("/agents/api/connectors/{slug}/refresh", response_model=None)
async def refresh_connector(slug: str, request: Request, v: Visit, org: str = "") -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    org_id = await _org(v, org or None)
    await mcp_connectors._admin(v.session, org_id, v.me)
    row = await mcp_connectors.find(v.session, org_id, slug)
    if row is None:
        raise ProblemError(404, "not_found", "connector not found")
    row = await mcp_connectors.refresh(v.session, v.rt, row)
    await v.session.commit()
    return _json(mcp_connectors.view(row))


@router.delete("/agents/api/connectors/{slug}", response_model=None)
async def delete_connector(slug: str, request: Request, v: Visit, org: str = "") -> Response:
    if (denied := _guard(v, request)) is not None:
        return denied
    org_id = await _org(v, org or None)
    await mcp_connectors.delete(v.session, org_id=org_id, user=v.me, slug=slug)
    await v.session.commit()
    return Response(status_code=204)
