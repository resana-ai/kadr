# KadrWorkerErrors

**Severity:** page

## What it means

One of the Kafka workers (`kadr-publisher`, `kadr-intake`, `kadr-screening`) failed more than 5% of the events it handled in the last 10 minutes. Failed events are retried and then parked, so nothing is lost, but the work they represent is delayed.

## Diagnose

1. Which event types fail?
   ```promql
   sum by (worker, type) (rate(kadr_worker_events_total{outcome="error"}[10m]))
   ```
2. Read the worker logs for the stack trace:
   ```bash
   kubectl -n kadr logs deploy/kadr-intake --since=15m | grep -B2 -A20 Traceback
   ```
3. Common causes:
   - `kadr-intake`: the platform's documents service cannot parse a file type, or OCR is missing a language.
   - `kadr-publisher`: a board API changed or rejected credentials. The publication shows `failed` with the board's message.
   - Any worker: `kadr-api`'s internal API is down (see `KadrApiErrorBudgetBurn`).

## Mitigate

- A bad release of the worker: `helm rollback`.
- An upstream board outage: pause that channel for the affected organizations. Publications retry on their own when the board recovers.

## Escalate

Page the owner of the worker if the error rate stays above 5% for an hour.
