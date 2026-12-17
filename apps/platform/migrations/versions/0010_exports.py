from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def upgrade() -> None:
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(40), nullable=False),
        sa.Column("schedule_id", sa.String(40)),
        sa.Column("dataset", sa.String(120), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("arguments", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("options", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("via", sa.String(80), nullable=False, server_default="web"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_id", sa.String(40)),
        sa.Column("size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_export_jobs_org_created", "export_jobs", ["org_id", "created_at"], schema=SCHEMA
    )
    op.create_index("ix_export_jobs_status", "export_jobs", ["status", "created_at"], schema=SCHEMA)
    op.create_table(
        "export_schedules",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("dataset", sa.String(120), nullable=False),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("arguments", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("options", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("cadence", sa.String(10), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("day", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("hour", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("recipients", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("runs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True)),
        sa.Column("last_job_id", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_index("ix_export_schedules_org_id", "export_schedules", ["org_id"], schema=SCHEMA)
    op.create_index(
        "ix_export_schedules_due", "export_schedules", ["enabled", "next_run_at"], schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_index("ix_export_schedules_due", table_name="export_schedules", schema=SCHEMA)
    op.drop_index("ix_export_schedules_org_id", table_name="export_schedules", schema=SCHEMA)
    op.drop_table("export_schedules", schema=SCHEMA)
    op.drop_index("ix_export_jobs_status", table_name="export_jobs", schema=SCHEMA)
    op.drop_index("ix_export_jobs_org_created", table_name="export_jobs", schema=SCHEMA)
    op.drop_table("export_jobs", schema=SCHEMA)
