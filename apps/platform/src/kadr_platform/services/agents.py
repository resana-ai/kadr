from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit, outbox
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import AgentMemory, Approval, CopilotSettings, Membership, Product

CLASSES = ("read", "write", "outward", "critical")
DEFAULT_DECISION = {"read": "allow", "write": "allow", "outward": "approval", "critical": "deny"}
AUTONOMOUS_PROFILES = ("autonomous", "auto", "trusted")
APPROVAL_DAYS = 3
DECISIONS = {
    "approve": "approved",
    "approved": "approved",
    "reject": "rejected",
    "rejected": "rejected",
}


async def action_class(
    session: AsyncSession, product: str, action: str, declared: str | None
) -> str:
    if declared in CLASSES:
        return str(declared)
    row = await session.get(Product, product)
    if row is not None:
        actions = row.actions or {}
        short = action.removeprefix(f"{product}.")
        found = actions.get(action) or actions.get(short)
        if found in CLASSES:
            return str(found)
    return "outward"


def decide(cls: str, profile: str | None) -> str:
    decision = DEFAULT_DECISION.get(cls, "approval")
    if cls == "outward" and (profile or "").lower() in AUTONOMOUS_PROFILES:
        return "allow"
    return decision


AUTONOMY = ("ask", "trusted")
EXECUTING_WINDOW = timedelta(minutes=2)


async def org_profile(session: AsyncSession, org_id: str | None) -> str | None:
    if not org_id:
        return None
    row = await session.get(CopilotSettings, org_id)
    if row is not None and row.autonomy == "trusted":
        return "trusted"
    return None


async def tool_rules(session: AsyncSession, org_id: str | None) -> dict[str, str]:
    if not org_id:
        return {}
    row = await session.get(CopilotSettings, org_id)
    return dict(row.tool_rules or {}) if row is not None else {}


def apply_rule(cls: str, decision: str, rule: str | None) -> str:
    if rule == "off":
        return "deny"
    if rule == "ask" and cls != "critical" and decision == "allow":
        return "approval"
    return decision


async def usable_approval(
    session: AsyncSession,
    *,
    product: str,
    agent: str,
    action: str,
    org_id: str | None,
    subject: str | None,
    digest: str | None = None,
) -> Approval | None:
    if not org_id:
        return None
    now = datetime.now(UTC)
    short = action.removeprefix(f"{product}.")
    rows = (
        await session.scalars(
            select(Approval)
            .where(
                Approval.product == product,
                Approval.agent == agent[:80],
                Approval.org_id == org_id,
                Approval.action.in_((action, short, f"{product}.{short}")),
                Approval.status.in_(("approved", "executing")),
                Approval.expires_at > now,
            )
            .order_by(Approval.decided_at.desc())
        )
    ).all()
    who = (subject or "").removeprefix("user:") or None
    for row in rows:
        if who and row.subject and row.subject != who:
            continue
        if digest and (row.payload or {}).get("digest") != digest:
            continue
        if row.status == "executing":
            started = (row.decision_payload or {}).get("executing_at")
            if not started or now - datetime.fromisoformat(str(started)) > EXECUTING_WINDOW:
                continue
        return row
    return None


async def start_executing(session: AsyncSession, row: Approval) -> None:
    row.status = "executing"
    row.decision_payload = {
        **(row.decision_payload or {}),
        "executing_at": datetime.now(UTC).isoformat(),
    }
    await session.flush()


async def finish_executing(session: AsyncSession, row: Approval, outcome: str) -> None:
    row.status = "executed" if outcome == "ok" else "approved"
    row.decision_payload = {**(row.decision_payload or {}), "outcome": outcome}
    await session.flush()


async def check_policy(
    session: AsyncSession,
    *,
    product: str,
    agent: str,
    action: str,
    declared_class: str | None,
    profile: str | None,
    org_id: str | None = None,
    subject: str | None = None,
) -> dict[str, Any]:
    cls = await action_class(session, product, action, declared_class)
    decision = apply_rule(
        cls,
        decide(cls, profile or await org_profile(session, org_id)),
        (await tool_rules(session, org_id)).get(f"{product}.{action}"),
    )
    approval_id = None
    if decision == "approval":
        approved = await usable_approval(
            session, product=product, agent=agent, action=action, org_id=org_id, subject=subject
        )
        if approved is not None:
            decision = "allow"
            approval_id = approved.id
            if approved.status == "approved":
                approved.status = "executed"
                await session.flush()
    return {
        "decision": decision,
        "class": cls,
        "agent": agent,
        "action": action,
        "allowed": decision == "allow",
        "requires_approval": decision == "approval",
        "requires_human": cls == "critical",
        "approval_id": approval_id,
    }


def view(row: Approval) -> dict[str, Any]:
    return {
        "id": row.id,
        "approval_id": row.id,
        "product": row.product,
        "agent": row.agent,
        "org_id": row.org_id,
        "tenant": row.tenant,
        "subject": row.subject,
        "action": row.action,
        "class": row.action_class,
        "summary": row.summary,
        "payload": row.payload,
        "status": row.status,
        "decided_by": row.decided_by,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "decision_payload": row.decision_payload,
        "created_at": row.created_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
    }


async def request_approval(
    session: AsyncSession,
    *,
    product: str,
    agent: str,
    org_id: str | None,
    tenant: str | None,
    subject: str | None,
    action: str,
    declared_class: str | None,
    summary: str | None,
    payload: dict[str, Any],
    idempotency_key: str | None,
) -> tuple[Approval, bool]:
    if idempotency_key:
        existing = await session.scalar(
            select(Approval).where(
                Approval.product == product, Approval.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            return existing, False
    now = datetime.now(UTC)
    cls = await action_class(session, product, action, declared_class)
    row = Approval(
        id=new_id("apv"),
        product=product,
        agent=agent[:80] or product,
        org_id=org_id,
        tenant=tenant or org_id,
        subject=(subject or "").removeprefix("user:") or None,
        action=action[:120],
        action_class=cls,
        summary=(summary or "")[:2000] or None,
        payload=payload,
        status="pending",
        idempotency_key=idempotency_key,
        decision_payload={},
        created_at=now,
        expires_at=now + timedelta(days=APPROVAL_DAYS),
    )
    session.add(row)
    await session.flush()
    await outbox.emit(
        session,
        "core.approval.requested",
        key=row.id,
        org_id=org_id,
        data={
            "approval_id": row.id,
            "product": product,
            "agent": row.agent,
            "action": row.action,
            "class": cls,
            "tenant": row.tenant,
            "status": row.status,
        },
    )
    return row, True


async def get_approval(session: AsyncSession, approval_id: str) -> Approval:
    row = await session.get(Approval, approval_id)
    if row is None:
        raise not_found("approval")
    if row.status == "pending" and row.expires_at < datetime.now(UTC):
        row.status = "expired"
        await session.flush()
    return row


async def managed_orgs(session: AsyncSession, user_id: str) -> list[str]:
    rows = await session.scalars(
        select(Membership.org_id).where(
            Membership.user_id == user_id, Membership.role.in_(("owner", "admin"))
        )
    )
    return list(rows.all())


async def can_decide(session: AsyncSession, row: Approval, user_id: str) -> bool:
    if row.subject and row.subject == user_id:
        return True
    return bool(row.org_id and row.org_id in await managed_orgs(session, user_id))


async def list_for_user(
    session: AsyncSession, user_id: str, *, status: str | None, agent: str | None, limit: int
) -> list[Approval]:
    orgs = await managed_orgs(session, user_id)
    visible = Approval.subject == user_id
    stmt = select(Approval).where(or_(visible, Approval.org_id.in_(orgs)) if orgs else visible)
    if status:
        stmt = stmt.where(Approval.status == status)
    if agent:
        stmt = stmt.where(Approval.agent == agent)
    return list(
        (await session.scalars(stmt.order_by(Approval.created_at.desc()).limit(limit))).all()
    )


async def list_for_product(
    session: AsyncSession,
    product: str,
    *,
    org_id: str | None,
    tenant: str | None,
    status: str | None,
    subject: str | None,
    limit: int,
) -> list[Approval]:
    stmt = select(Approval).where(Approval.product == product)
    if org_id:
        stmt = stmt.where(Approval.org_id == org_id)
    if tenant:
        stmt = stmt.where(Approval.tenant == tenant)
    if status:
        stmt = stmt.where(Approval.status == status)
    if subject:
        stmt = stmt.where(Approval.subject == subject.removeprefix("user:"))
    return list(
        (await session.scalars(stmt.order_by(Approval.created_at.desc()).limit(limit))).all()
    )


async def decide_approval(
    session: AsyncSession,
    row: Approval,
    *,
    decision: str,
    decided_by: str,
    payload: dict[str, Any] | None,
    actor: dict[str, Any],
) -> Approval:
    status = DECISIONS.get(decision.lower())
    if status is None:
        raise invalid("decision must be approve or reject", field="decision")
    if row.status in ("approved", "rejected"):
        if row.status == status:
            return row
        raise ProblemError(409, "already_decided", "this approval was already decided")
    if row.status != "pending":
        raise ProblemError(409, "approval_expired", "this approval expired")
    if row.action_class == "critical" and actor.get("type") != "user":
        raise forbidden("critical actions are decided by a person")
    row.status = status
    row.decided_by = decided_by[:80]
    row.decided_at = datetime.now(UTC)
    row.decision_payload = payload or {}
    await session.flush()
    await outbox.emit(
        session,
        "core.approval.decided",
        key=row.id,
        org_id=row.org_id,
        data={
            "approval_id": row.id,
            "product": row.product,
            "agent": row.agent,
            "action": row.action,
            "class": row.action_class,
            "tenant": row.tenant,
            "decision": "approved" if status == "approved" else "rejected",
            "status": status,
        },
    )
    await audit.record(
        session,
        org_id=row.org_id,
        product=row.product,
        actor=actor,
        action=f"approval.{status}",
        subject=row.id,
        meta={"action": row.action, "class": row.action_class},
    )
    return row


def memory_view(row: AgentMemory) -> dict[str, Any]:
    return {
        "id": row.id,
        "agent": row.agent,
        "tenant": row.tenant,
        "key": row.key,
        "value": row.value,
        "updated_at": row.updated_at.isoformat(),
    }


async def memory(session: AsyncSession, product: str, agent: str, tenant: str) -> list[AgentMemory]:
    stmt = (
        select(AgentMemory)
        .where(AgentMemory.product == product, AgentMemory.agent == agent)
        .where(AgentMemory.tenant == tenant)
        .order_by(AgentMemory.key)
    )
    return list((await session.scalars(stmt)).all())


async def remember(
    session: AsyncSession, product: str, agent: str, tenant: str, key: str, value: str
) -> AgentMemory:
    now = datetime.now(UTC)
    row = await session.scalar(
        select(AgentMemory).where(
            AgentMemory.product == product,
            AgentMemory.agent == agent,
            AgentMemory.tenant == tenant,
            AgentMemory.key == key,
        )
    )
    if row is None:
        row = AgentMemory(
            id=new_id("mem"),
            product=product,
            agent=agent,
            tenant=tenant,
            key=key[:200],
            value=value[:8000],
            created_at=now,
            updated_at=now,
        )
        session.add(row)
    else:
        row.value = value[:8000]
        row.updated_at = now
    await session.flush()
    return row


async def forget(session: AsyncSession, product: str, item_id: str) -> None:
    row = await session.get(AgentMemory, item_id)
    if row is None or row.product != product:
        raise not_found("memory item")
    await session.delete(row)
