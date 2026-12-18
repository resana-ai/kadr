import statistics
from datetime import timedelta
from typing import Any

import httpx
import structlog
from sqlalchemy import select

from kadr_api.context import Ctx
from kadr_api.domain import money
from kadr_api.domain.lifecycle import OfferStatus
from kadr_api.domain.offer_steps import needed, parse_steps, position
from kadr_api.domain.permissions import Action
from kadr_api.models import Application, Job, Offer
from kadr_api.services import authz
from kadr_api.services.crypto import unseal
from kadr_api.services.org import members_by_id, settings_dict
from kadr_common.text import compact_key

log = structlog.get_logger(__name__)

LOOK_BACK = timedelta(days=730)
MIN_OFFERS = 3
MONTHLY = {"monthly": 1.0, "yearly": 1 / 12, "annual": 1 / 12}


def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=4.0)


def job_range(job: Job) -> tuple[int | None, int | None]:
    if job.salary_currency != "IRR":
        return None, None
    factor = MONTHLY.get(job.salary_period)
    if factor is None:
        return None, None
    low, high = job.salary_min, job.salary_max
    return (
        None if low is None else round(low * factor),
        None if high is None else round(high * factor),
    )


async def company_offers(ctx: Ctx, job: Job, *, skip: str | None = None) -> list[int]:
    titles = {compact_key(t) for t in (job.title, job.title_en) if t}
    rows = (
        await ctx.session.execute(
            select(Offer, Job)
            .join(Job, Job.id == Offer.job_id)
            .where(
                Offer.status == OfferStatus.ACCEPTED,
                Offer.created_at >= ctx.now - LOOK_BACK,
            )
            .limit(2000)
        )
    ).all()
    out = []
    for offer, other in rows:
        if offer.id == skip:
            continue
        if not titles & {compact_key(t) for t in (other.title, other.title_en) if t}:
            continue
        pay = unseal(offer.tenant_id, offer.compensation_enc)
        if pay.get("currency", "IRR") == "IRR" and pay.get("period", "monthly") == "monthly":
            out.append(int(pay["amount"]))
    return out


async def market(ctx: Ctx, job: Job) -> dict[str, Any]:
    base = ctx.settings.shafaf_api_url
    if not base:
        return {"status": "not_connected"}
    if not (await settings_dict(ctx)).get("pay_statistics", True):
        return {"status": "off"}
    try:
        async with http_client() as client:
            for title in dict.fromkeys(t for t in (job.title, job.title_en) if t):
                res = await client.get(
                    f"{base.rstrip('/')}/v1/salaries", params={"role": title, "pay": "net"}
                )
                if res.status_code == 404:
                    continue
                res.raise_for_status()
                body = res.json()
                band = body.get("p50_range")
                if body.get("status") != "ok" or not band or band.get("currency") != "IRR":
                    return {"status": "too_little_data"}
                role = body.get("role") or {}
                return {
                    "status": "ok",
                    "min": int(band["min"]),
                    "max": int(band["max"]),
                    "role": role.get("title_fa") or role.get("name_fa") or title,
                    "role_en": role.get("title_en") or role.get("name_en"),
                    "answers": body.get("n_bucket"),
                    "as_of": body.get("published_at"),
                    "url": body.get("url"),
                }
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.info("pay.market_unavailable", error=type(exc).__name__)
        return {"status": "unavailable"}
    return {"status": "unknown_role"}


async def check(ctx: Ctx, app: Application, job: Job, amount: int) -> dict[str, Any]:
    await authz.ensure_job(ctx, job, Action.OFFER_AMOUNT_VIEW, app)
    low, high = job_range(job)
    paid = await company_offers(ctx, job)
    middle = round(statistics.median(paid)) if len(paid) >= MIN_OFFERS else None
    outside = await market(ctx, job)
    if outside["status"] == "ok":
        outside["relation"] = position(amount, outside["min"], outside["max"])
    steps = needed(
        parse_steps((await settings_dict(ctx)).get("offer_approval_steps")), amount, low, high
    )
    active = {k for k, m in (await members_by_id(ctx)).items() if m.active}
    return {
        "amount": amount,
        "in_words": money.rials_in_words(amount, amount, "month"),
        "warning": money.warning(amount // money.RIALS, "month", ctx.settings.pay_limits_toman),
        "job": {"min": low, "max": high, "relation": position(amount, low, high)}
        if low is not None or high is not None
        else None,
        "company": {"count": len(paid), "median": middle, "enough": middle is not None},
        "market": outside,
        "steps": [
            {
                "name": s.name,
                "when": s.when,
                "no_active_approver": not any(i in active for i in s.approver_ids),
            }
            for s in steps
        ],
    }
