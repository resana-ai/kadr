from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def _jsonb(name: str) -> sa.Column[object]:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )


def upgrade() -> None:
    op.add_column("users", sa.Column("sso_subject", sa.String(255)), schema=SCHEMA)
    op.create_index(
        "uq_users_sso_subject",
        "users",
        ["sso_subject"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("sso_subject IS NOT NULL"),
    )
    op.add_column(
        "oauth_clients",
        sa.Column(
            "allowed_scopes",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        schema=SCHEMA,
    )
    op.add_column("products", _jsonb("gateway"), schema=SCHEMA)
    op.add_column("products", _jsonb("actions"), schema=SCHEMA)
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("agent", sa.String(80), nullable=False),
        sa.Column("org_id", sa.String(40)),
        sa.Column("tenant", sa.String(80)),
        sa.Column("subject", sa.String(80)),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("action_class", sa.String(20), nullable=False),
        sa.Column("summary", sa.Text()),
        _jsonb("payload"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("idempotency_key", sa.String(200)),
        sa.Column("decided_by", sa.String(80)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        _jsonb("decision_payload"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("product", "idempotency_key", name="uq_approvals_idempotency"),
        schema=SCHEMA,
    )
    op.create_index("ix_approvals_org_status", "approvals", ["org_id", "status"], schema=SCHEMA)
    op.create_index(
        "ix_approvals_subject_status", "approvals", ["subject", "status"], schema=SCHEMA
    )
    op.create_table(
        "agent_memory",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("agent", sa.String(80), nullable=False),
        sa.Column("tenant", sa.String(80), nullable=False),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("product", "agent", "tenant", "key", name="uq_agent_memory_key"),
        schema=SCHEMA,
    )
    op.create_index("ix_agent_memory_tenant", "agent_memory", ["tenant"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_index("ix_agent_memory_tenant", table_name="agent_memory", schema=SCHEMA)
    op.drop_table("agent_memory", schema=SCHEMA)
    op.drop_index("ix_approvals_subject_status", table_name="approvals", schema=SCHEMA)
    op.drop_index("ix_approvals_org_status", table_name="approvals", schema=SCHEMA)
    op.drop_table("approvals", schema=SCHEMA)
    op.drop_column("products", "actions", schema=SCHEMA)
    op.drop_column("products", "gateway", schema=SCHEMA)
    op.drop_column("oauth_clients", "allowed_scopes", schema=SCHEMA)
    op.drop_index("uq_users_sso_subject", table_name="users", schema=SCHEMA)
    op.drop_column("users", "sso_subject", schema=SCHEMA)
