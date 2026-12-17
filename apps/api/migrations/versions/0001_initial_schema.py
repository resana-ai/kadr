from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "action_drafts",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("subject_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("requested_by_type", sa.String(length=20), nullable=False),
        sa.Column("requested_by_id", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("executed_by", sa.String(length=40), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_drafts")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_action_drafts_job_id"),
        "action_drafts",
        ["job_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_action_drafts_subject_id"),
        "action_drafts",
        ["subject_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_action_drafts_tenant_id"),
        "action_drafts",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "activities",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=True),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.String(length=60), nullable=True),
        sa.Column("ref", sa.String(length=60), nullable=True),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activities")),
        schema="kadr_api",
    )
    op.create_index(
        "ix_activities_app_at",
        "activities",
        ["tenant_id", "application_id", "at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_activities_job_id"), "activities", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_activities_tenant_id"),
        "activities",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "application_forms",
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column(
            "fields",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "questions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("self_id_enabled", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("job_id", name=op.f("pk_application_forms")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_application_forms_tenant_id"),
        "application_forms",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "applications",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("candidate_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("stage_id", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("source_channel", sa.String(length=60), nullable=True),
        sa.Column("posting_id", sa.String(length=40), nullable=True),
        sa.Column("referrer_user_id", sa.String(length=40), nullable=True),
        sa.Column(
            "extra_sources",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("resume_file_id", sa.String(length=40), nullable=True),
        sa.Column(
            "answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("cover_letter", sa.Text(), nullable=True),
        sa.Column("resana_application_id", sa.String(length=40), nullable=True),
        sa.Column("grant_id", sa.String(length=60), nullable=True),
        sa.Column("rejection_reason_code", sa.String(length=60), nullable=True),
        sa.Column("rejection_send_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_message_id", sa.String(length=40), nullable=True),
        sa.Column("rejected_by", sa.String(length=40), nullable=True),
        sa.Column("rejection_notified", sa.Boolean(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=True),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("stage_entered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_date", sa.String(length=10), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("intake_status", sa.String(length=20), nullable=False),
        sa.Column(
            "knockout_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("screening_status", sa.String(length=20), nullable=False),
        sa.Column("band", sa.String(length=15), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("spam_suspected", sa.Boolean(), nullable=False),
        sa.Column("anon_number", sa.Integer(), nullable=False),
        sa.Column(
            "revealed_to",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("still_reviewing_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_breached", sa.Boolean(), nullable=False),
        sa.Column("previous_stage_id", sa.String(length=40), nullable=True),
        sa.Column("moved_by", sa.String(length=40), nullable=True),
        sa.Column("undo_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("self_id_submitted", sa.Boolean(), nullable=False),
        sa.Column("first_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
        sa.UniqueConstraint(
            "tenant_id",
            "candidate_id",
            "job_id",
            name=op.f("uq_applications_tenant_id_candidate_id_job_id"),
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_applications_candidate_id"),
        "applications",
        ["candidate_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_applications_job_id"), "applications", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        "ix_applications_pipeline",
        "applications",
        ["tenant_id", "job_id", "stage_id", "stage_entered_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        "ix_applications_rejections",
        "applications",
        ["tenant_id", "status", "rejection_send_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_applications_resana_application_id"),
        "applications",
        ["resana_application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_applications_tenant_id"),
        "applications",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.String(length=40), nullable=False),
        sa.Column("subject_version", sa.Integer(), nullable=False),
        sa.Column(
            "approver_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("rule", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "decisions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("requested_by", sa.String(length=40), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_approvals_subject_id"),
        "approvals",
        ["subject_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_approvals_tenant_id"), "approvals", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.String(length=60), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("subject", sa.String(length=80), nullable=False),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forwarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_audit_events_action"), "audit_events", ["action"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_audit_events_forwarded_at"),
        "audit_events",
        ["forwarded_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_audit_events_subject"),
        "audit_events",
        ["subject"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_audit_events_tenant_id"),
        "audit_events",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "automation_rules",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("stage_id", sa.String(length=40), nullable=False),
        sa.Column("trigger", sa.String(length=40), nullable=False),
        sa.Column(
            "conditions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "actions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_automation_rules")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_automation_rules_stage_id"),
        "automation_rules",
        ["stage_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_automation_rules_tenant_id"),
        "automation_rules",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "bulk_operations",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column(
            "application_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "results",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("requested_by", sa.String(length=40), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bulk_operations")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_bulk_operations_tenant_id"),
        "bulk_operations",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "candidate_contacts",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("candidate_id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("value_normalized", sa.String(length=320), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_contacts")),
        sa.UniqueConstraint(
            "tenant_id",
            "kind",
            "value_normalized",
            name=op.f("uq_candidate_contacts_tenant_id_kind_value_normalized"),
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_contacts_candidate_id"),
        "candidate_contacts",
        ["candidate_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_contacts_tenant_id"),
        "candidate_contacts",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "candidate_files",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("candidate_id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=True),
        sa.Column("core_file_id", sa.String(length=60), nullable=True),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("parse_status", sa.String(length=20), nullable=False),
        sa.Column(
            "parsed_pages",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("parse_attempts", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_files")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_files_application_id"),
        "candidate_files",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_files_candidate_id"),
        "candidate_files",
        ["candidate_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_files_tenant_id"),
        "candidate_files",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "candidate_merges",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("kept_id", sa.String(length=40), nullable=False),
        sa.Column("merged_id", sa.String(length=40), nullable=False),
        sa.Column(
            "snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("merged_by", sa.String(length=40), nullable=False),
        sa.Column("merged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_merges")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_merges_kept_id"),
        "candidate_merges",
        ["kept_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_merges_merged_id"),
        "candidate_merges",
        ["merged_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_merges_tenant_id"),
        "candidate_merges",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "candidate_messages",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=4), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("template_id", sa.String(length=40), nullable=True),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("to_address", sa.String(length=320), nullable=True),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("comms_message_id", sa.String(length=60), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("send_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sms_parts", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=60), nullable=False),
        sa.Column("hold_reason", sa.String(length=40), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_messages")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_messages_application_id"),
        "candidate_messages",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        "ix_candidate_messages_due",
        "candidate_messages",
        ["status", "send_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidate_messages_tenant_id"),
        "candidate_messages",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "candidates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("name_latin", sa.String(length=200), nullable=True),
        sa.Column("headline", sa.String(length=300), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column(
            "links",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("resana_user_id", sa.String(length=40), nullable=True),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("talent_pool_opt_in", sa.Boolean(), nullable=False),
        sa.Column("talent_pool_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("merged_into", sa.String(length=40), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "profile",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "field_sources",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("search_compact", sa.Text(), nullable=False),
        sa.Column("name_skeleton", sa.String(length=200), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidates")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidates_merged_into"),
        "candidates",
        ["merged_into"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_candidates_tenant_id"),
        "candidates",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "careers_sites",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("custom_domain", sa.String(length=253), nullable=True),
        sa.Column("domain_status", sa.String(length=20), nullable=False),
        sa.Column(
            "draft",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "published",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("published_version", sa.Integer(), nullable=False),
        sa.Column(
            "versions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("suspended", sa.Boolean(), nullable=False),
        sa.Column("preview_token_hash", sa.String(length=64), nullable=True),
        sa.Column("preview_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_careers_sites")),
        sa.UniqueConstraint("custom_domain", name=op.f("uq_careers_sites_custom_domain")),
        sa.UniqueConstraint("slug", name=op.f("uq_careers_sites_slug")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_careers_sites_tenant_id"),
        "careers_sites",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "criteria",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("skill_ref", sa.String(length=80), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("suggested", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_criteria")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_criteria_job_id"), "criteria", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_criteria_tenant_id"), "criteria", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "deleted_application_counters",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("stage_category", sa.String(length=20), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "reached",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deleted_application_counters")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_deleted_application_counters_job_id"),
        "deleted_application_counters",
        ["job_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_deleted_application_counters_tenant_id"),
        "deleted_application_counters",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "departments",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("parent_id", sa.String(length=40), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_departments")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_departments_tenant_id"),
        "departments",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "dsr_tasks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("core_dsr_id", sa.String(length=60), nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column(
            "subject",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "matched_candidate_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "result",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dsr_tasks")),
        sa.UniqueConstraint("core_dsr_id", name=op.f("uq_dsr_tasks_core_dsr_id")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_dsr_tasks_tenant_id"), "dsr_tasks", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "duplicate_suggestions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("candidate_a", sa.String(length=40), nullable=False),
        sa.Column("candidate_b", sa.String(length=40), nullable=False),
        sa.Column(
            "signals",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("decided_by", sa.String(length=40), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_suggestions")),
        sa.UniqueConstraint(
            "tenant_id",
            "candidate_a",
            "candidate_b",
            name=op.f("uq_duplicate_suggestions_tenant_id_candidate_a_candidate_b"),
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_duplicate_suggestions_tenant_id"),
        "duplicate_suggestions",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column(
            "filters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("requested_by", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("file_id", sa.String(length=60), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_export_jobs")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_export_jobs_tenant_id"),
        "export_jobs",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "follows",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.String(length=40), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follows")),
        sa.UniqueConstraint(
            "tenant_id",
            "user_id",
            "subject_type",
            "subject_id",
            name=op.f("uq_follows_tenant_id_user_id_subject_type_subject_id"),
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_follows_subject_id"), "follows", ["subject_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_follows_tenant_id"), "follows", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_follows_user_id"), "follows", ["user_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "hiring_team_members",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("role_in_job", sa.String(length=30), nullable=False),
        sa.Column("added_by", sa.String(length=40), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hiring_team_members")),
        sa.UniqueConstraint(
            "job_id", "user_id", name=op.f("uq_hiring_team_members_job_id_user_id")
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_hiring_team_members_job_id"),
        "hiring_team_members",
        ["job_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_hiring_team_members_tenant_id"),
        "hiring_team_members",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_hiring_team_members_user_id"),
        "hiring_team_members",
        ["user_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "holidays",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("jalali_year", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holidays")),
        schema="kadr_api",
    )
    op.create_index(op.f("ix_holidays_day"), "holidays", ["day"], unique=False, schema="kadr_api")
    op.create_index(
        op.f("ix_holidays_tenant_id"), "holidays", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "idempotency_keys",
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "headers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("tenant_id", "key", name=op.f("pk_idempotency_keys")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_idempotency_keys_created_at"),
        "idempotency_keys",
        ["created_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("file_id", sa.String(length=60), nullable=True),
        sa.Column(
            "column_map",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "rows",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("succeeded", sa.Integer(), nullable=False),
        sa.Column("failed", sa.Integer(), nullable=False),
        sa.Column(
            "errors",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("requested_by", sa.String(length=40), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_import_batches_tenant_id"),
        "import_batches",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "interviews",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("stage_id", sa.String(length=40), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_min", sa.Integer(), nullable=False),
        sa.Column(
            "interviewers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column("meeting_url", sa.Text(), nullable=True),
        sa.Column(
            "calendar_event_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reschedule_count", sa.Integer(), nullable=False),
        sa.Column("external_ref", sa.String(length=80), nullable=True),
        sa.Column("created_by", sa.String(length=60), nullable=False),
        sa.Column(
            "reminders_sent",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interviews")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_interviews_application_id"),
        "interviews",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_interviews_job_id"), "interviews", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_interviews_starts_at"),
        "interviews",
        ["starts_at"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_interviews_tenant_id"),
        "interviews",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "job_postings",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=60), nullable=False),
        sa.Column("channel_label", sa.String(length=120), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("connection_id", sa.String(length=60), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("variant_text", sa.Text(), nullable=True),
        sa.Column("external_ref", sa.String(length=200), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("tracking_code", sa.String(length=16), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False),
        sa.Column("clicks", sa.Integer(), nullable=False),
        sa.Column("applies", sa.Integer(), nullable=False),
        sa.Column("cost_amount", sa.BigInteger(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("manual_kit", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=40), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_postings")),
        sa.UniqueConstraint("tracking_code", name=op.f("uq_job_postings_tracking_code")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_job_postings_job_id"), "job_postings", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_job_postings_tenant_id"),
        "job_postings",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "job_templates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("department_id", sa.String(length=40), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description_fa", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column(
            "criteria",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "knockouts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("pipeline_id", sa.String(length=40), nullable=True),
        sa.Column(
            "default_team",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("employment_type", sa.String(length=20), nullable=False),
        sa.Column("remote_type", sa.String(length=20), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_templates")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_job_templates_tenant_id"),
        "job_templates",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("title_en", sa.String(length=200), nullable=True),
        sa.Column("department_id", sa.String(length=40), nullable=True),
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("remote_type", sa.String(length=20), nullable=False),
        sa.Column("employment_type", sa.String(length=20), nullable=False),
        sa.Column("seniority", sa.String(length=30), nullable=True),
        sa.Column("salary_min", sa.BigInteger(), nullable=True),
        sa.Column("salary_max", sa.BigInteger(), nullable=True),
        sa.Column("salary_currency", sa.String(length=3), nullable=False),
        sa.Column("salary_period", sa.String(length=10), nullable=False),
        sa.Column("salary_visible", sa.Boolean(), nullable=False),
        sa.Column("description_fa", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column("hired_count", sa.Integer(), nullable=False),
        sa.Column("pipeline_id", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("resana_job_id", sa.String(length=40), nullable=True),
        sa.Column("template_id", sa.String(length=40), nullable=True),
        sa.Column("confidential", sa.Boolean(), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.String(length=40), nullable=False),
        sa.Column("content_version", sa.Integer(), nullable=False),
        sa.Column("approved_version", sa.Integer(), nullable=True),
        sa.Column("criteria_version", sa.Integer(), nullable=False),
        sa.Column("criteria_confirmed_by", sa.String(length=40), nullable=True),
        sa.Column("criteria_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "inclusive_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "inclusive_overrides",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "ai_meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("auto_screen", sa.Boolean(), nullable=False),
        sa.Column("auto_ack", sa.Boolean(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_reason", sa.String(length=20), nullable=True),
        sa.Column("applicant_seq", sa.Integer(), nullable=False),
        sa.Column("inbound_address", sa.String(length=200), nullable=True),
        sa.Column(
            "pending_channels",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("search_compact", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sa.UniqueConstraint("tenant_id", "slug", name=op.f("uq_jobs_tenant_id_slug")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_jobs_tenant_id"), "jobs", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        "ix_jobs_tenant_status", "jobs", ["tenant_id", "status"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "knockout_questions",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer_type", sa.String(length=20), nullable=False),
        sa.Column("expected", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("justification", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knockout_questions")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_knockout_questions_job_id"),
        "knockout_questions",
        ["job_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_knockout_questions_tenant_id"),
        "knockout_questions",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "locations",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("map_url", sa.Text(), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_locations")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_locations_tenant_id"), "locations", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "members",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_members")),
        sa.UniqueConstraint("tenant_id", "user_id", name=op.f("uq_members_tenant_id_user_id")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_members_tenant_id"), "members", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "message_templates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_templates")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_message_templates_tenant_id"),
        "message_templates",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "notes",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("author_type", sa.String(length=20), nullable=False),
        sa.Column("author_id", sa.String(length=60), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "mentions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("visibility", sa.String(length=10), nullable=False),
        sa.Column(
            "history",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notes")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_notes_application_id"),
        "notes",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_notes_tenant_id"), "notes", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "offer_templates",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offer_templates")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_offer_templates_tenant_id"),
        "offer_templates",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "offers",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("template_id", sa.String(length=40), nullable=True),
        sa.Column("compensation_enc", sa.LargeBinary(), nullable=False),
        sa.Column("benefits", sa.Text(), nullable=True),
        sa.Column("start_date", sa.String(length=10), nullable=False),
        sa.Column("employment_type", sa.String(length=20), nullable=False),
        sa.Column("probation_months", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("approved_version", sa.Integer(), nullable=True),
        sa.Column("document_id", sa.String(length=60), nullable=True),
        sa.Column("document_url", sa.Text(), nullable=True),
        sa.Column("doc_hash", sa.String(length=64), nullable=True),
        sa.Column("rendered_html", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decline_reason_code", sa.String(length=60), nullable=True),
        sa.Column("acceptance", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.String(length=40), nullable=False),
        sa.Column(
            "reminders_sent",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offers")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_offers_application_id"),
        "offers",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(op.f("ix_offers_job_id"), "offers", ["job_id"], unique=False, schema="kadr_api")
    op.create_index(
        op.f("ix_offers_tenant_id"), "offers", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        "uq_offers_one_active",
        "offers",
        ["application_id"],
        unique=True,
        schema="kadr_api",
        postgresql_where=sa.text("status IN ('draft','pending_approval','approved','sent')"),
    )
    op.create_table(
        "org_settings",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_org_settings")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_org_settings_tenant_id"),
        "org_settings",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "orgs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("plan", sa.String(length=30), nullable=False),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orgs")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_orgs_tenant_id"), "orgs", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("topic", sa.String(length=120), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_outbox_published_at"), "outbox", ["published_at"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_outbox_tenant_id"), "outbox", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "pipelines",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_template", sa.Boolean(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pipelines")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_pipelines_job_id"), "pipelines", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_pipelines_tenant_id"), "pipelines", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "portal_tokens",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portal_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_portal_tokens_token_hash")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_portal_tokens_application_id"),
        "portal_tokens",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_portal_tokens_tenant_id"),
        "portal_tokens",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "processed_events",
        sa.Column("consumer", sa.String(length=60), nullable=False),
        sa.Column("event_id", sa.String(length=60), nullable=False),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_events")),
        schema="kadr_api",
    )
    op.create_table(
        "referrals",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("referrer_user_id", sa.String(length=40), nullable=False),
        sa.Column("candidate_id", sa.String(length=40), nullable=True),
        sa.Column("application_id", sa.String(length=40), nullable=True),
        sa.Column("relationship", sa.String(length=60), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("link_code", sa.String(length=16), nullable=True),
        sa.Column("external_ref", sa.String(length=80), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_referrals")),
        sa.UniqueConstraint("link_code", name=op.f("uq_referrals_link_code")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_referrals_job_id"), "referrals", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_referrals_tenant_id"), "referrals", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "rejection_reasons",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("label_fa", sa.String(length=200), nullable=False),
        sa.Column("label_en", sa.String(length=200), nullable=False),
        sa.Column("candidate_facing", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rejection_reasons")),
        sa.UniqueConstraint("tenant_id", "code", name=op.f("uq_rejection_reasons_tenant_id_code")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_rejection_reasons_tenant_id"),
        "rejection_reasons",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "review_requests",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reviewer_id", sa.String(length=40), nullable=True),
        sa.Column("previous_decider_id", sa.String(length=40), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reminders_sent",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_requests")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_review_requests_application_id"),
        "review_requests",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_review_requests_tenant_id"),
        "review_requests",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "saved_views",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("scope", sa.String(length=30), nullable=False),
        sa.Column(
            "filters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("sort", sa.String(length=60), nullable=True),
        sa.Column(
            "columns",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_views")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_saved_views_tenant_id"),
        "saved_views",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "scheduling_links",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("interview_id", sa.String(length=40), nullable=False),
        sa.Column(
            "slots",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("chosen_slot_id", sa.String(length=40), nullable=True),
        sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expired_alerted", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scheduling_links")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_scheduling_links_interview_id"),
        "scheduling_links",
        ["interview_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_scheduling_links_tenant_id"),
        "scheduling_links",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "scorecards",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("interview_id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("interviewer_id", sa.String(length=40), nullable=False),
        sa.Column(
            "attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("recommendation", sa.String(length=12), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "history",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scorecards")),
        sa.UniqueConstraint(
            "interview_id", "interviewer_id", name=op.f("uq_scorecards_interview_id_interviewer_id")
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_scorecards_application_id"),
        "scorecards",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_scorecards_interview_id"),
        "scorecards",
        ["interview_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_scorecards_tenant_id"),
        "scorecards",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "screening_results",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("criteria_version", sa.Integer(), nullable=False),
        sa.Column(
            "criteria",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "knockouts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("match_score", sa.Float(), nullable=True),
        sa.Column("band", sa.String(length=15), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("prompt_version", sa.String(length=120), nullable=False),
        sa.Column("review_status", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by", sa.String(length=40), nullable=True),
        sa.Column("override_band", sa.String(length=15), nullable=True),
        sa.Column("override_reason", sa.String(length=60), nullable=True),
        sa.Column("override_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current", sa.Boolean(), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_screening_results")),
        sa.UniqueConstraint(
            "application_id",
            "criteria_version",
            name=op.f("uq_screening_results_application_id_criteria_version"),
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_screening_results_application_id"),
        "screening_results",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_screening_results_tenant_id"),
        "screening_results",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "self_ids",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("consent_ref", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_self_ids")),
        sa.UniqueConstraint("application_id", name=op.f("uq_self_ids_application_id")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_self_ids_job_id"), "self_ids", ["job_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_self_ids_tenant_id"), "self_ids", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "tags",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("tenant_id", "name", name=op.f("uq_tags_tenant_id_name")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_tags_tenant_id"), "tags", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "tracking_clicks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("posting_id", sa.String(length=40), nullable=False),
        sa.Column("visitor_hash", sa.String(length=64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tracking_clicks")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_tracking_clicks_posting_id"),
        "tracking_clicks",
        ["posting_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_tracking_clicks_tenant_id"),
        "tracking_clicks",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "user_settings",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_settings")),
        sa.UniqueConstraint(
            "tenant_id", "user_id", name=op.f("uq_user_settings_tenant_id_user_id")
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_user_settings_tenant_id"),
        "user_settings",
        ["tenant_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_table(
        "votes",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("vote", sa.String(length=12), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_votes")),
        sa.UniqueConstraint(
            "application_id", "user_id", name=op.f("uq_votes_application_id_user_id")
        ),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_votes_application_id"),
        "votes",
        ["application_id"],
        unique=False,
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_votes_tenant_id"), "votes", ["tenant_id"], unique=False, schema="kadr_api"
    )
    op.create_table(
        "stages",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("pipeline_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("core_status", sa.String(length=20), nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=True),
        sa.Column("anonymous", sa.Boolean(), nullable=False),
        sa.Column("kit", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["pipeline_id"],
            ["kadr_api.pipelines.id"],
            name=op.f("fk_stages_pipeline_id_pipelines"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stages")),
        schema="kadr_api",
    )
    op.create_index(
        op.f("ix_stages_pipeline_id"), "stages", ["pipeline_id"], unique=False, schema="kadr_api"
    )
    op.create_index(
        op.f("ix_stages_tenant_id"), "stages", ["tenant_id"], unique=False, schema="kadr_api"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_stages_tenant_id"), table_name="stages", schema="kadr_api")
    op.drop_index(op.f("ix_stages_pipeline_id"), table_name="stages", schema="kadr_api")
    op.drop_table("stages", schema="kadr_api")
    op.drop_index(op.f("ix_votes_tenant_id"), table_name="votes", schema="kadr_api")
    op.drop_index(op.f("ix_votes_application_id"), table_name="votes", schema="kadr_api")
    op.drop_table("votes", schema="kadr_api")
    op.drop_index(op.f("ix_user_settings_tenant_id"), table_name="user_settings", schema="kadr_api")
    op.drop_table("user_settings", schema="kadr_api")
    op.drop_index(
        op.f("ix_tracking_clicks_tenant_id"), table_name="tracking_clicks", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_tracking_clicks_posting_id"), table_name="tracking_clicks", schema="kadr_api"
    )
    op.drop_table("tracking_clicks", schema="kadr_api")
    op.drop_index(op.f("ix_tags_tenant_id"), table_name="tags", schema="kadr_api")
    op.drop_table("tags", schema="kadr_api")
    op.drop_index(op.f("ix_self_ids_tenant_id"), table_name="self_ids", schema="kadr_api")
    op.drop_index(op.f("ix_self_ids_job_id"), table_name="self_ids", schema="kadr_api")
    op.drop_table("self_ids", schema="kadr_api")
    op.drop_index(
        op.f("ix_screening_results_tenant_id"), table_name="screening_results", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_screening_results_application_id"),
        table_name="screening_results",
        schema="kadr_api",
    )
    op.drop_table("screening_results", schema="kadr_api")
    op.drop_index(op.f("ix_scorecards_tenant_id"), table_name="scorecards", schema="kadr_api")
    op.drop_index(op.f("ix_scorecards_interview_id"), table_name="scorecards", schema="kadr_api")
    op.drop_index(op.f("ix_scorecards_application_id"), table_name="scorecards", schema="kadr_api")
    op.drop_table("scorecards", schema="kadr_api")
    op.drop_index(
        op.f("ix_scheduling_links_tenant_id"), table_name="scheduling_links", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_scheduling_links_interview_id"), table_name="scheduling_links", schema="kadr_api"
    )
    op.drop_table("scheduling_links", schema="kadr_api")
    op.drop_index(op.f("ix_saved_views_tenant_id"), table_name="saved_views", schema="kadr_api")
    op.drop_table("saved_views", schema="kadr_api")
    op.drop_index(
        op.f("ix_review_requests_tenant_id"), table_name="review_requests", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_review_requests_application_id"), table_name="review_requests", schema="kadr_api"
    )
    op.drop_table("review_requests", schema="kadr_api")
    op.drop_index(
        op.f("ix_rejection_reasons_tenant_id"), table_name="rejection_reasons", schema="kadr_api"
    )
    op.drop_table("rejection_reasons", schema="kadr_api")
    op.drop_index(op.f("ix_referrals_tenant_id"), table_name="referrals", schema="kadr_api")
    op.drop_index(op.f("ix_referrals_job_id"), table_name="referrals", schema="kadr_api")
    op.drop_table("referrals", schema="kadr_api")
    op.drop_table("processed_events", schema="kadr_api")
    op.drop_index(op.f("ix_portal_tokens_tenant_id"), table_name="portal_tokens", schema="kadr_api")
    op.drop_index(
        op.f("ix_portal_tokens_application_id"), table_name="portal_tokens", schema="kadr_api"
    )
    op.drop_table("portal_tokens", schema="kadr_api")
    op.drop_index(op.f("ix_pipelines_tenant_id"), table_name="pipelines", schema="kadr_api")
    op.drop_index(op.f("ix_pipelines_job_id"), table_name="pipelines", schema="kadr_api")
    op.drop_table("pipelines", schema="kadr_api")
    op.drop_index(op.f("ix_outbox_tenant_id"), table_name="outbox", schema="kadr_api")
    op.drop_index(op.f("ix_outbox_published_at"), table_name="outbox", schema="kadr_api")
    op.drop_table("outbox", schema="kadr_api")
    op.drop_index(op.f("ix_orgs_tenant_id"), table_name="orgs", schema="kadr_api")
    op.drop_table("orgs", schema="kadr_api")
    op.drop_index(op.f("ix_org_settings_tenant_id"), table_name="org_settings", schema="kadr_api")
    op.drop_table("org_settings", schema="kadr_api")
    op.drop_index(
        "uq_offers_one_active",
        table_name="offers",
        schema="kadr_api",
        postgresql_where=sa.text("status IN ('draft','pending_approval','approved','sent')"),
    )
    op.drop_index(op.f("ix_offers_tenant_id"), table_name="offers", schema="kadr_api")
    op.drop_index(op.f("ix_offers_job_id"), table_name="offers", schema="kadr_api")
    op.drop_index(op.f("ix_offers_application_id"), table_name="offers", schema="kadr_api")
    op.drop_table("offers", schema="kadr_api")
    op.drop_index(
        op.f("ix_offer_templates_tenant_id"), table_name="offer_templates", schema="kadr_api"
    )
    op.drop_table("offer_templates", schema="kadr_api")
    op.drop_index(op.f("ix_notes_tenant_id"), table_name="notes", schema="kadr_api")
    op.drop_index(op.f("ix_notes_application_id"), table_name="notes", schema="kadr_api")
    op.drop_table("notes", schema="kadr_api")
    op.drop_index(
        op.f("ix_message_templates_tenant_id"), table_name="message_templates", schema="kadr_api"
    )
    op.drop_table("message_templates", schema="kadr_api")
    op.drop_index(op.f("ix_members_tenant_id"), table_name="members", schema="kadr_api")
    op.drop_table("members", schema="kadr_api")
    op.drop_index(op.f("ix_locations_tenant_id"), table_name="locations", schema="kadr_api")
    op.drop_table("locations", schema="kadr_api")
    op.drop_index(
        op.f("ix_knockout_questions_tenant_id"), table_name="knockout_questions", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_knockout_questions_job_id"), table_name="knockout_questions", schema="kadr_api"
    )
    op.drop_table("knockout_questions", schema="kadr_api")
    op.drop_index("ix_jobs_tenant_status", table_name="jobs", schema="kadr_api")
    op.drop_index(op.f("ix_jobs_tenant_id"), table_name="jobs", schema="kadr_api")
    op.drop_table("jobs", schema="kadr_api")
    op.drop_index(op.f("ix_job_templates_tenant_id"), table_name="job_templates", schema="kadr_api")
    op.drop_table("job_templates", schema="kadr_api")
    op.drop_index(op.f("ix_job_postings_tenant_id"), table_name="job_postings", schema="kadr_api")
    op.drop_index(op.f("ix_job_postings_job_id"), table_name="job_postings", schema="kadr_api")
    op.drop_table("job_postings", schema="kadr_api")
    op.drop_index(op.f("ix_interviews_tenant_id"), table_name="interviews", schema="kadr_api")
    op.drop_index(op.f("ix_interviews_starts_at"), table_name="interviews", schema="kadr_api")
    op.drop_index(op.f("ix_interviews_job_id"), table_name="interviews", schema="kadr_api")
    op.drop_index(op.f("ix_interviews_application_id"), table_name="interviews", schema="kadr_api")
    op.drop_table("interviews", schema="kadr_api")
    op.drop_index(
        op.f("ix_import_batches_tenant_id"), table_name="import_batches", schema="kadr_api"
    )
    op.drop_table("import_batches", schema="kadr_api")
    op.drop_index(
        op.f("ix_idempotency_keys_created_at"), table_name="idempotency_keys", schema="kadr_api"
    )
    op.drop_table("idempotency_keys", schema="kadr_api")
    op.drop_index(op.f("ix_holidays_tenant_id"), table_name="holidays", schema="kadr_api")
    op.drop_index(op.f("ix_holidays_day"), table_name="holidays", schema="kadr_api")
    op.drop_table("holidays", schema="kadr_api")
    op.drop_index(
        op.f("ix_hiring_team_members_user_id"), table_name="hiring_team_members", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_hiring_team_members_tenant_id"),
        table_name="hiring_team_members",
        schema="kadr_api",
    )
    op.drop_index(
        op.f("ix_hiring_team_members_job_id"), table_name="hiring_team_members", schema="kadr_api"
    )
    op.drop_table("hiring_team_members", schema="kadr_api")
    op.drop_index(op.f("ix_follows_user_id"), table_name="follows", schema="kadr_api")
    op.drop_index(op.f("ix_follows_tenant_id"), table_name="follows", schema="kadr_api")
    op.drop_index(op.f("ix_follows_subject_id"), table_name="follows", schema="kadr_api")
    op.drop_table("follows", schema="kadr_api")
    op.drop_index(op.f("ix_export_jobs_tenant_id"), table_name="export_jobs", schema="kadr_api")
    op.drop_table("export_jobs", schema="kadr_api")
    op.drop_index(
        op.f("ix_duplicate_suggestions_tenant_id"),
        table_name="duplicate_suggestions",
        schema="kadr_api",
    )
    op.drop_table("duplicate_suggestions", schema="kadr_api")
    op.drop_index(op.f("ix_dsr_tasks_tenant_id"), table_name="dsr_tasks", schema="kadr_api")
    op.drop_table("dsr_tasks", schema="kadr_api")
    op.drop_index(op.f("ix_departments_tenant_id"), table_name="departments", schema="kadr_api")
    op.drop_table("departments", schema="kadr_api")
    op.drop_index(
        op.f("ix_deleted_application_counters_tenant_id"),
        table_name="deleted_application_counters",
        schema="kadr_api",
    )
    op.drop_index(
        op.f("ix_deleted_application_counters_job_id"),
        table_name="deleted_application_counters",
        schema="kadr_api",
    )
    op.drop_table("deleted_application_counters", schema="kadr_api")
    op.drop_index(op.f("ix_criteria_tenant_id"), table_name="criteria", schema="kadr_api")
    op.drop_index(op.f("ix_criteria_job_id"), table_name="criteria", schema="kadr_api")
    op.drop_table("criteria", schema="kadr_api")
    op.drop_index(op.f("ix_careers_sites_tenant_id"), table_name="careers_sites", schema="kadr_api")
    op.drop_table("careers_sites", schema="kadr_api")
    op.drop_index(op.f("ix_candidates_tenant_id"), table_name="candidates", schema="kadr_api")
    op.drop_index(op.f("ix_candidates_merged_into"), table_name="candidates", schema="kadr_api")
    op.drop_table("candidates", schema="kadr_api")
    op.drop_index(
        op.f("ix_candidate_messages_tenant_id"), table_name="candidate_messages", schema="kadr_api"
    )
    op.drop_index("ix_candidate_messages_due", table_name="candidate_messages", schema="kadr_api")
    op.drop_index(
        op.f("ix_candidate_messages_application_id"),
        table_name="candidate_messages",
        schema="kadr_api",
    )
    op.drop_table("candidate_messages", schema="kadr_api")
    op.drop_index(
        op.f("ix_candidate_merges_tenant_id"), table_name="candidate_merges", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_candidate_merges_merged_id"), table_name="candidate_merges", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_candidate_merges_kept_id"), table_name="candidate_merges", schema="kadr_api"
    )
    op.drop_table("candidate_merges", schema="kadr_api")
    op.drop_index(
        op.f("ix_candidate_files_tenant_id"), table_name="candidate_files", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_candidate_files_candidate_id"), table_name="candidate_files", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_candidate_files_application_id"), table_name="candidate_files", schema="kadr_api"
    )
    op.drop_table("candidate_files", schema="kadr_api")
    op.drop_index(
        op.f("ix_candidate_contacts_tenant_id"), table_name="candidate_contacts", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_candidate_contacts_candidate_id"),
        table_name="candidate_contacts",
        schema="kadr_api",
    )
    op.drop_table("candidate_contacts", schema="kadr_api")
    op.drop_index(
        op.f("ix_bulk_operations_tenant_id"), table_name="bulk_operations", schema="kadr_api"
    )
    op.drop_table("bulk_operations", schema="kadr_api")
    op.drop_index(
        op.f("ix_automation_rules_tenant_id"), table_name="automation_rules", schema="kadr_api"
    )
    op.drop_index(
        op.f("ix_automation_rules_stage_id"), table_name="automation_rules", schema="kadr_api"
    )
    op.drop_table("automation_rules", schema="kadr_api")
    op.drop_index(op.f("ix_audit_events_tenant_id"), table_name="audit_events", schema="kadr_api")
    op.drop_index(op.f("ix_audit_events_subject"), table_name="audit_events", schema="kadr_api")
    op.drop_index(
        op.f("ix_audit_events_forwarded_at"), table_name="audit_events", schema="kadr_api"
    )
    op.drop_index(op.f("ix_audit_events_action"), table_name="audit_events", schema="kadr_api")
    op.drop_table("audit_events", schema="kadr_api")
    op.drop_index(op.f("ix_approvals_tenant_id"), table_name="approvals", schema="kadr_api")
    op.drop_index(op.f("ix_approvals_subject_id"), table_name="approvals", schema="kadr_api")
    op.drop_table("approvals", schema="kadr_api")
    op.drop_index(op.f("ix_applications_tenant_id"), table_name="applications", schema="kadr_api")
    op.drop_index(
        op.f("ix_applications_resana_application_id"), table_name="applications", schema="kadr_api"
    )
    op.drop_index("ix_applications_rejections", table_name="applications", schema="kadr_api")
    op.drop_index("ix_applications_pipeline", table_name="applications", schema="kadr_api")
    op.drop_index(op.f("ix_applications_job_id"), table_name="applications", schema="kadr_api")
    op.drop_index(
        op.f("ix_applications_candidate_id"), table_name="applications", schema="kadr_api"
    )
    op.drop_table("applications", schema="kadr_api")
    op.drop_index(
        op.f("ix_application_forms_tenant_id"), table_name="application_forms", schema="kadr_api"
    )
    op.drop_table("application_forms", schema="kadr_api")
    op.drop_index(op.f("ix_activities_tenant_id"), table_name="activities", schema="kadr_api")
    op.drop_index(op.f("ix_activities_job_id"), table_name="activities", schema="kadr_api")
    op.drop_index("ix_activities_app_at", table_name="activities", schema="kadr_api")
    op.drop_table("activities", schema="kadr_api")
    op.drop_index(op.f("ix_action_drafts_tenant_id"), table_name="action_drafts", schema="kadr_api")
    op.drop_index(
        op.f("ix_action_drafts_subject_id"), table_name="action_drafts", schema="kadr_api"
    )
    op.drop_index(op.f("ix_action_drafts_job_id"), table_name="action_drafts", schema="kadr_api")
    op.drop_table("action_drafts", schema="kadr_api")
