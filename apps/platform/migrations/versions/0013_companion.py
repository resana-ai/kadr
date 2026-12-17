from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def _json(name: str, empty: str) -> sa.Column[object]:
    return sa.Column(name, JSONB, nullable=False, server_default=sa.text(f"'{empty}'::jsonb"))


def upgrade() -> None:
    op.create_table(
        "companion_pairings",
        sa.Column("code_hash", sa.String(64), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_companion_pairings_user_id", "companion_pairings", ["user_id"], schema=SCHEMA
    )
    op.create_table(
        "companion_devices",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("browser", sa.String(60), nullable=False, server_default=""),
        sa.Column("version", sa.String(20), nullable=False, server_default=""),
        sa.Column("token_hash", sa.String(64), nullable=False),
        _json("sites", "[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("token_hash", name="uq_companion_devices_token_hash"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_companion_devices_org_user", "companion_devices", ["org_id", "user_id"], schema=SCHEMA
    )
    op.create_table(
        "companion_tasks",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("ref", sa.String(120)),
        sa.Column("title", sa.String(200), nullable=False),
        _json("payload", "{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("user_id", sa.String(40)),
        sa.Column("device_id", sa.String(40)),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress", sa.String(200)),
        _json("attention", "{}"),
        _json("result", "{}"),
        sa.Column("error", sa.Text()),
        sa.Column("error_code", sa.String(40)),
        sa.Column("idempotency_key", sa.String(120)),
        sa.Column("created_by", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True)),
        sa.Column("claimed_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "idempotency_key", name="uq_companion_tasks_org_key"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_companion_tasks_org_status",
        "companion_tasks",
        ["org_id", "status", "created_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_companion_tasks_ref", "companion_tasks", ["org_id", "product", "ref"], schema=SCHEMA
    )
    op.create_table(
        "companion_sites",
        sa.Column("org_id", sa.String(40), primary_key=True),
        sa.Column("provider", sa.String(40), primary_key=True),
        sa.Column("page", sa.String(40), primary_key=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("companion_sites", schema=SCHEMA)
    op.drop_table("companion_tasks", schema=SCHEMA)
    op.drop_table("companion_devices", schema=SCHEMA)
    op.drop_table("companion_pairings", schema=SCHEMA)
