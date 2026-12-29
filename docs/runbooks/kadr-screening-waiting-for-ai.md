# KadrScreeningWaitingForAi

**Severity:** ticket · **SLO:** screening result p95 < 5 minutes (product doc §12)

## What it means

Applications have been in `screening_status = 'pending_ai'` for more than 30 minutes. The screening worker could not get an answer from any configured model, and it retries with backoff for up to 24 hours.

## Impact

Recruiters can review every application by hand, and the pipeline works fully. Only the AI band and its evidence are missing. Failed runs are never charged to the customer's quota.

## Diagnose

1. How many are waiting?
   ```sql
   SELECT count(*), min(applied_at) FROM kadr_api.applications WHERE screening_status = 'pending_ai';
   ```
2. Read the platform's AI router logs. Every model that failed is logged with the reason:
   ```bash
   kubectl -n kadr logs deploy/kadr-platform --since=30m | grep -E 'llm.route_unavailable|ai.unavailable'
   ```
   - `429`: the model is rate-limited. The router parks it for 30 s and moves on.
   - `404`: the model was withdrawn upstream. The router parks it for 10 minutes. Replace it in `PLATFORM_LLM_PROVIDERS`.
   - TLS or connection errors: check egress (NetworkPolicy `allowExternalHttps`) and the CA bundle.
3. Confirm the screening worker is consuming: `kadr_worker_events_total{worker="kadr-screening"}` should be moving.

## Mitigate

- The platform takes free models from the provider's live catalog at start-up (ADR 0009). Roll the platform to pick up the current catalog; steer the choice with `KADR_MODEL_CATALOG_PREFER` and `KADR_MODEL_CATALOG_DENY`, or list models explicitly in `PLATFORM_LLM_PROVIDERS`. Only `:free` models are allowed while `require_free` is on.
- After a long outage, the worker reloads every `pending_ai` application from the database at startup, so restarting `kadr-screening` retries them all at once.
- Do not switch on LangSmith or LangChain tracing to look for the cause. It would send applicants' text to an outside service, and it uses a JSON library with open security faults (CVE-2026-111186, CVE-2026-120506). `kadr-platform` switches tracing off at its start, whatever the environment says, and logs `tracing.refused` if somebody had set it.

## Escalate

If no free model has answered for 2 hours, tell the customer success channel that AI bands are delayed. Hiring itself is not blocked.
