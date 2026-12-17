from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.rls_bypass', true) = 'on'"
)

INDEXES = {
    "automation_runs": ("tenant_id", "rule_id", "application_id", "job_id"),
    "custom_fields": ("tenant_id", "job_id"),
    "custom_field_values": ("tenant_id", "field_id", "application_id", "job_id"),
    "saved_reports": ("tenant_id", "owner_id"),
}


def _id() -> sa.Column[str]:
    return sa.Column("id", sa.String(length=40), nullable=False)


def _tail() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
    ]


def _json(name: str, default: str | None) -> sa.Column[object]:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        server_default=sa.text(f"'{default}'::jsonb") if default else None,
        nullable=default is None,
    )


def upgrade() -> None:
    rules = "automation_rules"
    op.alter_column(rules, "stage_id", nullable=True, schema=SCHEMA)
    for column in (
        sa.Column("name", sa.String(length=200), server_default="", nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("after_hours", sa.Integer(), nullable=True),
        sa.Column("match", sa.String(length=5), server_default="all", nullable=False),
        sa.Column("approval", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("include_existing", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("sentence", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=40), nullable=True),
        sa.Column(
            "active_since",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    ):
        op.add_column(rules, column, schema=SCHEMA)
    op.create_index(op.f("ix_automation_rules_job_id"), rules, ["job_id"], schema=SCHEMA)
    op.execute(
        f"UPDATE {SCHEMA}.automation_rules SET conditions = '[]'::jsonb "
        "WHERE jsonb_typeof(conditions) <> 'array'"
    )
    op.execute(
        f"UPDATE {SCHEMA}.automation_rules r SET job_id = p.job_id "
        f"FROM {SCHEMA}.stages s JOIN {SCHEMA}.pipelines p ON p.id = s.pipeline_id "
        "WHERE s.id = r.stage_id AND p.job_id IS NOT NULL"
    )
    op.alter_column(rules, "conditions", server_default=sa.text("'[]'::jsonb"), schema=SCHEMA)
    op.create_table(
        "automation_runs",
        _id(),
        sa.Column("rule_id", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("trigger", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        _json("checks", "[]"),
        _json("results", "[]"),
        sa.Column("error", sa.Text(), nullable=True),
        *_tail(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_automation_runs")),
        sa.UniqueConstraint("rule_id", "key", name=op.f("uq_automation_runs_rule_id_key")),
        schema=SCHEMA,
    )
    op.create_table(
        "custom_fields",
        _id(),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("label_en", sa.String(length=120), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        _json("options", "[]"),
        sa.Column("hint", sa.String(length=500), nullable=True),
        sa.Column("from_resume", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        *_tail(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_custom_fields")),
        sa.UniqueConstraint("tenant_id", "key", name=op.f("uq_custom_fields_tenant_id_key")),
        schema=SCHEMA,
    )
    op.create_table(
        "custom_field_values",
        _id(),
        sa.Column("field_id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        _json("value", None),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("prompt_version", sa.String(length=120), nullable=True),
        sa.Column("model_version", sa.String(length=80), nullable=True),
        sa.Column("decided_by", sa.String(length=40), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        *_tail(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_custom_field_values")),
        sa.UniqueConstraint(
            "application_id",
            "field_id",
            name=op.f("uq_custom_field_values_application_id_field_id"),
        ),
        schema=SCHEMA,
    )
    op.create_table(
        "saved_reports",
        _id(),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        _json("spec", "{}"),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("sentence", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        *_tail(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_reports")),
        schema=SCHEMA,
    )
    for table, columns in INDEXES.items():
        for column in columns:
            op.create_index(op.f(f"ix_{table}_{column}"), table, [column], schema=SCHEMA)
        op.execute(f"ALTER TABLE {SCHEMA}.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {SCHEMA}.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {SCHEMA}.{table} "
            f"USING ({POLICY}) WITH CHECK ({POLICY})"
        )


def downgrade() -> None:
    for table in reversed(INDEXES):
        op.drop_table(table, schema=SCHEMA)
    rules = "automation_rules"
    op.execute(f"DELETE FROM {SCHEMA}.{rules} WHERE stage_id IS NULL")
    op.execute(f"UPDATE {SCHEMA}.{rules} SET conditions = '{{}}'::jsonb")
    op.alter_column(rules, "conditions", server_default=sa.text("'{}'::jsonb"), schema=SCHEMA)
    op.drop_index(op.f("ix_automation_rules_job_id"), table_name=rules, schema=SCHEMA)
    for name in (
        "active_since",
        "created_by",
        "sentence",
        "include_existing",
        "approval",
        "match",
        "after_hours",
        "job_id",
        "name",
    ):
        op.drop_column(rules, name, schema=SCHEMA)
    op.alter_column(rules, "stage_id", nullable=False, schema=SCHEMA)
