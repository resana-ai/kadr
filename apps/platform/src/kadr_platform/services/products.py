from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_platform.errors import forbidden, invalid
from kadr_platform.models import Org, Plan, Product
from kadr_platform.services import billing


def _scopes(raw: Any, product: str) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        raise invalid("scopes must be a list")
    out = []
    for item in raw:
        name = str(item.get("name") if isinstance(item, dict) else item)
        if not name.startswith(f"{product}."):
            raise invalid(f"scope {name} must start with {product}.")
        out.append(
            {
                "name": name,
                "description_fa": str(item.get("description_fa", name))
                if isinstance(item, dict)
                else name,
                "description_en": str(item.get("description_en", name))
                if isinstance(item, dict)
                else name,
                "staff_only": "true"
                if isinstance(item, dict) and item.get("staff_only") is True
                else "false",
            }
        )
    return out


def _limits(raw: Any) -> dict[str, dict[str, str]]:
    if not isinstance(raw, dict):
        raise invalid("limits must map a limit key to its labels")
    out = {}
    for key, spec in raw.items():
        if not isinstance(spec, dict) or spec.get("kind", "count") not in ("count", "flag"):
            raise invalid(f"limit {key} needs fa/en labels and a kind of count or flag")
        out[str(key)] = {
            "fa": str(spec.get("fa") or key),
            "en": str(spec.get("en") or key),
            "kind": str(spec.get("kind", "count")),
            "unit": str(spec.get("unit") or ""),
        }
    return out


ACTION_CLASSES = ("read", "write", "outward", "critical")
GATEWAY_KEYS = ("base_url", "hires", "handoffs", "mcp", "hires_scope", "handoffs_scope")


def _gateway(raw: Any, product: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise invalid("gateway must map an endpoint name to a URL or path")
    out = {str(k): str(v) for k, v in raw.items() if k in GATEWAY_KEYS and v}
    base = out.get("base_url", "")
    if base and not base.startswith(("http://", "https://")):
        raise invalid("gateway.base_url must be an http(s) URL")
    for key in ("hires", "handoffs"):
        if key in out and not out[key].startswith("/"):
            raise invalid(f"gateway.{key} must be a path that starts with /")
    for key in ("hires_scope", "handoffs_scope"):
        if key in out and not out[key].startswith(f"{product}."):
            raise invalid(f"gateway.{key} must be one of the product's own scopes")
    return out


def _actions(raw: Any, product: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise invalid("actions must map an action name to its authority class")
    out: dict[str, str] = {}
    for name, cls in raw.items():
        if cls not in ACTION_CLASSES:
            raise invalid(f"action {name} needs a class of read, write, outward or critical")
        out[str(name).removeprefix(f"{product}.")] = str(cls)
    return out


async def register(
    session: AsyncSession,
    *,
    product_id: str,
    client_id: str,
    client_product: str | None,
    manifest: dict[str, Any],
) -> Product:
    if client_product != product_id:
        raise forbidden("a product can only register its own manifest")
    scopes = _scopes(manifest.get("scopes") or [], product_id)
    names = {s["name"] for s in scopes}
    agent_scopes = [str(s) for s in manifest.get("agent_scopes") or []]
    if not set(agent_scopes) <= names:
        raise invalid("agent_scopes must be a subset of scopes")
    product = await session.get(Product, product_id)
    if product is None:
        product = Product(
            id=product_id, service_client_id=client_id, name_fa=product_id, name_en=product_id
        )
        session.add(product)
    product.name_fa = str(manifest.get("name_fa") or product_id)
    product.name_en = str(manifest.get("name_en") or product_id)
    product.app_url = manifest.get("app_url")
    product.service_client_id = client_id
    product.scopes = scopes
    product.agent_scopes = agent_scopes
    product.roles = [str(r) for r in manifest.get("roles") or []]
    product.webhook_events = [str(e) for e in manifest.get("webhook_events") or []]
    product.event_topics = [str(t) for t in manifest.get("event_topics") or []]
    product.status_map = {str(k): str(v) for k, v in (manifest.get("status_map") or {}).items()}
    product.limits = _limits(manifest.get("limits") or {})
    product.dsr = bool(manifest.get("dsr", True))
    product.gateway = _gateway(manifest.get("gateway"), product_id)
    product.actions = _actions(manifest.get("actions"), product_id)
    await session.flush()
    for position, spec in enumerate(manifest.get("plans") or []):
        plan_id = str(spec["id"])
        if not plan_id.startswith(f"{product_id}-"):
            raise invalid(f"plan ids must start with {product_id}-")
        if await session.get(Plan, plan_id) is not None:
            continue
        session.add(
            Plan(
                id=plan_id,
                product=product_id,
                name_fa=str(spec.get("name_fa") or plan_id),
                name_en=str(spec.get("name_en") or plan_id),
                description_fa=spec.get("description_fa"),
                description_en=spec.get("description_en"),
                price_month_irr=int(spec.get("price_month_irr") or 0),
                price_year_irr=int(spec.get("price_year_irr") or 0),
                limits={
                    str(k): (None if v is None else int(v))
                    for k, v in (spec.get("limits") or {}).items()
                },
                position=int(spec.get("position", position)),
                is_default=bool(spec.get("default")),
                public=bool(spec.get("public", True)),
            )
        )
    await session.flush()
    for org_id in (await session.scalars(select(Org.id).where(Org.deleted_at.is_(None)))).all():
        await billing.ensure_default_subscriptions(session, org_id)
    return product


async def catalog(session: AsyncSession) -> list[Product]:
    return list((await session.scalars(select(Product).order_by(Product.id))).all())
