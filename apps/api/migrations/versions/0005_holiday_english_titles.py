from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "holidays", sa.Column("title_en", sa.String(200), nullable=True), schema="kadr_api"
    )


def downgrade() -> None:
    op.drop_column("holidays", "title_en", schema="kadr_api")
