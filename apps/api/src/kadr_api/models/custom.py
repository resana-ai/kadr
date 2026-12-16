from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kadr_api.models.base import Base, TenantMixin, TimestampMixin, VersionMixin, jsonb


class AutomationRun(TenantMixin, TimestampMixin, Base):
    __tablename__ = "automation_runs"
    __table_args__ = (UniqueConstraint("rule_id", "key"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(40), index=True)
    key: Mapped[str] = mapped_column(String(120))
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    trigger: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="done")
    checks: Mapped[list[dict[str, Any]]] = jsonb(list)
    results: Mapped[list[dict[str, Any]]] = jsonb(list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CustomField(TenantMixin, TimestampMixin, Base):
    __tablename__ = "custom_fields"
    __table_args__ = (UniqueConstraint("tenant_id", "key"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    key: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str | None] = mapped_column(String(120), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    options: Mapped[list[str]] = jsonb(list)
    hint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    from_resume: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class CustomFieldValue(TenantMixin, TimestampMixin, Base):
    __tablename__ = "custom_field_values"
    __table_args__ = (UniqueConstraint("application_id", "field_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    field_id: Mapped[str] = mapped_column(String(40), index=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    value: Mapped[Any] = jsonb()
    status: Mapped[str] = mapped_column(String(20), default="confirmed")
    source: Mapped[str] = mapped_column(String(20), default="person")
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedReport(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "saved_reports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(200))
    spec: Mapped[dict[str, Any]] = jsonb(dict)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    sentence: Mapped[str | None] = mapped_column(Text, nullable=True)


class EarlierApplicant(TenantMixin, TimestampMixin, Base):
    __tablename__ = "earlier_applicants"
    __table_args__ = (UniqueConstraint("job_id", "candidate_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    candidate_id: Mapped[str] = mapped_column(String(40), index=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20), default="found")
    reasons: Mapped[list[dict[str, Any]]] = jsonb(list)
    matched: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    criteria_version: Mapped[int] = mapped_column(Integer, default=1)
    model_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
