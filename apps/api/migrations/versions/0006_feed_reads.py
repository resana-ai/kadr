from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.rls_bypass', true) = 'on'"
)


def upgrade() -> None:
    op.create_table(
        "feed_reads",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("board", sa.String(length=40), nullable=False),
        sa.Column("reads", sa.Integer(), nullable=False),
        sa.Column("jobs", sa.Integer(), nullable=False),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_agent", sa.String(length=200), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feed_reads")),
        sa.UniqueConstraint("tenant_id", "board", name=op.f("uq_feed_reads_tenant_id_board")),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_feed_reads_tenant_id"), "feed_reads", ["tenant_id"], unique=False, schema=SCHEMA
    )
    op.execute(f"ALTER TABLE {SCHEMA}.feed_reads ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {SCHEMA}.feed_reads FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {SCHEMA}.feed_reads "
        f"USING ({POLICY}) WITH CHECK ({POLICY})"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {SCHEMA}.feed_reads")
    op.drop_index(op.f("ix_feed_reads_tenant_id"), table_name="feed_reads", schema=SCHEMA)
    op.drop_table("feed_reads", schema=SCHEMA)
