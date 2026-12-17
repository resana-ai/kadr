from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def upgrade() -> None:
    op.create_table(
        "copilot_automations",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("trigger", sa.String(120), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(5), nullable=False, server_default="en"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("runs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_run_id", sa.String(40)),
        sa.Column("last_fired_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_copilot_automations_trigger",
        "copilot_automations",
        ["org_id", "trigger"],
        schema=SCHEMA,
    )
    op.add_column("copilot_runs", sa.Column("automation_id", sa.String(40)), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("copilot_runs", "automation_id", schema=SCHEMA)
    op.drop_index("ix_copilot_automations_trigger", table_name="copilot_automations", schema=SCHEMA)
    op.drop_table("copilot_automations", schema=SCHEMA)
