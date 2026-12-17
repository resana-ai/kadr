from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "kadr_api"

NON_TENANT = ("holidays", "processed_events", "idempotency_keys", "alembic_version")

POLICY = (
    "tenant_id = current_setting('app.tenant_id', true) "
    "OR current_setting('app.rls_bypass', true) = 'on'"
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        f"""
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = '{SCHEMA}' AND tablename NOT IN {NON_TENANT!r} LOOP
            EXECUTE format('ALTER TABLE {SCHEMA}.%I ENABLE ROW LEVEL SECURITY', t.tablename);
            EXECUTE format('ALTER TABLE {SCHEMA}.%I FORCE ROW LEVEL SECURITY', t.tablename);
            EXECUTE format('CREATE POLICY tenant_isolation ON {SCHEMA}.%I USING ({POLICY.replace("'", "''")}) WITH CHECK ({POLICY.replace("'", "''")})', t.tablename);
          END LOOP;
        END $$;
        """
    )
    op.execute(
        f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kadr_app') THEN
            GRANT USAGE ON SCHEMA {SCHEMA} TO kadr_app;
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {SCHEMA} TO kadr_app;
            ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO kadr_app;
          END IF;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kadr_reports') THEN
            GRANT USAGE ON SCHEMA {SCHEMA} TO kadr_reports;
          END IF;
        END $$;
        """
    )
    op.execute(
        f"CREATE INDEX ix_candidates_search_trgm ON {SCHEMA}.candidates USING gin (search_compact gin_trgm_ops)"
    )
    op.execute(
        f"CREATE INDEX ix_candidates_skeleton ON {SCHEMA}.candidates (tenant_id, name_skeleton)"
    )
    op.execute(
        f"CREATE INDEX ix_jobs_search_trgm ON {SCHEMA}.jobs USING gin (search_compact gin_trgm_ops)"
    )
    op.execute(
        f"CREATE INDEX ix_outbox_unpublished ON {SCHEMA}.outbox (id) WHERE published_at IS NULL"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {SCHEMA}.ix_outbox_unpublished")
    op.execute(f"DROP INDEX IF EXISTS {SCHEMA}.ix_jobs_search_trgm")
    op.execute(f"DROP INDEX IF EXISTS {SCHEMA}.ix_candidates_skeleton")
    op.execute(f"DROP INDEX IF EXISTS {SCHEMA}.ix_candidates_search_trgm")
    op.execute(
        f"""
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = '{SCHEMA}' AND tablename NOT IN {NON_TENANT!r} LOOP
            EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON {SCHEMA}.%I', t.tablename);
            EXECUTE format('ALTER TABLE {SCHEMA}.%I DISABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
        """
    )
