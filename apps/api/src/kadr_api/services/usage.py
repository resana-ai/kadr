import hashlib
import json

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.models import Outbox
from kadr_common.platform import PlatformClient

USAGE_TOPIC = "kadr-int.usage"
SCREENING_UNIT = "ai_screening"


async def queue(
    session: AsyncSession,
    tenant_id: str,
    *,
    unit: str,
    quantity: int,
    key: str,
    reservation_id: str | None = None,
) -> None:
    payload = json.dumps(
        {"unit": unit, "quantity": quantity, "key": key, "reservation_id": reservation_id}
    ).encode()
    digest = hashlib.sha256(f"{tenant_id}:{key}".encode()).hexdigest()
    receipt = f"use_{digest[:32]}"
    written = await session.scalar(
        insert(Outbox)
        .values(
            id=receipt,
            tenant_id=tenant_id,
            topic=USAGE_TOPIC,
            key=tenant_id,
            payload=payload,
        )
        .on_conflict_do_nothing(index_elements=[Outbox.id])
        .returning(Outbox.id)
    )
    if reservation_id and written is None:
        first = await session.get(Outbox, receipt)
        if first is not None and json.loads(first.payload).get("reservation_id") != reservation_id:
            free = hashlib.sha256(f"{tenant_id}:{reservation_id}".encode()).hexdigest()
            await session.execute(
                insert(Outbox)
                .values(
                    id=f"rel_{free[:32]}",
                    tenant_id=tenant_id,
                    topic=USAGE_TOPIC,
                    key=tenant_id,
                    payload=json.dumps({"release": reservation_id}).encode(),
                )
                .on_conflict_do_nothing(index_elements=[Outbox.id])
            )


async def send(platform: PlatformClient, row: Outbox) -> None:
    said = json.loads(row.payload)
    if "release" in said:
        await platform.release_screening(row.tenant_id, said["release"])
        return
    await platform.report_usage(
        row.tenant_id,
        unit=said["unit"],
        quantity=said["quantity"],
        idempotency_key=said["key"],
        reservation_id=said.get("reservation_id"),
    )
