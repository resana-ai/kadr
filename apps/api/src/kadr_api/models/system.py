from datetime import datetime
from typing import Any, Literal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from kadr_api.models.base import Base, TenantMixin, TimestampMixin, VersionMixin, jsonb, utcnow


class CareersSite(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "careers_sites"
    __table_args__ = (UniqueConstraint("slug"), UniqueConstraint("custom_domain"))
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    slug: Mapped[str] = mapped_column(String(80))
    custom_domain: Mapped[str | None] = mapped_column(String(253), nullable=True)
    domain_status: Mapped[str] = mapped_column(String(20), default="none")
    draft: Mapped[dict[str, Any]] = jsonb(dict)
    published: Mapped[dict[str, Any]] = jsonb(dict)
    published_version: Mapped[int] = mapped_column(Integer, default=0)
    versions: Mapped[list[dict[str, Any]]] = jsonb(list)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    preview_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preview_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Outbox(TenantMixin, Base):
    __tablename__ = "outbox"
    __table_args__ = (
        Index("ix_outbox_refused", "refused", postgresql_where=text("refused IS NOT NULL")),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    topic: Mapped[str] = mapped_column(String(120))
    key: Mapped[str] = mapped_column(String(80))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    refused: Mapped[str | None] = mapped_column(String(20), nullable=True)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"
    consumer: Mapped[str] = mapped_column(String(60), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PendingVaghtUpdate(Base):
    __tablename__ = "pending_vaght_updates"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('vaght.booking.rescheduled', 'vaght.booking.cancelled', "
            "'vaght.booking.completed', 'vaght.booking.no_show')",
            name="updates_only",
        ),
        Index("ix_vaght_waiting", "tenant_id", "application_id", "depends_on", "occurred_at"),
        Index("ix_vaght_expiry", "tenant_id", "expires_at"),
    )
    tenant_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(
        ForeignKey("kadr_api.applications.id", ondelete="CASCADE"), index=True
    )
    candidate_id: Mapped[str] = mapped_column(String(40))
    depends_on: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40))
    party: Mapped[Literal["host", "guest"] | None] = mapped_column(String(5))
    reverted: Mapped[bool] = mapped_column(Boolean)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    tenant_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    body: Mapped[Any] = jsonb()
    headers: Mapped[dict[str, str]] = jsonb(dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, index=True
    )


class AuditEvent(TenantMixin, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_refused", "refused", postgresql_where=text("refused IS NOT NULL")),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    actor_type: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(60), index=True)
    subject: Mapped[str] = mapped_column(String(80), index=True)
    meta: Mapped[dict[str, Any]] = jsonb(dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    forwarded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    refused: Mapped[str | None] = mapped_column(String(20), nullable=True)


class BulkOperation(TenantMixin, TimestampMixin, Base):
    __tablename__ = "bulk_operations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    action: Mapped[str] = mapped_column(String(20))
    application_ids: Mapped[list[str]] = jsonb(list)
    params: Mapped[dict[str, Any]] = jsonb(dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    results: Mapped[list[dict[str, Any]]] = jsonb(list)
    requested_by: Mapped[str] = mapped_column(String(40))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExportJob(TenantMixin, TimestampMixin, Base):
    __tablename__ = "export_jobs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    filters: Mapped[dict[str, Any]] = jsonb(dict)
    requested_by: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    file_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportBatch(TenantMixin, TimestampMixin, Base):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    job_id: Mapped[str] = mapped_column(String(40))
    file_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    column_map: Mapped[dict[str, str]] = jsonb(dict)
    rows: Mapped[list[dict[str, Any]]] = jsonb(list)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    total: Mapped[int] = mapped_column(Integer, default=0)
    succeeded: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[dict[str, Any]]] = jsonb(list)
    requested_by: Mapped[str] = mapped_column(String(40))


class DsrTask(TenantMixin, TimestampMixin, Base):
    __tablename__ = "dsr_tasks"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    core_dsr_id: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    subject: Mapped[dict[str, Any]] = jsonb(dict)
    matched_candidate_ids: Mapped[list[str]] = jsonb(list)
    status: Mapped[str] = mapped_column(String(20), default="open")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict[str, Any]] = jsonb(dict)
    source: Mapped[str] = mapped_column(String(20), default="core")
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RetentionHold(TenantMixin, Base):
    __tablename__ = "deleted_application_counters"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    stage_category: Mapped[str] = mapped_column(String(20))
    source_type: Mapped[str] = mapped_column(String(20))
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reached: Mapped[list[str]] = jsonb(list)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
