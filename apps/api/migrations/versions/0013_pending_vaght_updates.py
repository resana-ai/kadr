import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

SCHEMA = "kadr_api"
TABLE = "pending_vaght_updates"
POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.rls_bypass', true) = 'on'"
)


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.String(40), primary_key=True),
        sa.Column("event_id", sa.String(40), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(40),
            sa.ForeignKey("kadr_api.applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("candidate_id", sa.String(40), nullable=False),
        sa.Column("depends_on", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("party", sa.String(5), nullable=True),
        sa.Column("reverted", sa.Boolean(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('vaght.booking.rescheduled', 'vaght.booking.cancelled', "
            "'vaght.booking.completed', 'vaght.booking.no_show')",
            name=op.f("ck_pending_vaght_updates_updates_only"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_pending_vaght_updates_application_id", TABLE, ["application_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_vaght_waiting",
        TABLE,
        ["tenant_id", "application_id", "depends_on", "occurred_at"],
        schema=SCHEMA,
    )
    op.create_index("ix_vaght_expiry", TABLE, ["tenant_id", "expires_at"], schema=SCHEMA)
    op.execute(f"ALTER TABLE {SCHEMA}.{TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {SCHEMA}.{TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {SCHEMA}.{TABLE} USING ({POLICY}) WITH CHECK ({POLICY})"
    )


def downgrade() -> None:
    op.drop_table(TABLE, schema=SCHEMA)
