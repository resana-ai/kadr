from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def _named_list(name: str) -> sa.Column[object]:
    return sa.Column(name, JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"))


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_by", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.add_column("copilot_runs", sa.Column("parent_id", sa.String(40)), schema=SCHEMA)
    op.add_column("copilot_runs", sa.Column("agent", sa.String(60)), schema=SCHEMA)
    op.add_column("copilot_runs", _named_list("skills"), schema=SCHEMA)
    op.create_index("ix_copilot_runs_parent_id", "copilot_runs", ["parent_id"], schema=SCHEMA)
    op.add_column("copilot_automations", sa.Column("agent", sa.String(60)), schema=SCHEMA)
    op.add_column(
        "copilot_settings",
        sa.Column("disabled", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_table(
        "copilot_skills",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        _named_list("tools"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_stamps(),
        sa.UniqueConstraint("org_id", "slug", name="uq_copilot_skills_slug"),
        schema=SCHEMA,
    )
    op.create_index("ix_copilot_skills_org_id", "copilot_skills", ["org_id"], schema=SCHEMA)
    op.create_table(
        "copilot_agents",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        _named_list("products"),
        _named_list("tools"),
        _named_list("skills"),
        sa.Column("model", sa.String(40)),
        sa.Column("max_steps", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_stamps(),
        sa.UniqueConstraint("org_id", "slug", name="uq_copilot_agents_slug"),
        schema=SCHEMA,
    )
    op.create_index("ix_copilot_agents_org_id", "copilot_agents", ["org_id"], schema=SCHEMA)
    op.create_table(
        "mcp_connectors",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(24), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("header_name", sa.String(80)),
        sa.Column("secret", sa.Text()),
        sa.Column("trust", sa.String(20), nullable=False, server_default="ask"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        _named_list("tools"),
        sa.Column("refreshed_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        *_stamps(),
        sa.UniqueConstraint("org_id", "slug", name="uq_mcp_connectors_slug"),
        schema=SCHEMA,
    )
    op.create_index("ix_mcp_connectors_org_id", "mcp_connectors", ["org_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_index("ix_mcp_connectors_org_id", table_name="mcp_connectors", schema=SCHEMA)
    op.drop_table("mcp_connectors", schema=SCHEMA)
    op.drop_index("ix_copilot_agents_org_id", table_name="copilot_agents", schema=SCHEMA)
    op.drop_table("copilot_agents", schema=SCHEMA)
    op.drop_index("ix_copilot_skills_org_id", table_name="copilot_skills", schema=SCHEMA)
    op.drop_table("copilot_skills", schema=SCHEMA)
    op.drop_column("copilot_settings", "disabled", schema=SCHEMA)
    op.drop_column("copilot_automations", "agent", schema=SCHEMA)
    op.drop_index("ix_copilot_runs_parent_id", table_name="copilot_runs", schema=SCHEMA)
    op.drop_column("copilot_runs", "skills", schema=SCHEMA)
    op.drop_column("copilot_runs", "agent", schema=SCHEMA)
    op.drop_column("copilot_runs", "parent_id", schema=SCHEMA)
