import json
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit, outbox
from kadr_platform.companion import adapters
from kadr_platform.crypto import numeric_code, random_token, token_hash
from kadr_platform.errors import ProblemError, conflict, forbidden, invalid, not_found
from kadr_platform.models import (
    Approval,
    CompanionDevice,
    CompanionPairing,
    CompanionSite,
    CompanionTask,
    Membership,
    Org,
    Product,
    User,
)
from kadr_platform.runtime import Runtime
from kadr_platform.services.orgs import MANAGERS, role_of

log = structlog.get_logger(__name__)

AGENT = "companion"
DEVICE_PREFIX = "rcd_"
PAIR_TTL = timedelta(minutes=10)
PAIRS_PER_HOUR = 12
PAIR_TRIES_PER_MINUTE = 10
CLAIM_LEASE = timedelta(minutes=5)
TASK_TTL_HOURS = 72
MAX_TTL_HOURS = 24 * 14
MAX_ATTEMPTS = 3
ONLINE_WINDOW = timedelta(minutes=5)
SEEN_EVERY = timedelta(seconds=45)
ATTENTION_WAIT = timedelta(minutes=1)
PAYLOAD_BYTES = 64_000
RESULT_BYTES = 512_000
PAGE = 20

KINDS = frozenset(
    {
        "publish_job",
        "remove_job",
        "sync_applicants",
        "capture_profile",
        "send_message",
        "fill_form",
    }
)
OPEN = ("queued", "claimed")
CLOSED = ("done", "failed", "cancelled", "expired")
PAGES = frozenset({"post_job", "applicants", "manage_jobs"})
ATTENTION = frozenset({"sign_in_required", "captcha", "page_unknown", "review_required"})

TOOLS: dict[str, frozenset[str]] = {
    "kadr": frozenset(
        {
            "list_open_roles",
            "get_job",
            "publish_job",
            "import_candidate",
            "import_applicants",
        }
    ),
    "ahanroba": frozenset({"list_pools", "search_talent", "import_talent", "add_to_pool"}),
    "moaref": frozenset(
        {"list_referable_jobs", "get_share_link", "list_my_share_links", "refer_candidate"}
    ),
    "fori": frozenset(
        {"list_branches", "list_branch_openings", "post_opening", "import_applicant"}
    ),
    "niroo": frozenset({"list_hires", "get_hire", "get_ad", "publish_ad", "import_candidate"}),
    "pazira": frozenset({"list_new_hires", "get_new_hire_form"}),
}


def _now() -> datetime:
    return datetime.now(UTC)


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, default=str).encode())


def _digits(code: str) -> str:
    return "".join(ch for ch in code if ch.isdigit())


def show_code(digits: str) -> str:
    return "-".join(digits[i : i + 3] for i in range(0, len(digits), 3))


async def start_pairing(
    session: AsyncSession, rt: Runtime, *, org_id: str, user: User
) -> dict[str, Any]:
    allowed, retry = await rt.limiter.hit(
        f"companion-pairing:{user.id}", limit=PAIRS_PER_HOUR, window_seconds=3600
    )
    if not allowed:
        raise ProblemError(429, "rate_limited", "too many pairing codes", retry_after=retry)
    now = _now()
    await session.execute(
        delete(CompanionPairing).where(
            (CompanionPairing.user_id == user.id) | (CompanionPairing.expires_at < now)
        )
    )
    digits = numeric_code(9)
    session.add(
        CompanionPairing(
            code_hash=token_hash(f"pair:{digits}"),
            org_id=org_id,
            user_id=user.id,
            created_at=now,
            expires_at=now + PAIR_TTL,
        )
    )
    return {"code": show_code(digits), "expires_at": now + PAIR_TTL}


async def pair(
    session: AsyncSession,
    rt: Runtime,
    *,
    code: str,
    name: str,
    browser: str,
    version: str,
    client: str,
) -> tuple[CompanionDevice, str]:
    allowed, retry = await rt.limiter.hit(
        f"companion-pair:{client}", limit=PAIR_TRIES_PER_MINUTE, window_seconds=60
    )
    if not allowed:
        raise ProblemError(429, "rate_limited", "too many attempts", retry_after=retry)
    now = _now()
    digits = _digits(code)
    taken = (
        await session.execute(
            update(CompanionPairing)
            .where(
                CompanionPairing.code_hash == token_hash(f"pair:{digits}"),
                CompanionPairing.used_at.is_(None),
                CompanionPairing.expires_at > now,
            )
            .values(used_at=now)
            .returning(CompanionPairing.org_id, CompanionPairing.user_id)
        )
    ).first()
    if len(digits) != 9 or taken is None:
        raise ProblemError(400, "pairing_code", "this pairing code is not valid or has expired")
    org_id, user_id = taken
    user = await session.get(User, user_id)
    if (
        user is None
        or user.disabled_at is not None
        or await role_of(session, org_id, user_id) is None
    ):
        raise ProblemError(400, "pairing_code", "this pairing code is not valid or has expired")
    token = DEVICE_PREFIX + random_token(32)
    device = CompanionDevice(
        id=new_id("cdv"),
        org_id=org_id,
        user_id=user_id,
        name=(name.strip() or "Browser")[:120],
        browser=browser.strip()[:60],
        version=version.strip()[:20],
        token_hash=token_hash(token),
        sites=[],
        created_at=now,
        last_seen_at=now,
    )
    session.add(device)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user_id},
        action="companion.paired",
        subject=device.id,
        meta={"browser": device.browser, "version": device.version},
    )
    return device, token


async def device_for(session: AsyncSession, token: str) -> tuple[CompanionDevice, User]:
    if not token.startswith(DEVICE_PREFIX):
        raise ProblemError(401, "invalid_token", "this browser is not paired")
    device = await session.scalar(
        select(CompanionDevice).where(CompanionDevice.token_hash == token_hash(token))
    )
    if device is None or device.revoked_at is not None:
        raise ProblemError(401, "invalid_token", "this browser is not paired")
    user = await session.get(User, device.user_id)
    if (
        user is None
        or user.disabled_at is not None
        or await role_of(session, device.org_id, device.user_id) is None
    ):
        raise ProblemError(401, "invalid_token", "this browser is not paired")
    now = _now()
    if device.last_seen_at is None or now - device.last_seen_at > SEEN_EVERY:
        device.last_seen_at = now
    return device, user


def online(device: CompanionDevice, now: datetime | None = None) -> bool:
    moment = now or _now()
    return (
        device.revoked_at is None
        and device.last_seen_at is not None
        and moment - device.last_seen_at <= ONLINE_WINDOW
    )


def device_view(device: CompanionDevice, owner: User | None = None) -> dict[str, Any]:
    return {
        "id": device.id,
        "name": device.name,
        "browser": device.browser,
        "version": device.version,
        "user_id": device.user_id,
        "user_name": owner.name if owner else None,
        "created_at": device.created_at,
        "last_seen_at": device.last_seen_at,
        "online": online(device),
    }


async def devices(session: AsyncSession, org_id: str, *, viewer: User) -> list[dict[str, Any]]:
    role = await role_of(session, org_id, viewer.id)
    stmt = (
        select(CompanionDevice, User)
        .join(User, User.id == CompanionDevice.user_id)
        .where(CompanionDevice.org_id == org_id, CompanionDevice.revoked_at.is_(None))
        .order_by(CompanionDevice.created_at.desc())
    )
    if role not in MANAGERS:
        stmt = stmt.where(CompanionDevice.user_id == viewer.id)
    return [device_view(device, owner) for device, owner in (await session.execute(stmt)).all()]


async def revoke(session: AsyncSession, org_id: str, device_id: str, *, actor: User) -> None:
    device = await session.get(CompanionDevice, device_id)
    if device is None or device.org_id != org_id or device.revoked_at is not None:
        raise not_found("device")
    if device.user_id != actor.id and await role_of(session, org_id, actor.id) not in MANAGERS:
        raise forbidden("only the owner of a browser or a company admin unpairs it")
    device.revoked_at = _now()
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": actor.id},
        action="companion.unpaired",
        subject=device.id,
    )


async def status(session: AsyncSession, org_id: str, user_id: str | None = None) -> dict[str, Any]:
    stmt = select(CompanionDevice).where(
        CompanionDevice.org_id == org_id, CompanionDevice.revoked_at.is_(None)
    )
    if user_id:
        stmt = stmt.where(CompanionDevice.user_id == user_id)
    rows = (await session.scalars(stmt)).all()
    now = _now()
    waiting = await session.scalar(
        select(func.count())
        .select_from(CompanionTask)
        .where(CompanionTask.org_id == org_id, CompanionTask.status.in_(OPEN))
    )
    seen = [d.last_seen_at for d in rows if d.last_seen_at is not None]
    return {
        "devices": len(rows),
        "online": sum(1 for d in rows if online(d, now)),
        "open_tasks": int(waiting or 0),
        "last_seen_at": max(seen) if seen else None,
    }


def task_view(task: CompanionTask, *, full: bool = False) -> dict[str, Any]:
    shown: dict[str, Any] = {
        "id": task.id,
        "product": task.product,
        "provider": task.provider,
        "kind": task.kind,
        "ref": task.ref,
        "title": task.title,
        "status": task.status,
        "attempts": task.attempts,
        "progress": task.progress,
        "attention": task.attention or None,
        "error": task.error,
        "error_code": task.error_code,
        "user_id": task.user_id,
        "device_id": task.device_id,
        "created_at": task.created_at,
        "claimed_at": task.claimed_at,
        "finished_at": task.finished_at,
        "expires_at": task.expires_at,
    }
    if full:
        shown["payload"] = task.payload
        shown["result"] = task.result
    return shown


async def _announce(session: AsyncSession, task: CompanionTask) -> None:
    await outbox.emit(
        session,
        f"core.companion.task_{'done' if task.status == 'done' else 'failed'}",
        key=task.id,
        org_id=task.org_id,
        data={
            "task_id": task.id,
            "product": task.product,
            "provider": task.provider,
            "kind": task.kind,
            "ref": task.ref,
            "status": task.status,
            "error_code": task.error_code,
        },
    )


async def enqueue(
    session: AsyncSession,
    rt: Runtime,
    *,
    org_id: str,
    product: str,
    provider: str,
    kind: str,
    payload: dict[str, Any],
    title: str,
    ref: str | None = None,
    user_id: str | None = None,
    created_by: str = "service",
    idempotency_key: str | None = None,
    ttl_hours: int = TASK_TTL_HOURS,
    not_before: datetime | None = None,
) -> CompanionTask:
    if kind not in KINDS:
        raise invalid(f"{kind} is not something the browser companion does", field="kind")
    if provider not in adapters.PROVIDERS:
        raise invalid(f"{provider} is not a site the browser companion knows", field="provider")
    if _size(payload) > PAYLOAD_BYTES:
        raise ProblemError(413, "payload_too_large", "the task payload is too large")
    if not 1 <= ttl_hours <= MAX_TTL_HOURS:
        raise invalid("ttl_hours is out of range", field="ttl_hours")
    if idempotency_key:
        existing = await session.scalar(
            select(CompanionTask).where(
                CompanionTask.org_id == org_id, CompanionTask.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            return existing
    if user_id is not None and await role_of(session, org_id, user_id) is None:
        raise invalid("this person is not a member of the company", field="user_id")
    now = _now()
    task = CompanionTask(
        id=new_id("ctk"),
        org_id=org_id,
        product=product,
        provider=provider,
        kind=kind,
        ref=ref,
        title=title.strip()[:200] or kind,
        payload=payload,
        status="queued",
        user_id=user_id,
        attempts=0,
        attention={},
        result={},
        idempotency_key=idempotency_key,
        created_by=created_by[:80],
        created_at=now,
        not_before=not_before,
        expires_at=now + timedelta(hours=ttl_hours),
    )
    session.add(task)
    await audit.record(
        session,
        org_id=org_id,
        product=product,
        actor={"type": "service", "id": created_by[:80]},
        action="companion.task_queued",
        subject=task.id,
        meta={"provider": provider, "kind": kind, "ref": ref},
    )
    return task


async def get_task(session: AsyncSession, org_id: str, task_id: str) -> CompanionTask:
    task = await session.get(CompanionTask, task_id)
    if task is None or task.org_id != org_id:
        raise not_found("task")
    return task


async def listing(
    session: AsyncSession,
    org_id: str,
    *,
    product: str | None = None,
    ref: str | None = None,
    open_only: bool = False,
    limit: int = 50,
) -> list[CompanionTask]:
    stmt = select(CompanionTask).where(CompanionTask.org_id == org_id)
    if product:
        stmt = stmt.where(CompanionTask.product == product)
    if ref:
        stmt = stmt.where(CompanionTask.ref == ref)
    if open_only:
        stmt = stmt.where(CompanionTask.status.in_(OPEN))
    rows = await session.scalars(stmt.order_by(CompanionTask.created_at.desc()).limit(limit))
    return list(rows.all())


async def cancel(session: AsyncSession, org_id: str, task_id: str) -> CompanionTask:
    task = await get_task(session, org_id, task_id)
    if task.status in OPEN:
        task.status = "cancelled"
        task.finished_at = _now()
    return task


async def retry(session: AsyncSession, org_id: str, task_id: str) -> CompanionTask:
    task = await get_task(session, org_id, task_id)
    if task.status in OPEN:
        return task
    if task.status == "done":
        raise conflict("this task is already done")
    now = _now()
    task.status = "queued"
    task.attempts = 0
    task.error = task.error_code = task.progress = None
    task.attention = {}
    task.device_id = task.claimed_at = task.finished_at = task.not_before = None
    task.expires_at = max(task.expires_at, now + timedelta(hours=TASK_TTL_HOURS))
    return task


async def sweep(session: AsyncSession, org_id: str) -> int:
    now = _now()
    changed = 0
    stale = (
        await session.scalars(
            select(CompanionTask)
            .where(
                CompanionTask.org_id == org_id,
                CompanionTask.status.in_(OPEN),
                (CompanionTask.expires_at <= now)
                | (
                    (CompanionTask.status == "claimed")
                    & (CompanionTask.claimed_at <= now - CLAIM_LEASE)
                ),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for task in stale:
        changed += 1
        if task.expires_at <= now:
            task.status, task.error_code = "expired", "expired"
            task.error = "no paired browser picked this up in time"
        elif task.attempts >= MAX_ATTEMPTS:
            task.status, task.error_code = "failed", "abandoned"
            task.error = "the browser stopped answering while it worked on this"
        else:
            task.status, task.device_id, task.claimed_at = "queued", None, None
            continue
        task.finished_at = now
        await _announce(session, task)
    return changed


async def claimable(session: AsyncSession, device: CompanionDevice) -> list[CompanionTask]:
    await sweep(session, device.org_id)
    now = _now()
    rows = await session.scalars(
        select(CompanionTask)
        .where(
            CompanionTask.org_id == device.org_id,
            CompanionTask.status == "queued",
            CompanionTask.user_id.is_(None) | (CompanionTask.user_id == device.user_id),
            CompanionTask.not_before.is_(None) | (CompanionTask.not_before <= now),
        )
        .order_by(CompanionTask.created_at)
        .limit(PAGE)
    )
    return list(rows.all())


async def claim(session: AsyncSession, device: CompanionDevice, task_id: str) -> CompanionTask:
    now = _now()
    taken = await session.scalar(
        update(CompanionTask)
        .where(
            CompanionTask.id == task_id,
            CompanionTask.org_id == device.org_id,
            CompanionTask.status == "queued",
            CompanionTask.user_id.is_(None) | (CompanionTask.user_id == device.user_id),
            CompanionTask.expires_at > now,
        )
        .values(
            status="claimed",
            device_id=device.id,
            claimed_at=now,
            attempts=CompanionTask.attempts + 1,
            attention={},
            progress=None,
        )
        .returning(CompanionTask.id)
    )
    if taken is None:
        task = await session.get(CompanionTask, task_id)
        if task is None or task.org_id != device.org_id:
            raise not_found("task")
        if task.status == "claimed" and task.device_id == device.id:
            return task
        raise conflict("another browser already picked this up", task_status=task.status)
    task = await session.get(CompanionTask, task_id)
    if not (task is not None):
        raise RuntimeError("invariant violated")
    await session.refresh(task)
    return task


async def _mine(session: AsyncSession, device: CompanionDevice, task_id: str) -> CompanionTask:
    task = await session.get(CompanionTask, task_id)
    if task is None or task.org_id != device.org_id:
        raise not_found("task")
    if task.status != "claimed" or task.device_id != device.id:
        raise conflict("this browser is not working on that task", task_status=task.status)
    return task


async def progress(
    session: AsyncSession, device: CompanionDevice, task_id: str, note: str
) -> CompanionTask:
    task = await _mine(session, device, task_id)
    task.progress = note.strip()[:200] or None
    task.claimed_at = _now()
    return task


async def finish(
    session: AsyncSession,
    device: CompanionDevice,
    task_id: str,
    *,
    outcome: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
    error_code: str | None = None,
    retryable: bool = False,
) -> CompanionTask:
    task = await _mine(session, device, task_id)
    if result is not None and _size(result) > RESULT_BYTES:
        raise ProblemError(413, "payload_too_large", "the task result is too large")
    now = _now()
    code = (error_code or "").strip()[:40] or None
    if outcome == "done":
        task.status, task.result, task.finished_at = "done", result or {}, now
        task.error = task.error_code = None
        task.attention = {}
        await _announce(session, task)
    elif outcome == "attention":
        if code not in ATTENTION:
            raise invalid("unknown attention code", field="error_code")
        task.status, task.device_id, task.claimed_at = "queued", None, None
        task.attempts = max(task.attempts - 1, 0)
        task.attention = {"code": code, "message": (error or "")[:300], "at": now.isoformat()}
        task.not_before = now + ATTENTION_WAIT
    elif outcome == "failed":
        task.error, task.error_code = (error or "the browser could not finish this")[:500], code
        if retryable and task.attempts < MAX_ATTEMPTS:
            task.status, task.device_id, task.claimed_at = "queued", None, None
            task.not_before = now + ATTENTION_WAIT
        else:
            task.status, task.finished_at = "failed", now
            task.result = result or {}
            await _announce(session, task)
    else:
        raise invalid("outcome must be done, failed or attention", field="outcome")
    return task


async def sites(session: AsyncSession, org_id: str) -> dict[str, dict[str, str]]:
    rows = (
        await session.scalars(select(CompanionSite).where(CompanionSite.org_id == org_id))
    ).all()
    known: dict[str, dict[str, str]] = {}
    for row in rows:
        known.setdefault(row.provider, {})[row.page] = row.url
    return known


async def learn_site(
    session: AsyncSession, device: CompanionDevice, *, provider: str, page: str, url: str
) -> None:
    meta = adapters.PROVIDERS.get(provider)
    if meta is None or page not in PAGES:
        raise invalid("unknown site or page", field="provider")
    if (
        not url.startswith("https://")
        or adapters.provider_for(url[8:].split("/", 1)[0]) != provider
    ):
        raise invalid("the address does not belong to this site", field="url")
    row = await session.get(CompanionSite, (device.org_id, provider, page))
    if row is None:
        session.add(
            CompanionSite(
                org_id=device.org_id,
                provider=provider,
                page=page,
                url=url[:1000],
                updated_by=device.user_id,
                updated_at=_now(),
            )
        )
    else:
        row.url, row.updated_by, row.updated_at = url[:1000], device.user_id, _now()


async def profile(session: AsyncSession, device: CompanionDevice, user: User) -> dict[str, Any]:
    org = await session.get(Org, device.org_id)
    role = await session.scalar(
        select(Membership.role).where(
            Membership.org_id == device.org_id, Membership.user_id == user.id
        )
    )
    products = (await session.scalars(select(Product).order_by(Product.id))).all()
    return {
        "device": device_view(device, user),
        "user": {"id": user.id, "name": user.name, "locale": user.locale},
        "org": {"id": device.org_id, "name": org.name if org else "", "role": role},
        "products": [
            {
                "id": p.id,
                "name": p.name_en,
                "name_fa": p.name_fa,
                "app_url": p.app_url,
                "tools": sorted(TOOLS.get(p.id, frozenset()) & set(p.actions or {})),
            }
            for p in products
            if TOOLS.get(p.id) and (p.gateway or {}).get("base_url")
        ],
        "sites": await sites(session, device.org_id),
        "adapters_version": adapters.VERSION,
    }


async def call_tool(
    session: AsyncSession,
    rt: Runtime,
    *,
    device: CompanionDevice,
    user: User,
    name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    from kadr_platform.services import agents, mcp_gateway

    product, _, tool = name.partition(".")
    if tool not in TOOLS.get(product, frozenset()):
        raise ProblemError(
            403, "tool_not_allowed", f"{name} is not available to the browser companion"
        )
    allowed, retry_after = await rt.limiter.hit(
        f"companion-call:{device.id}", limit=120, window_seconds=60
    )
    if not allowed:
        raise ProblemError(429, "rate_limited", "too many requests", retry_after=retry_after)
    org_id, user_name, reference = device.org_id, user.name, f"companion:{device.id}"

    async def run() -> dict[str, Any]:
        return await mcp_gateway.call(
            session,
            rt,
            user=user,
            org_id=org_id,
            name=name,
            arguments=arguments,
            summary=f"{user_name} used {name} from their browser",
            agent=AGENT,
            reference=reference,
            result_limit=RESULT_BYTES,
        )

    outcome = await run()
    if outcome.get("status") == "pending_approval" and outcome.get("approval_id"):
        row = await session.get(Approval, str(outcome["approval_id"]))
        if row is not None and row.status == "pending" and row.action_class != "critical":
            await agents.decide_approval(
                session,
                row,
                decision="approve",
                decided_by=user.id,
                payload={"via": reference},
                actor={"type": "user", "id": user.id},
            )
            await session.commit()
            outcome = await run()
    return outcome
