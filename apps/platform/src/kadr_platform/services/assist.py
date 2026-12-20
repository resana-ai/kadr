import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit
from kadr_platform.agentic import assist as desk_work
from kadr_platform.errors import ProblemError, invalid
from kadr_platform.models import AiCall, User
from kadr_platform.runtime import Runtime
from kadr_platform.services import ai, billing

ASSIST = desk_work.ASSIST
CLASSIFY = desk_work.CLASSIFY
RATE_PER_MINUTE = 60
CACHE_SECONDS = 900
CONTEXT_BYTES = 16_000
MODEL = "resana-fast"
CORE = "core"
BILLED_CORE = "platform"


def fingerprint(kind: str, request: dict[str, Any]) -> str:
    canonical = json.dumps(
        {key: value for key, value in request.items() if key != "refresh"},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(f"{kind}|{canonical}".encode()).hexdigest()


def check(kind: str, request: dict[str, Any]) -> None:
    labels = [str(label["value"]) for label in request.get("labels") or []]
    if len(set(labels)) != len(labels):
        raise invalid("every label value is given once", field="labels")
    if kind == CLASSIFY:
        ids = [str(item["id"]) for item in request.get("items") or []]
        if len(set(ids)) != len(ids):
            raise invalid("every item id is given once", field="items")
        return
    context = json.dumps(
        request.get("context") or {}, ensure_ascii=False, separators=(",", ":"), default=str
    )
    if len(context.encode()) > CONTEXT_BYTES:
        raise ProblemError(
            413,
            "payload_too_large",
            f"context is larger than {CONTEXT_BYTES} bytes; send what the page shows, not more",
            limit=CONTEXT_BYTES,
        )
    if request.get("task") == "classify" and not labels:
        raise invalid("labels are required when task is classify", field="labels")


async def _meter(
    session: AsyncSession,
    desk: desk_work.Desk,
    *,
    org_id: str,
    product: str,
    prompt: str,
    source: str,
) -> None:
    if not desk.calls and desk.failure is None:
        return
    last = desk.calls[-1] if desk.calls else None
    tokens_in = sum(int(getattr(call, "input_tokens", 0) or 0) for call in desk.calls)
    tokens_out = sum(int(getattr(call, "output_tokens", 0) or 0) for call in desk.calls)
    session.add(
        AiCall(
            id=new_id("aic"),
            org_id=org_id,
            product=product,
            prompt_id=prompt[:120],
            prompt_version=1,
            provider=str(getattr(last, "provider", "") or "")[:40],
            model=str(getattr(last, "model", "") or "")[:120],
            status=("ok" if source == "model" else desk.failure or "unavailable")[:20],
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            latency_ms=sum(int(getattr(call, "latency_ms", 0) or 0) for call in desk.calls),
            cost_usd=sum(float(getattr(call, "cost_usd", 0.0) or 0.0) for call in desk.calls),
            masked_entities=len(desk.masker.mapping),
            error=desk.error,
            created_at=datetime.now(UTC),
        )
    )
    if desk.calls:
        await billing.record_usage(
            session,
            org_id=org_id,
            product=product,
            unit="ai_requests",
            quantity=len(desk.calls),
            key=None,
        )
        await billing.record_usage(
            session,
            org_id=org_id,
            product=product,
            unit="ai_tokens",
            quantity=tokens_in + tokens_out,
            key=None,
        )


async def _blocked(session: AsyncSession, rt: Runtime, org_id: str, product: str) -> str | None:
    if not getattr(rt.llm, "configured", False):
        return "off"
    if not await ai.has_budget(session, org_id, product):
        return "budget"
    return None


async def respond(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    kind: str,
    request: dict[str, Any],
) -> dict[str, Any]:
    check(kind, request)
    allowed, retry = await rt.limiter.hit(
        f"ai-{kind}:{user.id}", limit=RATE_PER_MINUTE, window_seconds=60
    )
    if not allowed:
        raise ProblemError(
            429,
            "rate_limited",
            f"too many requests to the assistant; try again in {retry} seconds",
            retry_after=retry,
        )
    key = f"ai:{kind}:{org_id}:{user.id}:{fingerprint(kind, request)}"
    if not request.get("refresh"):
        cached = await rt.cache.get(key)
        if isinstance(cached, dict):
            return {**cached, "cached": True}
    product = str(request["product"])
    billed = BILLED_CORE if product == CORE else product
    task = str(request.get("task") or CLASSIFY)
    external = getattr(rt.llm, "any_external", None)
    desk = desk_work.Desk(
        llm=rt.llm,
        masker=ai.Masker.new(),
        mask=rt.settings.ai_pii_masking and (bool(external()) if callable(external) else True),
        blocked=await _blocked(session, rt, org_id, billed),
        budget=rt.settings.ai_assist_budget_seconds,
        tags=(
            f"product:{product}",
            f"feature:{kind}",
            f"surface:{request['surface']}",
            f"org:{org_id}",
        ),
        end_user=org_id,
        prefer=MODEL,
    )
    await session.commit()
    state = await desk_work.answer(kind, request, desk)
    source = state["source"]
    body: dict[str, Any] = {
        **state["body"],
        "source": source,
        "model": str(desk.calls[-1].model) if source == "model" and desk.calls else None,
    }
    if kind == ASSIST:
        body["generated_at"] = datetime.now(UTC).isoformat()
    await _meter(
        session,
        desk,
        org_id=org_id,
        product=billed,
        prompt=f"resana/{kind}/{task}" if kind == ASSIST else f"resana/{kind}",
        source=source,
    )
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action=f"ai.{kind}",
        meta={"product": product, "surface": request["surface"], "task": task, "source": source},
    )
    if source == "model":
        await rt.cache.set(key, body, ttl_seconds=CACHE_SECONDS)
    return {**body, "cached": False}
