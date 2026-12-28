# 0003 · Transactional outbox to Kafka, not Temporal

- **Status:** accepted
- **Date:** 2026-10-21

## Context

The handbook lists Temporal for long processes such as multi-channel publishing. Kadr's long processes are short chains of idempotent steps: publish to N boards, parse then screen, send then track delivery. Each of them already has its state in a table (`job_postings`, `applications.screening_status`, `candidate_messages`).

## Decision

- Every state change that others care about writes a CloudEvent to `kadr_api.outbox` in the same transaction.
- A relay inside `kadr-api` publishes outbox rows to Kafka in order, marks them published, and forwards audit records to the platform.
- Workers consume with at-least-once delivery and record processed event ids (`processed_events`), so a retry never runs a step twice.
- Retries with backoff live in the worker (for example, screening's `pending_ai` retries for 24 hours). Scheduled sweeps in `kadr-api` jobs cover anything that sat too long.

## Consequences

- One less stateful system to run. Kafka is already required for Core events.
- Long waits (an offer expiring in 7 days) are rows with a due time that a cron job picks up, not sleeping workflows.
- If a future flow needs human-in-the-loop waits across services with compensation, revisit Temporal in a new ADR.
