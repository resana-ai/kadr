from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from kadr_api.models.base import Base, TenantMixin, TimestampMixin, VersionMixin, jsonb


class Interview(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "interviews"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    stage_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_min: Mapped[int] = mapped_column(Integer, default=60)
    interviewers: Mapped[list[str]] = jsonb(list)
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    meeting_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    calendar_event_ids: Mapped[list[str]] = jsonb(list)
    provider: Mapped[str] = mapped_column(String(10), default="kadr")
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    reschedule_count: Mapped[int] = mapped_column(Integer, default=0)
    external_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_by: Mapped[str] = mapped_column(String(60))
    reminders_sent: Mapped[list[str]] = jsonb(list)


class SchedulingLink(TenantMixin, TimestampMixin, Base):
    __tablename__ = "scheduling_links"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    interview_id: Mapped[str] = mapped_column(String(40), index=True)
    slots: Mapped[list[dict[str, Any]]] = jsonb(list)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    chosen_slot_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expired_alerted: Mapped[bool] = mapped_column(Boolean, default=False)


class Scorecard(TenantMixin, TimestampMixin, Base):
    __tablename__ = "scorecards"
    __table_args__ = (UniqueConstraint("interview_id", "interviewer_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    interview_id: Mapped[str] = mapped_column(String(40), index=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    interviewer_id: Mapped[str] = mapped_column(String(40))
    attributes: Mapped[list[dict[str, Any]]] = jsonb(list)
    recommendation: Mapped[str] = mapped_column(String(12))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    history: Mapped[list[dict[str, Any]]] = jsonb(list)


class OfferTemplate(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "offer_templates"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    body_html: Mapped[str] = mapped_column(Text)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)


class Offer(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        Index(
            "uq_offers_one_active",
            "application_id",
            unique=True,
            postgresql_where=text("status IN ('draft','pending_approval','approved','sent')"),
        ),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    template_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    compensation_enc: Mapped[bytes] = mapped_column(LargeBinary)
    benefits: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[str] = mapped_column(String(10))
    employment_type: Mapped[str] = mapped_column(String(20))
    probation_months: Mapped[int] = mapped_column(Integer, default=3)
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    approved_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rendered_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decline_reason_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    acceptance: Mapped[dict[str, Any] | None] = jsonb()
    created_by: Mapped[str] = mapped_column(String(40))
    reminders_sent: Mapped[list[str]] = jsonb(list)


class ActionDraft(TenantMixin, TimestampMixin, Base):
    __tablename__ = "action_drafts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    subject_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    payload: Mapped[dict[str, Any]] = jsonb(dict)
    requested_by_type: Mapped[str] = mapped_column(String(20))
    requested_by_id: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    executed_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MessageTemplate(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "message_templates"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(10))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    name: Mapped[str] = mapped_column(String(200), default="")
    subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(10), default="org")
    owner_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class CandidateMessage(TenantMixin, TimestampMixin, Base):
    __tablename__ = "candidate_messages"
    __table_args__ = (Index("ix_candidate_messages_due", "status", "send_at"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    direction: Mapped[str] = mapped_column(String(4), default="out")
    kind: Mapped[str] = mapped_column(String(20))
    template_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    channel: Mapped[str] = mapped_column(String(10))
    to_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str] = mapped_column(Text)
    comms_message_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    send_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sms_parts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(60), default="system")
    hold_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
