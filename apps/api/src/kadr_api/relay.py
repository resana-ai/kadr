import asyncio
import contextlib
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import structlog
from prometheus_client import Counter
from sqlalchemy import Select, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadr_api.context import NOTIFICATIONS_TOPIC
from kadr_api.db import system_session
from kadr_api.models import AuditEvent, Outbox
from kadr_api.services import hire_records, usage
from kadr_common.bus import AGAIN, Publisher
from kadr_common.delivery import (
    Verdict,
    about_deletion,
    core_says,
    first_time,
    kafka_says,
    kind_of,
)
from kadr_common.events import CloudEvent
from kadr_common.platform import PlatformClient, PlatformError

log = structlog.get_logger(__name__)

HIRE_RETRY_SECONDS = 300.0
PRIVACY_RETRY_SECONDS = 60.0
ANSWERS = "core-dsr-answers"
PRIVACY_TOPICS = frozenset({"core.dsr", "core.user"})
SET_ASIDE = Counter(
    "kadr_events_set_aside_total", "Rows refused for good by the receiver", ["kind"]
)


async def deliver(
    session: AsyncSession,
    due: Select[Outbox],
    send: Callable[[Outbox], Awaitable[object]],
    says: Callable[[Exception], Verdict],
    batch: int,
    failed: str,
) -> tuple[int, bool]:
    dealt = 0
    topics: set[str] = set()
    keys: set[str] = set()
    while True:
        held = len(topics) + len(keys)
        rows = (
            await session.scalars(
                due.where(
                    Outbox.published_at.is_(None),
                    Outbox.topic.not_in(topics),
                    Outbox.key.not_in(keys),
                )
                .order_by(Outbox.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for row in rows:
            if row.topic in topics or row.key in keys:
                continue
            about = {"event_id": row.id, "topic": row.topic, "ref": row.key}
            try:
                await send(row)
            except Exception as exc:
                verdict = says(exc)
                about["error"] = type(exc).__name__
                if verdict in ("away", "scope"):
                    if first_time(row.id):
                        log.warning(failed, waiting=True, reason=verdict, **about)
                    return dealt, False
                if verdict != "refused":
                    if first_time(row.id):
                        log.exception(failed, waiting=True, reason=verdict, **about)
                    if verdict == "topic":
                        topics.add(row.topic)
                    else:
                        keys.add(row.key)
                    continue
                row.refused = "deletion" if row.topic == ANSWERS else kind_of(row.payload)
                if first_time(f"aside:{row.id}"):
                    log.exception(failed, waiting=False, reason=verdict, kind=row.refused, **about)
                    SET_ASIDE.labels("outbox").inc()
                if row.topic == ANSWERS:
                    keys.add(row.key)
                    continue
            else:
                if row.topic != AGAIN or row.refused != "deletion":
                    row.refused = None
                if row.topic == ANSWERS:
                    row.payload = b""
            row.published_at = datetime.now(UTC)
            dealt += 1
        if len(topics) + len(keys) == held:
            return dealt, not held


async def relay_once(
    sessionmaker: async_sessionmaker[AsyncSession], publisher: Publisher, batch: int = 200
) -> int:
    async def publish(row: Outbox) -> None:
        await publisher.publish(row.topic, row.key, row.payload)

    due = select(Outbox).where(
        Outbox.topic.not_in(
            [NOTIFICATIONS_TOPIC, hire_records.HIRES_TOPIC, ANSWERS, usage.USAGE_TOPIC]
        ),
        or_(Outbox.refused.is_(None), Outbox.refused != "deletion"),
    )
    async with system_session(sessionmaker) as session:
        moved, _ = await deliver(session, due, publish, kafka_says, batch, "event.not_sent")
    return moved + await notify_once(sessionmaker, publisher, batch)


async def notify_once(
    sessionmaker: async_sessionmaker[AsyncSession], publisher: Publisher, batch: int = 200
) -> int:
    sent = 0
    held: set[str] = set()
    async with system_session(sessionmaker) as session:
        while True:
            rows = (
                await session.scalars(
                    select(Outbox)
                    .where(
                        Outbox.published_at.is_(None),
                        Outbox.topic == NOTIFICATIONS_TOPIC,
                        Outbox.id.not_in(held),
                    )
                    .order_by(Outbox.id)
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            before = len(held)
            for row in rows:
                try:
                    await publisher.publish(row.topic, row.key, row.payload)
                except Exception as exc:
                    told = not first_time(row.id)
                    verdict = core_says(exc)
                    if verdict == "refused":
                        row.refused = "entry"
                        row.published_at = datetime.now(UTC)
                        sent += 1
                        log.exception("notification.refused", event_id=row.id, kind=row.key)
                        SET_ASIDE.labels("notification").inc()
                        continue
                    if verdict in ("away", "scope"):
                        if not told:
                            log.warning("notification.waiting", event_id=row.id)
                        return sent
                    if not told:
                        log.exception("notification.held", event_id=row.id, kind=row.key)
                    held.add(row.id)
                    continue
                row.refused = None
                row.published_at = datetime.now(UTC)
                sent += 1
            if len(held) == before:
                return sent


async def record_hires_once(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, batch: int = 50
) -> bool:
    async with system_session(sessionmaker) as session:

        async def record(row: Outbox) -> None:
            sent = await hire_records.send(session, platform, CloudEvent.from_bytes(row.payload))
            log.info("hire.recorded" if sent else "hire.not_shared", ref=row.key)

        due = select(Outbox).where(Outbox.topic == hire_records.HIRES_TOPIC)
        _, done = await deliver(session, due, record, core_says, batch, "hire.not_recorded")
        return done


async def report_usage_once(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, batch: int = 100
) -> int:
    async def report(row: Outbox) -> None:
        await usage.send(platform, row)

    def says(exc: Exception) -> Verdict:
        if isinstance(exc, PlatformError) and exc.status == 409:
            return "refused"
        return core_says(exc)

    due = select(Outbox).where(Outbox.topic == usage.USAGE_TOPIC)
    async with system_session(sessionmaker) as session:
        dealt, _ = await deliver(session, due, report, says, batch, "usage.not_sent")
    return dealt


async def answers_once(
    sessionmaker: async_sessionmaker[AsyncSession],
    platform: PlatformClient,
    publisher: Publisher,
    batch: int = 50,
) -> None:
    async def answer(row: Outbox) -> None:
        if row.topic == AGAIN:
            await publisher.publish(row.topic, row.key, row.payload)
        else:
            await platform.dsr_result(row.key, **json.loads(row.payload))

    def says(exc: Exception) -> Verdict:
        verdict = core_says(exc)
        return "topic" if verdict in ("away", "scope") else verdict

    due = select(Outbox).where(
        or_(Outbox.topic == ANSWERS, (Outbox.topic == AGAIN) & (Outbox.refused == "deletion"))
    )
    async with system_session(sessionmaker) as session:
        await deliver(session, due, answer, says, batch, "answer.not_sent")


async def keep(sessionmaker: async_sessionmaker[AsyncSession], topic: str, payload: bytes) -> str:
    try:
        tenant = json.loads(payload).get("tenantid")
    except ValueError, AttributeError:
        tenant = None
    private = topic in PRIVACY_TOPICS or kind_of(payload) == "deletion"
    mark = "deletion" if private else "entry"
    row = insert(Outbox).values(
        id="in_" + hashlib.sha256(topic.encode() + payload).hexdigest()[:32],
        tenant_id=str(tenant or ""),
        topic=AGAIN,
        key=topic[:80],
        payload=payload,
        published_at=None if private else datetime.now(UTC),
        refused=mark,
    )
    async with system_session(sessionmaker) as session:
        await session.execute(
            row.on_conflict_do_update(
                index_elements=[Outbox.id],
                set_={"refused": mark, "published_at": row.excluded.published_at},
            )
        )
    log.error("event.set_aside", topic=topic, kind=mark)
    return mark


async def forward_audit_once(
    sessionmaker: async_sessionmaker[AsyncSession], platform: PlatformClient, batch: int = 100
) -> int:
    dealt = 0
    held: set[str] = set()
    async with system_session(sessionmaker) as session:
        while True:
            rows = (
                await session.scalars(
                    select(AuditEvent)
                    .where(AuditEvent.forwarded_at.is_(None), AuditEvent.tenant_id.not_in(held))
                    .order_by(AuditEvent.id)
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            before = len(held)
            for row in rows:
                if row.tenant_id in held:
                    continue
                try:
                    await platform.audit(
                        row.tenant_id,
                        actor={"type": row.actor_type, "id": row.actor_id},
                        action=f"kadr.{row.action}",
                        subject=row.subject,
                        meta=row.meta,
                        idempotency_key=row.id,
                    )
                except Exception as exc:
                    verdict = core_says(exc)
                    about = {"entry": row.id, "org": row.tenant_id, "action": row.action}
                    if verdict in ("away", "scope"):
                        if first_time(row.id):
                            log.warning("audit.waiting", reason=verdict, **about)
                        return dealt
                    if verdict != "refused":
                        if first_time(row.id):
                            log.exception("audit.held", **about)
                        held.add(row.tenant_id)
                        continue
                    row.refused = "deletion" if about_deletion(row.action) else "entry"
                    log.exception("audit.refused", kind=row.refused, **about)
                    SET_ASIDE.labels("audit").inc()
                else:
                    row.refused = None
                row.forwarded_at = datetime.now(UTC)
                dealt += 1
            if len(held) == before:
                return dealt


class Relay:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        publisher: Publisher,
        platform: PlatformClient | None,
        interval: float = 0.25,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._publisher = publisher
        self._platform = platform
        self._interval = interval
        self._wake = asyncio.Event()
        self._stop = asyncio.Event()
        self._hires_after = 0.0
        self._answers_after = 0.0

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    async def run(self) -> None:
        audit_tick = 0
        while not self._stop.is_set():
            try:
                moved = await relay_once(self._sessionmaker, self._publisher)
                audit_tick += 1
                if self._platform is not None and audit_tick % 8 == 0:
                    await forward_audit_once(self._sessionmaker, self._platform)
                    await report_usage_once(self._sessionmaker, self._platform)
                    if time.monotonic() >= self._answers_after:
                        self._answers_after = time.monotonic() + PRIVACY_RETRY_SECONDS
                        await answers_once(self._sessionmaker, self._platform, self._publisher)
                    if time.monotonic() >= self._hires_after and not await record_hires_once(
                        self._sessionmaker, self._platform
                    ):
                        self._hires_after = time.monotonic() + HIRE_RETRY_SECONDS
            except Exception:
                log.exception("relay.failed")
                moved = 0
                await asyncio.sleep(1)
            if moved == 0:
                self._wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), timeout=self._interval)
