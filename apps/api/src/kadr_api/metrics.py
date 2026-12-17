import time
from datetime import timedelta

from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kadr_api.db import system_session
from kadr_api.models import Application, AuditEvent, DsrTask, Outbox

REQUESTS = Counter(
    "kadr_http_requests_total", "HTTP requests answered by kadr-api", ["method", "route", "status"]
)
DURATION = Histogram(
    "kadr_http_request_duration_seconds",
    "Time kadr-api spent answering a request",
    ["method", "route"],
    buckets=(0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 2.0, 5.0, 10.0),
)
OUTBOX_PENDING = Gauge("kadr_outbox_pending", "Outbox rows not yet published to Kafka")
OUTBOX_AGE = Gauge(
    "kadr_outbox_oldest_age_seconds", "Age of the oldest outbox row not yet published"
)
REFUSED = Gauge(
    "kadr_outbox_refused",
    "Rows set aside; deletion is about the erased or exported data of a person",
    ["kind"],
)
ANSWER_LATE = timedelta(hours=1)
SCREENING = Gauge(
    "kadr_applications_screening", "Active applications by screening status", ["status"]
)
SKIPPED = frozenset({"/metrics", "/livez", "/readyz"})
WATCHED = ("pending", "pending_ai", "pending_quota", "awaiting_criteria")


class MetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status = 500

        async def capture(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            if route not in SKIPPED:
                REQUESTS.labels(scope["method"], route, str(status)).inc()
                DURATION.labels(scope["method"], route).observe(time.perf_counter() - start)


async def refresh_backlog(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    async with system_session(sessionmaker) as session:
        pending, age = (
            await session.execute(
                select(
                    func.count(),
                    func.coalesce(
                        func.extract("epoch", func.now() - func.min(Outbox.created_at)), 0
                    ),
                ).where(Outbox.published_at.is_(None), Outbox.refused.is_(None))
            )
        ).one()
        refused = {"deletion": 0, "entry": 0}
        for model in (Outbox, AuditEvent):
            marks = await session.execute(
                select(model.refused, func.count())
                .where(model.refused.is_not(None))
                .group_by(model.refused)
            )
            for kind, number in marks:
                refused[str(kind)] += int(number)
        refused["deletion"] += (
            await session.scalar(
                select(func.count())
                .select_from(DsrTask)
                .where(
                    DsrTask.core_dsr_id.is_not(None),
                    DsrTask.status == "completed",
                    DsrTask.reported_at.is_(None),
                    DsrTask.updated_at < func.now() - ANSWER_LATE,
                )
            )
            or 0
        )
        rows = (
            await session.execute(
                select(Application.screening_status, func.count())
                .where(
                    Application.status == "active",
                    Application.screening_status.in_(WATCHED),
                )
                .group_by(Application.screening_status)
            )
        ).all()
    OUTBOX_PENDING.set(pending)
    OUTBOX_AGE.set(float(age or 0))
    for kind, number in refused.items():
        REFUSED.labels(kind).set(number)
    counts = dict(rows)
    for status in WATCHED:
        SCREENING.labels(status).set(counts.get(status, 0))
