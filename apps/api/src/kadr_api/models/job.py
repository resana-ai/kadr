from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kadr_api.models.base import Base, TenantMixin, TimestampMixin, VersionMixin, jsonb, utcnow


class Pipeline(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "pipelines"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    is_template: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    stages: Mapped[list[Stage]] = relationship(
        back_populates="pipeline",
        order_by="Stage.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Stage(TenantMixin, Base):
    __tablename__ = "stages"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    pipeline_id: Mapped[str] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str | None] = mapped_column(String(120), nullable=True)
    position: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(20))
    core_status: Mapped[str] = mapped_column(String(20))
    sla_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    kit: Mapped[dict[str, Any] | None] = jsonb()
    pipeline: Mapped[Pipeline] = relationship(back_populates="stages")


class AutomationRule(TenantMixin, TimestampMixin, Base):
    __tablename__ = "automation_rules"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    stage_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    trigger: Mapped[str] = mapped_column(String(40), default="stage_entered")
    after_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match: Mapped[str] = mapped_column(String(5), default="all", server_default="all")
    conditions: Mapped[list[dict[str, Any]]] = jsonb(list)
    actions: Mapped[list[dict[str, Any]]] = jsonb(list)
    approval: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    include_existing: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sentence: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    active_since: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )


class Job(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        Index("ix_jobs_tenant_status", "tenant_id", "status"),
        Index(
            "ix_jobs_draft_due_at",
            "draft_due_at",
            postgresql_where=text("draft_due_at IS NOT NULL"),
        ),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    slug: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    remote_type: Mapped[str] = mapped_column(String(20), default="onsite")
    employment_type: Mapped[str] = mapped_column(String(20), default="full_time")
    seniority: Mapped[str | None] = mapped_column(String(30), nullable=True)
    salary_min: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(3), default="IRR")
    salary_period: Mapped[str] = mapped_column(String(10), default="monthly")
    salary_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    description_fa: Mapped[str] = mapped_column(Text, default="")
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    headcount: Mapped[int] = mapped_column(Integer, default=1)
    hired_count: Mapped[int] = mapped_column(Integer, default=0)
    pipeline_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    resana_job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    template_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confidential: Mapped[bool] = mapped_column(Boolean, default=False)
    owner_id: Mapped[str] = mapped_column(String(40))
    created_by: Mapped[str] = mapped_column(String(40))
    content_version: Mapped[int] = mapped_column(Integer, default=1)
    approved_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    criteria_version: Mapped[int] = mapped_column(Integer, default=1)
    criteria_confirmed_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    criteria_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    inclusive_flags: Mapped[list[dict[str, Any]]] = jsonb(list)
    inclusive_overrides: Mapped[list[dict[str, Any]]] = jsonb(list)
    ai_meta: Mapped[dict[str, Any]] = jsonb(dict)
    draft_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_screen: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_ack: Mapped[bool] = mapped_column(Boolean, default=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    earlier_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    applicant_seq: Mapped[int] = mapped_column(Integer, default=0)
    inbound_address: Mapped[str | None] = mapped_column(String(200), nullable=True)
    pending_channels: Mapped[list[dict[str, Any]]] = jsonb(list)
    search_compact: Mapped[str] = mapped_column(Text, default="")


class Criterion(TenantMixin, Base):
    __tablename__ = "criteria"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(10))
    weight: Mapped[int] = mapped_column(Integer, default=2)
    skill_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    suggested: Mapped[bool] = mapped_column(Boolean, default=False)


class KnockoutQuestion(TenantMixin, Base):
    __tablename__ = "knockout_questions"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer_type: Mapped[str] = mapped_column(String(20), default="yes_no")
    expected: Mapped[Any] = jsonb()
    justification: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)


class ApplicationForm(TenantMixin, VersionMixin, Base):
    __tablename__ = "application_forms"
    job_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    fields: Mapped[list[dict[str, Any]]] = jsonb(list)
    questions: Mapped[list[dict[str, Any]]] = jsonb(list)
    self_id_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class HiringTeamMember(TenantMixin, Base):
    __tablename__ = "hiring_team_members"
    __table_args__ = (UniqueConstraint("job_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    role_in_job: Mapped[str] = mapped_column(String(30))
    added_by: Mapped[str] = mapped_column(String(40))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobTemplate(TenantMixin, TimestampMixin, Base):
    __tablename__ = "job_templates"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    description_fa: Mapped[str] = mapped_column(Text, default="")
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria: Mapped[list[dict[str, Any]]] = jsonb(list)
    knockouts: Mapped[list[dict[str, Any]]] = jsonb(list)
    pipeline_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    default_team: Mapped[list[dict[str, Any]]] = jsonb(list)
    employment_type: Mapped[str] = mapped_column(String(20), default="full_time")
    remote_type: Mapped[str] = mapped_column(String(20), default="onsite")


class Approval(TenantMixin, TimestampMixin, Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[str] = mapped_column(String(40), index=True)
    subject_version: Mapped[int] = mapped_column(Integer)
    approver_ids: Mapped[list[str]] = jsonb(list)
    rule: Mapped[str] = mapped_column(String(10), default="any")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    decisions: Mapped[list[dict[str, Any]]] = jsonb(list)
    requested_by: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = jsonb(dict)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JobPosting(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint("tracking_code"),
        Index(
            "ix_job_postings_text_due_at",
            "text_due_at",
            postgresql_where=text("text_due_at IS NOT NULL"),
        ),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    channel: Mapped[str] = mapped_column(String(60))
    channel_label: Mapped[str] = mapped_column(String(120), default="")
    mode: Mapped[str] = mapped_column(String(20))
    connection_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    variant_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    tracking_code: Mapped[str] = mapped_column(String(16))
    views: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    applies: Mapped[int] = mapped_column(Integer, default=0)
    cost_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_kit: Mapped[dict[str, Any] | None] = jsonb()
    text_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[str] = mapped_column(String(40))


class TrackingClick(TenantMixin, Base):
    __tablename__ = "tracking_clicks"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    posting_id: Mapped[str] = mapped_column(String(40), index=True)
    visitor_hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FeedRead(TenantMixin, Base):
    __tablename__ = "feed_reads"
    __table_args__ = (UniqueConstraint("tenant_id", "board"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    board: Mapped[str] = mapped_column(String(40))
    reads: Mapped[int] = mapped_column(Integer, default=0)
    jobs: Mapped[int] = mapped_column(Integer, default=0)
    last_read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_agent: Mapped[str] = mapped_column(String(200), default="")


class BoardApplicant(TenantMixin, Base):
    __tablename__ = "board_applicants"
    __table_args__ = (UniqueConstraint("tenant_id", "job_id", "board", "ref"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    board: Mapped[str] = mapped_column(String(40))
    ref: Mapped[str] = mapped_column(String(300))
    posting_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    candidate_id: Mapped[str] = mapped_column(String(40))
    application_id: Mapped[str] = mapped_column(String(40))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
