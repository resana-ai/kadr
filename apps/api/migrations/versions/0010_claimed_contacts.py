from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"
TABLE = "candidate_contacts"
UNIQUE = "uq_candidate_contacts_tenant_id_kind_value_normalized"
COLUMNS = ["tenant_id", "kind", "value_normalized"]


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column("claimed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema=SCHEMA,
    )
    op.drop_constraint(op.f(UNIQUE), TABLE, schema=SCHEMA, type_="unique")
    op.create_index(
        "uq_candidate_contacts_owner",
        TABLE,
        COLUMNS,
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("NOT claimed"),
    )
    op.create_index("ix_candidate_contacts_value", TABLE, COLUMNS, schema=SCHEMA)


def downgrade() -> None:
    op.execute(f"DELETE FROM {SCHEMA}.{TABLE} WHERE claimed")
    op.drop_index("ix_candidate_contacts_value", table_name=TABLE, schema=SCHEMA)
    op.drop_index("uq_candidate_contacts_owner", table_name=TABLE, schema=SCHEMA)
    op.create_unique_constraint(op.f(UNIQUE), TABLE, COLUMNS, schema=SCHEMA)
    op.drop_column(TABLE, "claimed", schema=SCHEMA)
