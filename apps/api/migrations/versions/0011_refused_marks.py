from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"
TABLES = ("outbox", "audit_events")
DUE = (("jobs", "draft_due_at"), ("job_postings", "text_due_at"))


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("refused", sa.String(20), nullable=True), schema=SCHEMA)
        op.create_index(
            f"ix_{table}_refused",
            table,
            ["refused"],
            schema=SCHEMA,
            postgresql_where=sa.text("refused IS NOT NULL"),
        )
    for table, column in DUE:
        op.add_column(
            table, sa.Column(column, sa.DateTime(timezone=True), nullable=True), schema=SCHEMA
        )
        op.create_index(
            f"ix_{table}_{column}",
            table,
            [column],
            schema=SCHEMA,
            postgresql_where=sa.text(f"{column} IS NOT NULL"),
        )


def downgrade() -> None:
    for table, column in DUE:
        op.drop_index(f"ix_{table}_{column}", table_name=table, schema=SCHEMA)
        op.drop_column(table, column, schema=SCHEMA)
    op.execute(
        f"UPDATE {SCHEMA}.outbox SET published_at = now() "
        "WHERE topic IN ('kadr-int.again', 'core-dsr-answers') AND published_at IS NULL"
    )
    for table in TABLES:
        op.drop_index(f"ix_{table}_refused", table_name=table, schema=SCHEMA)
        op.drop_column(table, "refused", schema=SCHEMA)
