# KadrApiReadLatencyHigh · KadrApiWriteLatencyHigh

**Severity:** ticket · **SLO:** p95 reads < 300 ms, writes < 800 ms (product doc §12)

## What it means

For 15 minutes, the 95th percentile of `kadr-api` request time has been above the SLO for reads (`GET`) or for writes.

## Diagnose

1. Find the slow routes:
   ```promql
   topk(10, histogram_quantile(0.95, sum by (le, route, method) (rate(kadr_http_request_duration_seconds_bucket[10m]))))
   ```
2. Open a trace of a slow request (Tempo / Jaeger, service `kadr-api`) and see whether the time goes to PostgreSQL, the platform or Python.
3. For database time, look at `pg_stat_statements` ordered by `mean_exec_time`. The usual suspects are pipeline boards on very large jobs, candidate search without a trigram match, and report queries over long periods.
4. Check whether the API pods are CPU throttled: `container_cpu_cfs_throttled_periods_total`.

## Mitigate

- Throttling: raise the CPU request or the HPA's `minReplicas` for `api`.
- One slow query: add the missing index in a migration. As a stop-gap, ask the customer to narrow the report period.
- Slow platform calls (tokens, membership): the membership cache absorbs most of them. Check the platform's own latency dashboard.

## Escalate

Hand persistent regressions to the team that owns the route, with the trace link.
