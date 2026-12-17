from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.rls_bypass', true) = 'on'"
)


def upgrade() -> None:
    op.create_table(
        "board_applicants",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=False),
        sa.Column("board", sa.String(length=40), nullable=False),
        sa.Column("ref", sa.String(length=300), nullable=False),
        sa.Column("posting_id", sa.String(length=40), nullable=True),
        sa.Column("candidate_id", sa.String(length=40), nullable=False),
        sa.Column("application_id", sa.String(length=40), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_board_applicants")),
        sa.UniqueConstraint(
            "tenant_id",
            "job_id",
            "board",
            "ref",
            name=op.f("uq_board_applicants_tenant_id_job_id_board_ref"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_board_applicants_tenant_id"),
        "board_applicants",
        ["tenant_id"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_board_applicants_job_id"),
        "board_applicants",
        ["job_id"],
        unique=False,
        schema=SCHEMA,
    )
    op.execute(f"ALTER TABLE {SCHEMA}.board_applicants ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {SCHEMA}.board_applicants FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {SCHEMA}.board_applicants "
        f"USING ({POLICY}) WITH CHECK ({POLICY})"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {SCHEMA}.board_applicants")
    op.drop_index(op.f("ix_board_applicants_job_id"), table_name="board_applicants", schema=SCHEMA)
    op.drop_index(
        op.f("ix_board_applicants_tenant_id"), table_name="board_applicants", schema=SCHEMA
    )
    op.drop_table("board_applicants", schema=SCHEMA)
