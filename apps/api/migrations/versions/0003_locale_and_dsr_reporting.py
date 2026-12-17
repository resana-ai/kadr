from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "applications",
        sa.Column("locale", sa.String(length=5), nullable=False, server_default="fa"),
        schema="kadr_api",
    )
    op.add_column(
        "orgs", sa.Column("name_en", sa.String(length=200), nullable=True), schema="kadr_api"
    )
    op.add_column(
        "dsr_tasks",
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True),
        schema="kadr_api",
    )
    op.alter_column(
        "dsr_tasks",
        "core_dsr_id",
        type_=sa.String(length=120),
        existing_type=sa.String(length=60),
        schema="kadr_api",
    )


def downgrade() -> None:
    op.alter_column(
        "dsr_tasks",
        "core_dsr_id",
        type_=sa.String(length=60),
        existing_type=sa.String(length=120),
        schema="kadr_api",
    )
    op.drop_column("dsr_tasks", "reported_at", schema="kadr_api")
    op.drop_column("orgs", "name_en", schema="kadr_api")
    op.drop_column("applications", "locale", schema="kadr_api")
