from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def _jsonb(name: str, default: str) -> sa.Column[object]:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
        server_default=sa.text(f"'{default}'::jsonb"),
    )


def upgrade() -> None:
    op.create_table(
        "copilot_runs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(40), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(5), nullable=False, server_default="en"),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        _jsonb("steps", "[]"),
        sa.Column("answer", sa.Text()),
        sa.Column("pending_approval_id", sa.String(40)),
        sa.Column("model", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_index("ix_copilot_runs_org_id", "copilot_runs", ["org_id"], schema=SCHEMA)
    op.create_index(
        "ix_copilot_runs_user", "copilot_runs", ["user_id", "created_at"], schema=SCHEMA
    )
    op.create_table(
        "copilot_settings",
        sa.Column("org_id", sa.String(40), primary_key=True),
        sa.Column("autonomy", sa.String(20), nullable=False, server_default="ask"),
        _jsonb("products", "[]"),
        sa.Column("max_steps", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("instructions", sa.Text()),
        sa.Column("updated_by", sa.String(40)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("copilot_settings", schema=SCHEMA)
    op.drop_index("ix_copilot_runs_user", table_name="copilot_runs", schema=SCHEMA)
    op.drop_index("ix_copilot_runs_org_id", table_name="copilot_runs", schema=SCHEMA)
    op.drop_table("copilot_runs", schema=SCHEMA)
