# 0006 · Search and reports in PostgreSQL for the MVP

- **Status:** accepted
- **Date:** 2026-10-21

## Context

The handbook's reference stack for Kadr lists OpenSearch for candidate search and ClickHouse for analytics. At MVP scale (thousands of candidates per organization, reports over months), both add operational cost without changing what users see.

## Decision

- Candidate and job search use a `search_compact` column with normalized Persian and English text, phone and email keys, indexed with `pg_trgm` GIN, behind the `/v1/candidates?q=` contract.
- Reports query PostgreSQL with the same tenant-bound sessions as the rest of the API. Aggregates (funnel, stage durations, fairness) are computed from append-only stage history.
- The k6 recruiter scenario guards the search SLO (p95 < 500 ms).

## Consequences

- One database to back up, restore and secure.
- When an organization outgrows this (search p95 over the SLO, or report queries above 2 s), move search to OpenSearch behind the same endpoint, fed from the existing Kafka events, in a new ADR.
