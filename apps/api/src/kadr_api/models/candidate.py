from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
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


class Candidate(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "candidates"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    name_latin: Mapped[str | None] = mapped_column(String(200), nullable=True)
    headline: Mapped[str | None] = mapped_column(String(300), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    links: Mapped[list[str]] = jsonb(list)
    resana_user_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tags: Mapped[list[str]] = jsonb(list)
    talent_pool_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    talent_pool_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merged_into: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    profile: Mapped[dict[str, Any]] = jsonb(dict)
    field_sources: Mapped[dict[str, Any]] = jsonb(dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    search_compact: Mapped[str] = mapped_column(Text, default="")
    name_skeleton: Mapped[str] = mapped_column(String(200), default="")


class CandidateContact(TenantMixin, Base):
    __tablename__ = "candidate_contacts"
    __table_args__ = (
        Index(
            "uq_candidate_contacts_owner",
            "tenant_id",
            "kind",
            "value_normalized",
            unique=True,
            postgresql_where=text("NOT claimed"),
        ),
        Index("ix_candidate_contacts_value", "tenant_id", "kind", "value_normalized"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    value_normalized: Mapped[str] = mapped_column(String(320))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)
    claimed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class CandidateFile(TenantMixin, TimestampMixin, Base):
    __tablename__ = "candidate_files"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(40), index=True)
    application_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    core_file_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    name: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="resume")
    parse_status: Mapped[str] = mapped_column(String(20), default="pending")
    parsed_pages: Mapped[list[str]] = jsonb(list)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    parse_attempts: Mapped[int] = mapped_column(Integer, default=0)


class DuplicateSuggestion(TenantMixin, TimestampMixin, Base):
    __tablename__ = "duplicate_suggestions"
    __table_args__ = (UniqueConstraint("tenant_id", "candidate_a", "candidate_b"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    candidate_a: Mapped[str] = mapped_column(String(40))
    candidate_b: Mapped[str] = mapped_column(String(40))
    signals: Mapped[list[str]] = jsonb(list)
    confidence: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="open")
    decided_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CandidateMerge(TenantMixin, Base):
    __tablename__ = "candidate_merges"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kept_id: Mapped[str] = mapped_column(String(40), index=True)
    merged_id: Mapped[str] = mapped_column(String(40), index=True)
    snapshot: Mapped[dict[str, Any]] = jsonb(dict)
    merged_by: Mapped[str] = mapped_column(String(40))
    merged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Application(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("tenant_id", "candidate_id", "job_id"),
        Index("ix_applications_pipeline", "tenant_id", "job_id", "stage_id", "stage_entered_at"),
        Index("ix_applications_rejections", "tenant_id", "status", "rejection_send_at"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(40), index=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    stage_id: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="active")
    source_type: Mapped[str] = mapped_column(String(20))
    source_channel: Mapped[str | None] = mapped_column(String(60), nullable=True)
    posting_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    referrer_user_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    extra_sources: Mapped[list[dict[str, Any]]] = jsonb(list)
    resume_file_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    answers: Mapped[list[dict[str, Any]]] = jsonb(list)
    cover_letter: Mapped[str | None] = mapped_column(Text, nullable=True)
    resana_application_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    locale: Mapped[str] = mapped_column(String(5), default="en", server_default="en")
    grant_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    rejection_reason_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    rejection_send_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rejection_message_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rejection_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    owner_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tags: Mapped[list[str]] = jsonb(list)
    stage_entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    intake_status: Mapped[str] = mapped_column(String(20), default="pending")
    knockout_flags: Mapped[list[dict[str, Any]]] = jsonb(list)
    screening_status: Mapped[str] = mapped_column(String(20), default="pending")
    band: Mapped[str | None] = mapped_column(String(15), nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    spam_suspected: Mapped[bool] = mapped_column(Boolean, default=False)
    anon_number: Mapped[int] = mapped_column(Integer, default=0)
    revealed_to: Mapped[list[str]] = jsonb(list)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    still_reviewing_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    previous_stage_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    moved_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    undo_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    self_id_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    first_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Activity(TenantMixin, Base):
    __tablename__ = "activities"
    __table_args__ = (
        Index("ix_activities_app_at", "tenant_id", "application_id", "at"),
        Index("ix_activities_ref_at", "tenant_id", "ref", "at"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    actor_type: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    meta: Mapped[dict[str, Any]] = jsonb(dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScreeningResult(TenantMixin, TimestampMixin, Base):
    __tablename__ = "screening_results"
    __table_args__ = (UniqueConstraint("application_id", "criteria_version"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    criteria_version: Mapped[int] = mapped_column(Integer)
    criteria: Mapped[list[dict[str, Any]]] = jsonb(list)
    knockouts: Mapped[list[dict[str, Any]]] = jsonb(list)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    band: Mapped[str] = mapped_column(String(15))
    model_version: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(120))
    review_status: Mapped[str] = mapped_column(String(20), default="pending")
    reviewed_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    override_band: Mapped[str | None] = mapped_column(String(15), nullable=True)
    override_reason: Mapped[str | None] = mapped_column(String(60), nullable=True)
    override_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current: Mapped[bool] = mapped_column(Boolean, default=True)


class Note(TenantMixin, TimestampMixin, Base):
    __tablename__ = "notes"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    author_type: Mapped[str] = mapped_column(String(20), default="user")
    author_id: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    mentions: Mapped[list[str]] = jsonb(list)
    visibility: Mapped[str] = mapped_column(String(10), default="team")
    history: Mapped[list[dict[str, Any]]] = jsonb(list)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VoteRow(TenantMixin, TimestampMixin, Base):
    __tablename__ = "votes"
    __table_args__ = (UniqueConstraint("application_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(40))
    vote: Mapped[str] = mapped_column(String(12))


class Follow(TenantMixin, Base):
    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "subject_type", "subject_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[str] = mapped_column(String(40), index=True)


class ReviewRequest(TenantMixin, TimestampMixin, Base):
    __tablename__ = "review_requests"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    reviewer_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    previous_decider_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminders_sent: Mapped[list[int]] = jsonb(list)


class SelfId(TenantMixin, Base):
    __tablename__ = "self_ids"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), unique=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    consent_ref: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Referral(TenantMixin, TimestampMixin, Base):
    __tablename__ = "referrals"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(40), index=True)
    referrer_user_id: Mapped[str] = mapped_column(String(40))
    candidate_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    application_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    relationship_: Mapped[str | None] = mapped_column("relationship", String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="link")
    source: Mapped[str] = mapped_column(String(20), default="kadr_link")
    link_code: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True)
    external_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)


class PortalToken(TenantMixin, Base):
    __tablename__ = "portal_tokens"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(40), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
