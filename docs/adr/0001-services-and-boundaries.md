# 0001 · Services and their boundaries

- **Status:** accepted
- **Date:** 2026-10-21

## Context

Kadr has to run on its own, with only a Resana account and no other Resana products. Its work splits into a synchronous core (recruiters and agents changing jobs, applications, interviews and offers) and slow, failure-prone jobs: talking to job boards, reading résumés, and calling language models. The product doc (§4) names the deployables `kadr-web`, `kadr-careers`, `kadr-api`, `kadr-publisher`, `kadr-intake` and `kadr-screening`.

## Decision

- `kadr-api` (FastAPI) owns every write and the only database. It also serves the public careers API, the internal API for workers, and MCP.
- `kadr-publisher`, `kadr-intake` and `kadr-screening` are stateless Kafka consumers. They never touch PostgreSQL directly. They read and write through `kadr-api`'s internal API with service tokens, so authorization and tenancy rules live in one place.
- `kadr-web` (recruiters) and `kadr-careers` (public sites, candidate portal) are separate Next.js apps. They scale and cache differently, and the careers app never holds a staff session.
- Everything Kadr needs from Resana Core (identity and OIDC, organizations and members, billing and entitlements, messages, files, documents, AI gateway, audit) comes through one HTTP client (`kadr_common.platform`). In this repository a standalone `kadr-platform` service implements that contract, so the whole product runs with nothing else.

## Consequences

- A board, parser or model outage never blocks a recruiter: the API commits, and the workers catch up.
- Workers can be scaled per topic with KEDA on consumer lag.
- One extra network hop for worker writes, accepted for a single place that enforces the rules.
