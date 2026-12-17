from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "platform"


def upgrade() -> None:
    op.create_table(
        "vector_chunks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("product", sa.String(40), nullable=False),
        sa.Column("org_id", sa.String(40), nullable=False),
        sa.Column("collection", sa.String(60), nullable=False),
        sa.Column("doc_id", sa.String(120), nullable=False),
        sa.Column("chunk", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column(
            "embedding",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_vector_chunks_scope",
        "vector_chunks",
        ["product", "org_id", "collection"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_vector_chunks_doc",
        "vector_chunks",
        ["product", "org_id", "collection", "doc_id"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_vector_chunks_doc", table_name="vector_chunks", schema=SCHEMA)
    op.drop_index("ix_vector_chunks_scope", table_name="vector_chunks", schema=SCHEMA)
    op.drop_table("vector_chunks", schema=SCHEMA)
