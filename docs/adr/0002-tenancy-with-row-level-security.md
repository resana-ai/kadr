# 0002 · Tenancy with PostgreSQL row-level security

- **Status:** accepted
- **Date:** 2026-10-21

## Context

Every row belongs to one organization. A forgotten `WHERE tenant_id = …` in one query would leak candidates between companies. That would be the worst bug this product can have.

## Decision

- Every tenant table has `tenant_id` and an RLS policy that matches it against `current_setting('app.tenant_id')`.
- The API connects as `kadr_app`, which has no `BYPASSRLS` privilege. Each request's session runs `set_config('app.tenant_id', …, true)` inside its transaction, taken from the verified `X-Resana-Org` membership.
- Migrations run as `kadr` (owner). A read-only `kadr_reports` role (no `BYPASSRLS`) is provisioned for analytics tools and sees the same policies.
- System paths that must cross tenants (the outbox relay, scheduled jobs, public careers lookups by slug) call `bypass_rls()`, which sets `app.rls_bypass` for that one transaction and is checked in review.

## Consequences

- Integration tests run against real PostgreSQL with the same roles, and they include tests that try to read across tenants.
- Query plans must include `tenant_id` in indexes. All composite indexes start with it.
