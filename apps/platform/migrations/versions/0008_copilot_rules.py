from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def upgrade() -> None:
    op.add_column(
        "copilot_settings",
        sa.Column("model", sa.String(40), nullable=False, server_default="resana-chat"),
        schema=SCHEMA,
    )
    op.add_column(
        "copilot_settings",
        sa.Column(
            "tool_rules",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("copilot_settings", "tool_rules", schema=SCHEMA)
    op.drop_column("copilot_settings", "model", schema=SCHEMA)
