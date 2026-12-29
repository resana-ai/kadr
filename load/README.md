# Load tests

k6 scenarios whose thresholds are the SLOs in §12 of the Kadr product doc. They run against the compose stack in CI (`e2e` job) and, at higher rates, against staging.

| Scenario | What it does | Thresholds |
|---|---|---|
| `smoke.js` | Visitors browsing careers pages in English and Persian, plus the public jobs API | TTFB p95 < 400 ms for careers and job pages; public reads p95 < 300 ms; errors < 0.1% |
| `recruiter.js` | A signed-in recruiter reading jobs, pipelines, tasks, applications and reports, searching candidates and writing notes | Reads p95 < 300 ms; search p95 < 500 ms; writes p95 < 800 ms; errors < 0.1% |
| `apply.js` | Candidates uploading a real PDF, solving the proof-of-work captcha and applying | Apply p95 < 1 s; upload ticket p95 < 800 ms; errors < 0.1% |

## Running locally

Start the stack and seed the demo company first (see the root README), then:

```bash
pnpm load:smoke
eval "$(uv run python scripts/demo_token.py --mailpit http://localhost:8025)" && export TOKEN ORG
pnpm load:recruiter
pnpm load:apply
```

The containers join the `kadr_default` compose network, so they reach `api`, `careers` and `platform.localhost` directly.

## Knobs

| Variable | Default | Used by |
|---|---|---|
| `DURATION` | `1m` | smoke, recruiter |
| `CAREERS_RATE`, `PUBLIC_RATE` | `10`, `3` per second | smoke |
| `READ_RATE`, `SEARCH_RATE`, `WRITE_RATE` | `6`, `2`, `1` per second | recruiter |
| `APPLY_VUS`, `APPLY_ITERATIONS` | `2`, `3` | apply |

Public traffic carries a different client address per visitor in `X-Forwarded-For`. The API only honours that header from trusted proxy networks (`KADR_TRUSTED_PROXY_CIDRS`), so this behaves like many visitors behind the gateway, and the per-visitor limits still apply.

Every application created by `apply.js` is parsed and screened with the configured models, so keep `APPLY_ITERATIONS` small on stacks that use free model quotas. A single recruiter token is limited to `KADR_RATELIMIT_READ_PER_MINUTE` reads and `KADR_RATELIMIT_WRITE_PER_MINUTE` writes; raise both on the staging API before pushing the recruiter rates up.
