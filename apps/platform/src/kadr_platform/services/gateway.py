from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.jalali import gregorian_to_jalali, jalali_to_gregorian
from kadr_common.paths import segment
from kadr_platform.errors import ProblemError
from kadr_platform.models import Product
from kadr_platform.runtime import Runtime
from kadr_platform.services.oauth import PLATFORM_AUDIENCE

log = structlog.get_logger(__name__)

GATEWAY_CLIENT = "resana-core"
GATEWAY_TOKEN_TTL = 120

LABOR_LAW_PACKS: dict[int, dict[str, Any]] = {
    1404: {
        "revision": 1,
        "values": {
            "min_monthly_wage": 103_906_000,
            "housing_allowance": 9_000_000,
            "grocery_allowance": 22_000_000,
            "child_allowance_per_child": 7_166_000,
            "standard_weekly_hours": 44,
            "max_probation_months": 3,
            "insurance_employee_rate": 7,
            "insurance_employer_rate": 23,
        },
    },
    1405: {
        "revision": 1,
        "values": {
            "min_monthly_wage": 150_000_000,
            "housing_allowance": 12_000_000,
            "grocery_allowance": 30_000_000,
            "child_allowance_per_child": 15_000_000,
            "standard_weekly_hours": 44,
            "max_probation_months": 3,
            "insurance_employee_rate": 7,
            "insurance_employer_rate": 23,
        },
    },
}


async def gateway_token(rt: Runtime, product: str, scope: str) -> str:
    return await rt.keys.sign(
        {
            "sub": GATEWAY_CLIENT,
            "aud": [product, PLATFORM_AUDIENCE],
            "azp": GATEWAY_CLIENT,
            "client_id": GATEWAY_CLIENT,
            "resana_actor": "service",
            "product": "core",
            "scope": scope,
            "jti": new_id("gwy"),
        },
        GATEWAY_TOKEN_TTL,
    )


async def _target(session: AsyncSession, product: str, endpoint: str) -> tuple[str, str, str]:
    row = await session.get(Product, product)
    if row is None:
        raise ProblemError(404, "product_unavailable", f"{product} is not active on this platform")
    gateway = row.gateway or {}
    base, path = gateway.get("base_url"), gateway.get(endpoint)
    if not base or not path:
        raise ProblemError(404, "product_unavailable", f"{product} does not offer {endpoint}")
    access = "read" if endpoint == "hires" else "write"
    scope = gateway.get(f"{endpoint}_scope") or f"{product}.handoffs:{access}"
    return base.rstrip("/"), path, scope


def _result(response: httpx.Response, product: str) -> dict[str, Any]:
    if not response.is_success:
        raise ProblemError(502, "product_refused", f"{product} refused the request")
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ProblemError(502, "product_unavailable", f"{product} did not return a record")
    return data


async def fetch_hire(
    session: AsyncSession, rt: Runtime, *, product: str, ref_id: str, org_id: str
) -> dict[str, Any] | None:
    reference = segment(ref_id)
    if reference is None:
        return None
    base, path, scope = await _target(session, product, "hires")
    if path.count("{ref}") != 1 or "{ref}" not in path.split("/"):
        raise ProblemError(502, "product_unavailable", f"{product} has no hire record route")
    url = base + path.replace("{ref}", reference)
    token = await gateway_token(rt, product, scope)
    try:
        res = await rt.http.get(
            url,
            headers={"Authorization": f"Bearer {token}", "X-Resana-Org": org_id},
            follow_redirects=False,
            timeout=rt.settings.product_gateway_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        log.warning("gateway.unreachable", product=product, error=repr(exc))
        raise ProblemError(502, "product_unreachable", f"{product} did not answer") from exc
    if res.status_code == 404:
        return None
    return _result(res, product)


async def handoff(
    session: AsyncSession,
    rt: Runtime,
    *,
    product: str,
    payload: dict[str, Any],
    org_id: str | None,
) -> dict[str, Any]:
    base, path, scope = await _target(session, product, "handoffs")
    token = await gateway_token(rt, product, scope)
    headers = {"Authorization": f"Bearer {token}"}
    if org_id:
        headers["X-Resana-Org"] = org_id
    try:
        res = await rt.http.post(
            base + path,
            json=payload,
            headers=headers,
            follow_redirects=False,
            timeout=rt.settings.product_gateway_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise ProblemError(502, "product_unreachable", f"{product} did not answer") from exc
    return _result(res, product)


def jalali_year(day: date) -> int:
    return gregorian_to_jalali(day).year


def labor_law_pack(*, as_of: date | None = None, year: int | None = None) -> dict[str, Any] | None:
    today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    wanted = year or jalali_year(as_of or today)
    if wanted not in LABOR_LAW_PACKS:
        known = [y for y in LABOR_LAW_PACKS if y <= wanted]
        if not known:
            return None
        wanted = max(known)
    pack = LABOR_LAW_PACKS[wanted]
    start = jalali_to_gregorian(wanted, 1, 1)
    return {
        "year": wanted,
        "version": f"{wanted}.{pack['revision']}",
        "revision": pack["revision"],
        "values": dict(pack["values"]),
        "effective_from": start.isoformat(),
        "source_ref": f"resana-labor-law:{wanted}:r{pack['revision']} (illustrative values; "
        "production publishes the reviewed annual pack)",
    }
