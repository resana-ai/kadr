import inspect
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Annotated, Any, get_args, get_origin
from urllib.parse import quote

import httpx
from fastapi import Request
from fastapi.routing import APIRoute
from mcp.server.mcpserver import Context
from pydantic import BaseModel, BeforeValidator, Field, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo
from pydantic.json_schema import SkipJsonSchema

from kadr_api.api.v1 import (
    applications,
    candidates,
    customize,
    hiring_help,
    interviews,
    jobs,
    me,
    messages,
    offers,
    org_tools,
    publications,
    review,
)
from kadr_api.api.v1 import settings as settings_routes
from kadr_api.context import Ctx
from kadr_api.domain import money
from kadr_api.errors import ProblemError
from kadr_api.mcp.holding import hold, nobody_asked
from kadr_api.mcp.needed import decides, left_out
from kadr_api.mcp.rows import Rows, RowsFrom
from kadr_api.mcp.server import TOOL_CLASSES, TOOL_SCOPES, explained, run_tool, server, state
from kadr_api.services import applications as applications_service
from kadr_api.services import authz

ROUTERS = (
    applications,
    candidates,
    customize,
    hiring_help,
    interviews,
    jobs,
    me,
    messages,
    offers,
    org_tools,
    publications,
    review,
    settings_routes,
)
IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$"
PATH_PART = re.compile(r"{(\w+)}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MOBILE = re.compile(r"(?<!\d)(?:\+98|0098|0)9\d{9}(?!\d)")
HIDDEN = frozenset(
    {
        "address",
        "contact",
        "download_url",
        "email",
        "emails",
        "file_id",
        "core_file_id",
        "links",
        "mobile",
        "national_id",
        "phone",
        "phones",
        "portal_url",
        "recipient",
        "secret",
        "token",
        "upload_url",
    }
)
QUERY_NAMES = {"start": "from", "end": "to"}
MOST_ROWS = 20
MOST_ASKED = 100
MOST_NESTED = 50
MOST_TEXT = 4000


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    route: str | dict[str, str]
    kind: str
    scope: str
    description: str
    page: str = ""
    undo: str = ""
    choice: str = "part"
    query: tuple[str, ...] = ()
    update: str = ""
    current: str = ""
    check: str = ""
    fixed: Mapping[str, Any] = field(default_factory=dict)
    reveals: tuple[str, ...] = ()
    tells: bool = False
    pay: Mapping[str, str] = field(default_factory=dict)
    pay_kind: str = "month"
    page_choice: str = ""

    @property
    def routes(self) -> list[str]:
        found = list(self.route.values()) if isinstance(self.route, dict) else [self.route]
        return [*found, *([self.update] if self.update else [])]


def shape(route: str) -> str:
    return PATH_PART.sub("{}", route)


@cache
def api_routes() -> dict[str, APIRoute]:
    found: dict[str, APIRoute] = {}
    for module in ROUTERS:
        for route in module.router.routes:
            if isinstance(route, APIRoute):
                for method in route.methods or ():
                    found[shape(f"{method} {route.path.removeprefix('/v1')}")] = route
    return found


def body_type(route: APIRoute) -> Any:
    hints = inspect.signature(route.endpoint, eval_str=True).parameters
    return hints["body"].annotation if "body" in hints else None


def is_model(kind: Any) -> bool:
    return isinstance(kind, type) and issubclass(kind, BaseModel)


def _optional(annotation: Any) -> Any:
    return annotation if type(None) in get_args(annotation) else annotation | None


def _field_type(info: FieldInfo, required: bool) -> tuple[Any, Any]:
    kind = Annotated[(info.annotation, *info.metadata)] if info.metadata else info.annotation
    if required:
        return kind, inspect.Parameter.empty
    default = info.get_default(call_default_factory=True)
    note = "" if default in (None, [], {}) or info.is_required() else f"default: {default}"
    return Annotated[_optional(kind), Field(description=note or None)], None


def _query_type(annotation: Any) -> Any:
    if get_origin(annotation) is Annotated:
        return get_args(annotation)[0]
    return annotation


def _id_text(value: Any) -> Any:
    return str(value) if isinstance(value, int) else value


def reached(action: Action, route: APIRoute, known: Mapping[str, Any]) -> dict[str, Any]:
    if action.kind != "read":
        return {}
    found: dict[str, Any] = {"rows_from": (RowsFrom | None, None)}
    if "cursor" in inspect.signature(route.endpoint).parameters and "cursor" not in known:
        found["cursor"] = (str | None, None)
    return found


def answered(res: httpx.Response, call: Call, first: int | None, show: Any) -> dict[str, Any]:
    if not res.content:
        return {}
    raw = res.json()
    rows = Rows(first, MOST_ROWS, int(call.query.get("limit") or 0))
    data = show(raw, rows)
    out = data if isinstance(data, dict) else {"items": data}
    out |= rows.told()
    if isinstance(raw, dict) and raw.get("next_cursor"):
        out["next_cursor"] = raw["next_cursor"]
        out["more"] = "There are more rows: call again with cursor set to next_cursor."
    return out


def parameters(action: Action) -> dict[str, tuple[Any, Any]]:
    known = api_routes()
    empty = inspect.Parameter.empty
    found: dict[str, tuple[Any, Any]] = {}
    ids = Annotated[str, BeforeValidator(_id_text), Field(pattern=IDENTIFIER)]
    several = isinstance(action.route, dict)
    if isinstance(action.route, dict):
        found[action.choice] = (
            Annotated[str, Field(description="one of: " + ", ".join(action.route), max_length=60)],
            empty,
        )
    names = [PATH_PART.findall(r) for r in action.routes[: None if several else 1]]
    for name in dict.fromkeys(n for part in names for n in part):
        needed = all(name in part for part in names)
        found[name] = (ids, empty) if needed else (ids | None, None)
    if action.update:
        for name in PATH_PART.findall(action.update):
            found.setdefault(name, (ids | None, None))
    first = known[shape(action.routes[0])]
    if action.page_choice and isinstance(action.route, dict):
        first = known[shape(action.route[action.page_choice])]
    for name in action.query:
        spec = inspect.signature(first.endpoint, eval_str=True).parameters[name]
        kind = _query_type(spec.annotation)
        found[name] = (kind, empty) if spec.default is empty else (_optional(kind), None)
    body = body_type(first)
    if several and any(body_type(known[shape(r)]) is not None for r in action.routes):
        same = {repr(body_type(known[shape(r)])) for r in action.routes}
        if len(same) > 1 or not is_model(body):
            found["values"] = (dict[str, Any] | list[dict[str, Any]] | None, None)
            found |= reached(action, first, found)
            return found
    if is_model(body):
        for name, info in body.model_fields.items():
            if name in found or name in action.fixed:
                continue
            method = action.routes[0].split(" ", 1)[0]
            needed = decides(info, method, action.kind) and not action.update
            found[name] = _field_type(info, needed)
    elif body is not None:
        found["values"] = (body, empty)
    found |= reached(action, first, found)
    return dict(sorted(found.items(), key=lambda item: item[1][1] is not empty))


PAY_NOTES = {
    "month": "Pay for one month in whole toman: 25 million toman is 25000000.",
    "ad": "What the ad cost in whole toman: 2 million toman is 2000000. A free ad is 0.",
}


def with_toman(action: Action, found: dict[str, tuple[Any, Any]]) -> dict[str, tuple[Any, Any]]:
    hidden: Any = SkipJsonSchema
    for name, offered in action.pay.items():
        kind, _ = found.pop(name)
        note = Field(description=PAY_NOTES[action.pay_kind])
        found[offered] = (Annotated[money.Toman | None, note], None)
        found[name] = (hidden[_optional(kind)], None)
    return found


def read_pay(action: Action, values: Mapping[str, Any]) -> dict[str, Any]:
    given = dict(values)
    limits = state.app.state.settings.pay_limits_toman
    for name, offered in action.pay.items():
        toman = given.pop(offered, None)
        old = _plain(given.get(name))
        if toman is not None:
            if old is not None:
                raise ProblemError(422, "validation-error", f"Send only {offered} for this amount")
            rials = toman * money.RIALS
            given[name] = {"amount": rials, "currency": "IRR"} if name == "salary" else rials
        elif isinstance(old, dict):
            toman = old["amount"] // money.RIALS if old.get("currency", "IRR") == "IRR" else None
        elif old is not None:
            toman = int(old) // money.RIALS
        try:
            money.ensure_plausible(toman or None, action.pay_kind, limits)
        except money.ImplausiblePayError as exc:
            raise ProblemError(422, "validation-error", str(exc)) from exc
    return given


def _plain(value: Any) -> Any:
    return TypeAdapter(Any).dump_python(value, mode="json")


def _clean_text(text: str) -> str:
    text = MOBILE.sub("[phone]", EMAIL.sub("[email]", text))
    return text if len(text) <= MOST_TEXT else text[:MOST_TEXT] + "…"


def shown(
    value: Any, rows: Rows, reveals: tuple[str, ...] = (), depth: int = 0, name: str = ""
) -> Any:
    if isinstance(value, dict):
        return {
            k: v if k in reveals else shown(v, rows, reveals, depth + 1, f"{name}.{k}".strip("."))
            for k, v in value.items()
            if k in reveals or k not in HIDDEN
        }
    if isinstance(value, list):
        most = MOST_ROWS if depth <= 1 else MOST_NESTED
        part = rows.cut(name or "items", value, most)
        return [shown(v, rows, reveals, depth + 1, name) for v in part]
    if isinstance(value, str):
        return _clean_text(value)
    return value


def fill(path: str, values: Mapping[str, Any]) -> str:
    def one(match: re.Match[str]) -> str:
        value = str(values.get(match[1]) or "")
        if not re.fullmatch(IDENTIFIER, value):
            raise ProblemError(422, "validation-error", f"{match[1]} is needed")
        return quote(value, safe="")

    return PATH_PART.sub(one, path)


def page_link(action: Action, values: Mapping[str, Any]) -> str | None:
    if not action.page:
        return None
    for name in PATH_PART.findall(action.page):
        if not values.get(name):
            return None
    return f"{state.app.state.settings.public_base_url.rstrip('/')}{fill(action.page, values)}"


async def request(
    app: Any,
    headers: Mapping[str, str],
    method: str,
    path: str,
    *,
    query: Mapping[str, Any] | None = None,
    body: Any = None,
    tag: str | None = None,
) -> httpx.Response:
    sent = {k: v for k, v in headers.items() if v}
    if tag:
        sent["If-Match"] = tag
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://kadr") as client:
        return await client.request(
            method, f"/v1{path}", params=dict(query or {}), json=body, headers=sent, timeout=60
        )


def caller_headers(request_in: Any) -> dict[str, str]:
    given = getattr(request_in, "headers", {}) or {}
    query = getattr(request_in, "query_params", {}) or {}
    return {
        "Authorization": given.get("authorization", ""),
        "X-Resana-Org": given.get("x-resana-org") or query.get("org") or "",
        "Accept-Language": given.get("accept-language", ""),
    }


def problem(res: httpx.Response) -> dict[str, Any]:
    try:
        data = res.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    detail = data.get("detail") or data.get("title") or "Kadr could not do this; nothing changed"
    out = {"type": data.get("type"), "status": res.status_code, "detail": detail}
    for name in ("errors", "required_scope", "current_version", "limit", "upgrade_url"):
        if data.get(name) is not None:
            out[name] = data[name]
    return {"error": {k: v for k, v in out.items() if v is not None}}


def needs_tag(route: APIRoute) -> bool:
    return "if_match" in inspect.signature(route.endpoint).parameters


async def current_tag(headers: Mapping[str, str], path: str) -> str | None:
    res = await request(state.app, headers, "GET", path)
    return res.headers.get("etag") if res.is_success else None


async def _overlay(
    action: Action, headers: Mapping[str, str], item_id: str, body: dict[str, Any], model: Any
) -> dict[str, Any] | httpx.Response:
    res = await request(state.app, headers, "GET", action.current)
    if not res.is_success:
        return res
    rows = res.json().get("items") or []
    row = next((r for r in rows if str(r.get("id")) == item_id), None)
    if row is None:
        raise ProblemError(404, "not-found", "there is no item with this id")
    kept = {k: row[k] for k in model.model_fields if row.get(k) is not None}
    return {**kept, **body}


@dataclass(frozen=True, slots=True)
class Call:
    method: str
    path: str
    query: dict[str, Any]
    body: Any
    tagged: bool


async def prepare(
    action: Action, headers: Mapping[str, str], values: dict[str, Any]
) -> Call | httpx.Response:
    key = action.routes[0]
    if isinstance(action.route, dict):
        chosen = action.route.get(str(values.get(action.choice)))
        if chosen is None:
            raise ProblemError(
                422, "validation-error", f"{action.choice} is one of: {', '.join(action.route)}"
            )
        key = chosen
    item_id = ""
    if action.update:
        item_id = str(values.get(PATH_PART.findall(action.update)[-1]) or "")
        key = action.update if item_id else key
    route = api_routes()[shape(key)]
    method, path = key.split(" ", 1)
    query = {QUERY_NAMES.get(n, n): _plain(values[n]) for n in action.query if n in values}
    names = inspect.signature(route.endpoint).parameters
    if "limit" in names:
        query["limit"] = MOST_ROWS if "cursor" in names else MOST_ASKED
    if "cursor" in names and values.get("cursor"):
        query["cursor"] = values["cursor"]
    model = body_type(route)
    body: Any = None
    if "values" in values and model is not None:
        adapter: TypeAdapter[Any] = TypeAdapter(model)
        parsed = adapter.validate_python(values["values"])
        for index, item in enumerate(parsed if isinstance(parsed, list) else [parsed], start=1):
            if isinstance(item, BaseModel):
                explicit = item.model_dump(exclude_unset=True)
                if missing := left_out(type(item), explicit, method, action.kind, action.pay):
                    prefix = f"Item {index}: " if isinstance(parsed, list) else ""
                    raise ProblemError(422, "validation-error", prefix + missing)
        body = adapter.dump_python(parsed, mode="json", exclude_unset=True)
    elif is_model(model):
        given = {k: v for k, v in values.items() if k in model.model_fields}
        body = {**_plain(given), **action.fixed}
        if item_id and action.current:
            merged = await _overlay(action, headers, item_id, body, model)
            if isinstance(merged, httpx.Response):
                return merged
            body = merged
        if missing := left_out(model, body, method, action.kind, action.pay):
            raise ProblemError(422, "validation-error", missing)
        model.model_validate(body)
    elif model is not None:
        raise ProblemError(422, "validation-error", "values is needed")
    return Call(method, fill(path, values), query, body, needs_tag(route))


def _hold(
    action: Action, c: Ctx, call: Call, tag: str | None, values: Mapping[str, Any]
) -> dict[str, Any]:
    known = action.page and all(values.get(n) for n in PATH_PART.findall(action.page))
    return hold(
        c,
        action.name,
        (call.method, call.path),
        values,
        body=call.body,
        query=call.query,
        tag=tag,
        page=fill(action.page, values) if known else "",
    )


async def _must_ask(action: Action, call: Call, c: Ctx, values: Mapping[str, Any]) -> bool:
    if action.kind == "critical":
        return True
    if action.tells:
        return nobody_asked(c)
    if action.name == "undo_candidate_change" and call.path.endswith("/undo"):
        app, job, _ = await authz.load_application(c, str(values["application_id"]))
        return await applications_service.tells_applicant(c, app, job, app.previous_stage_id)
    return False


async def run_action(action: Action, ctx: Context, values: dict[str, Any]) -> dict[str, Any]:
    headers = caller_headers(ctx.request_context.request)
    given = {k: v for k, v in values.items() if v is not None}

    async def allowed(c: Ctx) -> dict[str, Any]:
        headers["X-Resana-Org"] = c.tenant
        return {}

    refused = await run_tool(ctx, action.name, allowed)
    if refused:
        return refused
    try:
        return await _act(action, ctx, headers, read_pay(action, given))
    except (ProblemError, ValidationError) as exc:
        return explained(exc)


async def _act(
    action: Action, ctx: Context, headers: Mapping[str, str], given: dict[str, Any]
) -> dict[str, Any]:
    scoped_page = action.page_choice and given.get(action.choice) == action.page_choice
    if action.page_choice:
        if not scoped_page and (set(action.query) | {"cursor"}) & given.keys():
            raise ProblemError(422, "validation-error", f"filters require {action.page_choice}")
        if scoped_page and given.get("rows_from") is not None:
            if given.get("cursor") is not None:
                raise ProblemError(422, "validation-error", "choose rows_from or cursor")
            given = {**given, "cursor": str(given["rows_from"] - 1)}
    call = await prepare(action, headers, given)
    if isinstance(call, httpx.Response):
        return problem(call)
    tag = await current_tag(headers, call.path) if call.tagged else None
    asks: list[bool] = []

    async def look(c: Ctx) -> dict[str, Any]:
        asks.append(await _must_ask(action, call, c, given))
        return {}

    refused = await run_tool(ctx, action.name, look) if action.kind != "read" else {}
    if refused:
        return refused
    if any(asks):
        if action.check and all(given.get(n) for n in PATH_PART.findall(action.check)):
            seen = await request(state.app, headers, "GET", fill(action.check, given))
            if not seen.is_success:
                return problem(seen)

        async def held(c: Ctx) -> dict[str, Any]:
            return _hold(action, c, call, tag, given)

        return await run_tool(ctx, action.name, held)
    res = await request(
        state.app, headers, call.method, call.path, query=call.query, body=call.body, tag=tag
    )
    page = page_link(action, given)
    if not res.is_success:
        return {**problem(res), **({"page": page} if page else {})}
    if scoped_page:
        data = dict(res.json())
        for item in data.get("items", []):
            item.pop("errors", None)
        out = dict(shown(data, Rows(None, MOST_ROWS), action.reveals))
        if data.get("next_cursor"):
            out["more"] = "Continue with the same filters and cursor set to next_cursor."
    else:
        out = answered(
            res, call, given.get("rows_from"), lambda raw, rows: shown(raw, rows, action.reveals)
        )
    if action.kind != "read":
        out = {"status": "done", "action": action.name, "result": out}
        if action.undo:
            out["undo"] = action.undo
    if page:
        out["page"] = page
    return out


async def confirm(
    app: Any, headers: Mapping[str, str], payload: Mapping[str, Any]
) -> httpx.Response:
    return await request(
        app,
        headers,
        payload["method"],
        payload["path"],
        query=payload.get("query"),
        body=payload.get("body"),
        tag=payload.get("tag"),
    )


def person_headers(request_in: Request, org: str) -> dict[str, str]:
    return {**caller_headers(request_in), "X-Resana-Org": org}


def register(action: Action) -> None:
    if action.name in TOOL_CLASSES:
        raise ValueError(f"{action.name} is already a tool")

    async def handler(ctx: Context, **values: Any) -> dict[str, Any]:
        return await run_action(action, ctx, values)

    keyword = inspect.Parameter.KEYWORD_ONLY
    signature = inspect.Signature(
        [
            inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context),
            *(
                inspect.Parameter(name, keyword, annotation=kind, default=default)
                for name, (kind, default) in with_toman(action, parameters(action)).items()
            ),
        ],
        return_annotation=dict[str, Any],
    )
    handler.__name__ = action.name
    handler.__annotations__ = {
        **{p.name: p.annotation for p in signature.parameters.values()},
        "return": dict[str, Any],
    }
    handler.__dict__["__signature__"] = signature
    TOOL_CLASSES[action.name] = action.kind
    TOOL_SCOPES[action.name] = action.scope
    tail = (
        " A person confirms it on the page this returns; nothing changes before that."
        if action.kind == "critical"
        else ""
    )
    server.add_tool(handler, name=action.name, description=action.description + tail)
