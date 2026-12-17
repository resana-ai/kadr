from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_activities_ref_at", "activities", ["tenant_id", "ref", "at"], schema="kadr_api"
    )


def downgrade() -> None:
    op.drop_index("ix_activities_ref_at", table_name="activities", schema="kadr_api")
