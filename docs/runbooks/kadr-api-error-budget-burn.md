# KadrApiErrorBudgetBurn

**Severity:** page · **SLO:** `kadr-api` availability 99.9% (product doc §12)

## What it means

Over both the last 5 minutes and the last hour, more than 1.44% of `kadr-api` requests answered with a 5xx. At that rate the monthly error budget is gone in about two days.

## Impact

Recruiters see errors in `kadr-web`. Careers sites keep serving cached pages, but applying and the candidate portal may fail. Agents using MCP get errors.

## Diagnose

1. See which routes fail:
   ```promql
   topk(10, sum by (route, status) (rate(kadr_http_requests_total{status=~"5.."}[5m])))
   ```
2. Read the logs of the failing pods. Every problem response carries a `trace_id` that also appears in the logs and traces:
   ```bash
   kubectl -n kadr logs deploy/kadr-api --since=15m | grep -E '"level": ?"error"|Traceback'
   ```
3. Check the dependencies the API needs on every request:
   - PostgreSQL: `kubectl -n kadr get cluster kadr-postgres`, and look at the `ready` column for the pooler.
   - Resana platform (tokens, JWKS, files, AI): `kubectl -n kadr exec deploy/kadr-api -- python -c "import urllib.request;print(urllib.request.urlopen('$KADR_OIDC_JWKS_URL').status)"`.
   - Kafka: only the relay needs it, and a Kafka outage shows up as `KadrOutboxBacklog`, not as 5xx.
4. If the errors started with a release, compare `kubectl -n kadr rollout history deploy/kadr-api` with the time the alert fired.

## Mitigate

- A bad release: `helm rollback kadr <previous revision> -n kadr`. Migrations are backward compatible for one release, so rolling back the API is safe.
- Database saturation: scale the pooler (`postgres.pooler.instances`) or the API HPA's `minReplicas`, then look for the slow query in `pg_stat_statements`.
- The platform is down: identity and AI calls fail. Raise it with the platform on-call. Kadr keeps its own data safe and the outbox catches up afterwards.

## Escalate

If you don't know the cause after 30 minutes, page the Kadr tech lead and open an incident. Write a postmortem in `docs/postmortems/` for every page that burned more than 10% of the monthly budget.
