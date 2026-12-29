# Developing Kadr

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## About Kadr

Kadr is an applicant tracking system (ATS). A hiring team writes a job once and publishes it to its careers site, to job boards and to its own channels. Every application, whatever its source, lands in one pipeline, and each is screened against the criteria the team agreed on, with the résumé lines behind every verdict quoted. Interviews, scorecards, the debrief and the offer follow in the same place. Kadr's AI prepares and explains; a person makes every decision, and nobody is ever rejected automatically.

| | |
| --- | --- |
| **Who uses it** | Recruiters and talent teams, hiring managers and interviewers, and HR leads who need the reports. Candidates meet it as the company's careers site and their own portal. |
| **Where it fits** | Kadr is the hiring pipeline of the Resana Hire Stack. Ahanroba hands sourced people to Kadr jobs, Moaref sends referrals and follows their status, and a hire in Kadr starts onboarding in Pazira. This repository also hosts **Resana Core** (`apps/platform`): single sign-on, the gateway that puts every product's tools behind one URL, and Resana Copilot with its skills and specialist agents. |
| **On its own** | Kadr needs none of the other products: the quick start below brings up Kadr and its platform, and nothing else. |
| **Built with** | Python 3.14 and FastAPI, Next.js 16 and React 19, PostgreSQL, Kafka-compatible events, and Helm charts for Kubernetes. |

## What it does

Kadr follows a hire from the first draft of a job to the signed offer. On the Resana Hire Stack every page starts with Resana Copilot, and every decision stays with a person.

### Copilot beside the work

Copilot is on every page: an ask bar with questions that fit the page, a "Brief me on this page" chip, and a chat that opens beside the work. It knows which page it was asked from, shows each step it takes, and anything that changes something waits for a yes. The dashboard opens with its briefing of what needs attention.

### Post once, everywhere

Write a job in English and Persian with the AI writer, get inclusive-language flags, then publish to the careers site, Resana, job boards and your own channels. Every channel gets its own text and a tracked link.

Boards without a partner API are posted by the **Resana browser companion** ([`apps/overlay`](apps/overlay/README.md)), an extension paired with the company in Settings → Browser companion. It fills and publishes the board's form with the company's own account, reports the ad's public, manage and applicants links back to Kadr, reads the board's applicants into the job every few hours, résumés included, and closes the ad when the job closes. Nobody copies a kit or pastes a link. Boards that read job feeds can list the job from the company's feed instead.

### One pipeline

Applications from the careers site, boards, email, imports and quick add land on one board. Duplicates are detected, stages have SLAs, and moves can be undone. The board opens with an AI read of the pipeline in counts only: where it stands and what is stuck. It never ranks people.

### Automation in your own words

Write one sentence ("if someone waits three days in Screening, remind the owner") and Kadr turns it into a rule you can edit. Rules start when someone enters a stage, waits in it, applies, has been read, finishes an interview or leaves an offer unanswered. They can check the source, the city, tags and your own fields. Before you save one, try it on the applications of the last 90 days: you see who it would have caught, what held the others back and the first message, and nothing is sent. Every run stays in the history. A rule never rejects anyone, never sends an offer and never moves people because of their screening band.

### Your own fields

Record what your company asks every time, such as notice period or expected salary, for all jobs or for one. Kadr can look for the values in résumés; each one it finds comes with the quoted line and waits for a person to confirm it. Fields work in automation rules and in reports.

### Screening with evidence

Each criterion gets a verdict with quoted résumé lines. Quotes that are not in the text become "unknown", and no one is ever rejected automatically: a person confirms every band.

### Side-by-side comparison

Two to four candidates of a job against the criteria the team confirmed: every verdict with its quoted evidence, must-haves met at a glance, and the interviewers' recommendations for people who may see them. It compares evidence, not people.

### Interviews and decisions

Interview kits per stage (questions, length and the attributes each scorecard rates), scheduling links, scorecards with evidence, feedback hidden until you submit yours, and a debrief summary that cites each scorecard.

When you plan an interview, Kadr shows how many interviews each person already has this week, who still owes a scorecard and who has free time. Set a weekly limit and Kadr asks before anyone goes over it. Interviews without a link get a video room at the address you choose.

### Earlier applicants

For every open job Kadr reads the résumés of people who applied before and agreed to hear about new openings. It shows the line that speaks to each criterion. You read the email, change it and send it; nobody is written to on their own.

### Reports

The funnel, time to hire and to first review, sources with cost per hire, team habits, offers, and a per-job table that shows which jobs are waiting on you. "Explain this" turns the numbers on the page into a short read with what stands out.

Build your own report from 14 counts, 15 groups and your own fields, or ask for one in a sentence and correct it. Reports can be saved, shared with the team and downloaded as CSV.

### Offers

Templates, approvals, letters, and acceptance with a one-time code. Compensation is sealed at rest.

Approvals can have up to five steps: always, above an amount, or outside the pay range of the job, with one or all of the named people. When everyone in a step has left, the default approvers are asked, and an offer is never sent without a step it needs. An admin can hand a waiting step to someone else, and the change is recorded. While you write an offer, Kadr compares the amount with the range of the job, your accepted offers for the same title and the public statistics in Shafaf when it is connected.

### Careers sites

Bilingual public sites with custom domains, JSON-LD for search engines, a candidate portal, and a résumé upload that retries on its own when the connection drops.

### For agents

An MCP server with the same permissions as people. Critical actions become drafts that a human approves.

### Fair and private by default

Anonymous review, four-fifths fairness reports, data-subject requests, retention policies, and PII masking before any model.

## Architecture

The careers site accepts applications while the recruiter app manages the pipeline. Both use the same API. An import or an AI assessment can finish after the recruiter has closed the page. Workers send their results back to the API, which enforces workspace access and records the change.

```mermaid
flowchart LR
    HR["Recruiter"] --> Web["Next.js recruiter app"]
    Applicant["Applicant"] --> Careers["Careers and candidate portal"]
    Web --> API["Kadr API and MCP"]
    Careers --> API
    API --> DB[("PostgreSQL and transactional outbox")]
    API --> Bus["Kafka topics"]
    Bus --> Intake["Intake and duplicate review"]
    Bus --> Screen["Evidence-based screening"]
    Bus --> Publish["Publishing worker"]
    Intake --> Platform["Kadr Platform or Resana Core"]
    Screen --> Platform
    API --> Platform
    Intake --> API
    Screen --> API
    Publish --> API
    Platform --> Mail["Mailpit in development"]
```

| Service                               | Role                                                                                                                                                                                                                                                               |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `apps/api` · **kadr-api**             | FastAPI. The only writer of the database (PostgreSQL with row-level security per tenant). Serves `/v1` for people and apps, `/v1/public` for careers sites, `/internal/v1` for workers, and `/mcp` for agents. A transactional outbox relays CloudEvents to Kafka. |
| `apps/publisher` · **kadr-publisher** | Publishes and refreshes postings on every channel; tracks delivery and clicks.                                                                                                                                                                                     |
| `apps/intake` · **kadr-intake**       | Reads résumés through the platform's documents service, runs imports and inbound email, and detects duplicates.                                                                                                                                                    |
| `apps/screening` · **kadr-screening** | Minimizes the résumé, asks the AI gateway for evidence by line number, verifies every quote, and computes the band in code.                                                                                                                                        |
| `apps/web` · **kadr-web**             | Next.js 16 recruiter app with the `@resana/ui` design system, in English and Persian, light and dark.                                                                                                                                                              |
| `apps/careers` · **kadr-careers**     | Next.js 16 public careers sites, apply flow and candidate portal.                                                                                                                                                                                                  |
| `apps/platform` · **kadr-platform**   | A standalone implementation of the Resana Core contract: OIDC, organizations, billing and entitlements, messages, files, documents, the AI gateway (free OpenRouter models only) and audit.                                                                        |

Decisions are recorded in [`docs/adr`](docs/adr). The deployment view: [`docs/media/deployment.png`](docs/media/deployment.png).

## Quick start

Use a disposable development host with Docker Compose, Make, Python 3.14 through uv, Node 22.12 or newer and pnpm 10. From the repository root, install the locked dependencies and start Kadr with its included development platform.

```bash
uv sync --all-packages --frozen --python 3.14
pnpm install --frozen-lockfile
make dev
curl -fsS http://localhost:8000/readyz
curl -fsS http://localhost:3000/api/healthz
curl -fsS http://localhost:3100/api/healthz
```

`make dev` waits for healthy services before running the demo seed. The bundled platform serves identity and document processing. An OpenRouter key is optional for the manual workflow. If you enable hosted AI, use private server configuration and the free-model rules in [the configuration guide](docs/configuration.md). The platform can query the model catalogue on startup.

Start with **Jobs → Drafts**. Create an unpublished role and confirm it appears once after refresh. The [source guide](docs/from-source.md) covers import review, interrupted saves and the boundary between a private draft and publishing.

|               |                                                                                    |
| ------------- | ---------------------------------------------------------------------------------- |
| Recruiter app | http://localhost:3000 — sign in as `negar@demo.kadr.local` / `Kadr-Demo-Pass-2026` |
| Careers site  | http://localhost:3100/c/diginow             |
| API docs      | http://localhost:8000/docs and http://localhost:8000/redoc                         |
| Platform      | http://localhost:8080                                                              |
| Mailbox       | http://localhost:8025                                                              |

Behind a proxy that inspects TLS, add the proxy's CA bundle: `EXTRA_CA_FILE=/path/to/ca.pem docker compose -f compose.yaml -f compose.ca.yaml up --wait`.

## Resana Hire Stack

Kadr also runs as one of six products on a shared platform — Keycloak SSO,
Resana Core, LiteLLM, Redpanda, Valkey, MinIO, Qdrant and PostgreSQL — described in
[`ecosystem/`](ecosystem/README.md) (identical in all six repositories). Kadr hosts the stack's **Resana Core** (`apps/platform`): Keycloak SSO brokering, the Platform API, the product gateway, partner scopes, approvals and the Qdrant-backed vector API all live there. Kadr itself is a Tier A product on it and serves partners: `POST /v1/transfers` and `GET /v1/transfers/jobs` (Ahanroba hands people to jobs) and `GET /v1/handoffs/hires/{id}` (Core's gateway reads a hire for Pazira). Its `kadr.candidate.hired` event starts onboarding in Pazira.

```bash
cd ecosystem && cp .env.example .env && bin/resana-hire up                       # platform + Tier A products
```

On Kubernetes: `ecosystem/helm/resana-hire` for the platform, then `deploy/helm/kadr/values-ecosystem.yaml (sharedCore)`. Standalone mode
(the quick start above) is unchanged. Decisions: [ADR 0009](docs/adr/0009-resana-hire-stack.md) (the stack), [ADR 0010](docs/adr/0010-agents-on-the-platform.md) (the agent on the platform).

### Resana Copilot

Kadr hosts Resana Core, so the copilot lives at `/copilot` of Kadr's platform. It uses the [Kadr tools](docs/agent-actions.md) with the signed-in person's permissions. It looks up the IDs it needs (stages, hiring team, reason codes), drafts, copies and fixes jobs, publishes, pauses and closes them after an approval, reads the review queue, the pipeline and the reports, adds notes, finds free interview slots and schedules or cancels interviews, drafts offers for approval, and returns rejections and the sending of offers as drafts for a person. Automations start it on Kadr's events, for example a first read of every new application, and other agents reach it over MCP (`/mcp`) and Agent2Agent (`/a2a`). When `RESANA_COPILOT_URL` points to Core, use **Ask AI** for help on the current page or open the shared workspace to review hiring roles. The header link preserves the organization and language without putting an unsent draft in the URL. Opening it does not run an action. See [Resana Copilot](ecosystem/README.md#resana-copilot--one-ai-agent-across-the-products). The run itself is a LangGraph state graph with a Postgres checkpointer ([ADR 0015](docs/adr/0015-copilot-on-langgraph.md)), and the dock, the page assistant and the classifier behind the AI parts of every page are described in [ADR 0016](docs/adr/0016-ai-in-every-part.md).

### Agents, skills and connectors

The copilot leads a team. Core's **Agents** page (`/agents`) has three tabs:

- **Agents** are specialists with their own role, tools and step budget: a recruiter for Kadr, an onboarding partner for Pazira, a referral coach for Moaref, a shift hiring lead for Fori, a talent sourcer for Ahanroba, a small-business recruiter for Niroo, and a hiring analyst that reads everywhere and changes nothing. Ask one directly, run an automation as one, or let the copilot hand it a whole job (`resana.delegate`). The specialist's run is nested under the copilot's, and an outward action still waits for the person: one approval resumes both.
- **Skills** are playbooks: the steps, the tools and the rules for one kind of work, such as a first read of new applicants or the weekly hiring report. Seventeen ship with Core, from opening a role and preparing an offer to probation, referral rewards, outreach review, the week ahead and finding what is stuck, and a company writes its own. The model sees a one-line list and loads a playbook (`resana.use_skill`) only when the goal calls for it. Tools work the same way once there are many: the six products serve 147, so the copilot shows arguments only for the tools in use and keeps the rest on a shelf it loads from (`resana.load_tools`); a tool that changes something never runs before the model has seen its arguments.
- **Connectors** bring an outside MCP server into the catalog (address, header, sealed secret, level of trust). Its tools appear as `<connector>.<tool>` under the same approvals and per-tool rules as product tools.

Other agents get the same through `/mcp`: skills as MCP prompts, the company profile, 30-day hiring numbers and the agent roster as MCP resources, and specialists through `resana.delegate`; the A2A card lists the specialists and `metadata.agent` addresses one. Owners and admins manage all three; every change and every call is in the audit log. Design and trade-offs: [ADR 0014](docs/adr/0014-skills-specialists-and-connectors.md).

### Connected services and the browser companion

Organization → Integrations on Core (`/orgs/{id}/integrations`, or `/integrations` for the signed-in person's own company) is where a company connects LinkedIn, GitHub, Google, Telegram, Bale, Rubika, Eitaa, Instagram, WhatsApp Business, Slack, Teams, Zoom and Skyroom once: services that sign in with OAuth send the owner to the provider and back, the others take a token or a webhook address and are tested on the spot. Every product and the copilot then use the connection as `integrations.<provider>_<action>` tools.

Sites without an API are handled by the Resana browser companion ([`apps/overlay`](apps/overlay/README.md)), a browser extension a person pairs with the company from any product's Settings → Browser companion, or from Account → Browser companion on Core. Products queue work for it in Core (`/platform/v1/companion`): Kadr posts job-board ads with it, reads their applicants and résumés back into the job, and closes the ads with the job; on profile pages its panel adds a person to Kadr, Ahanroba, Niroo or a Moaref referral, and on any form it can fill a Pazira new hire's details.

### Resana Exports

Core's Export Center (`/exports`) turns any list a person can read, in Kadr or any product on the stack, into an Excel, CSV, PDF or JSON file: Persian or English headers, Jalali or Gregorian dates, right-to-left sheets with filters and frozen headers, every page followed, and every export in the audit chain. Exports run now or on a daily, weekly or monthly schedule that emails the file to people in the company, and Resana Copilot and MCP clients run them with `resana.export_data`. See [ADR 0011](docs/adr/0011-export-center.md).

### Company workspace

Owners set the company's brand color, logo and formats once in Core (`/orgs/{id}/workspace`): Kadr, Pazira, Moaref and Fori then use the brand color for buttons, links and the active item in light and dark mode, shaded by Core until text stays readable (WCAG AA), and exports follow the company's language, calendar and digits. Products read it from `GET /platform/v1/public/orgs/{org_id}/appearance`. See [ADR 0012](docs/adr/0012-company-workspace.md).

### Resana Insights

Core counts every product event once per company and day (applications and hires in Kadr and Fori, onboardings in Pazira, referrals in Moaref) and shows them on `/insights`: key numbers for 7, 30 or 90 days with the change from the period before and a daily trend, the funnel from job to first day, a breakdown by product, and the copilot's runs, approvals and exports. The same numbers are at `GET /platform/v1/insights`, in the Export Center (`resana.insights`) and on the gateway for agents (`resana.get_insights`). See [ADR 0013](docs/adr/0013-insights.md).

## Configuration

Every variable, its type and its default is listed in [`docs/configuration.md`](docs/configuration.md). That file is generated from the settings classes, and CI fails when it drifts. Development values live in [`.env.dev`](.env.dev). In Kubernetes, secrets come from an `ExternalSecret`.

## API, MCP and events

- **REST:** [`apps/api/openapi.json`](apps/api/openapi.json) (also served at `/openapi.json`). It uses RFC 9457 errors, cursor paging, `Idempotency-Key`, `ETag`/`If-Match`, and `X-Resana-Org`.
- **MCP** is served at `/mcp` over streamable HTTP with OAuth. The [generated tool catalogue](docs/agent-actions.md) describes the available actions and their approval classes. The table below shows selected tools. Each uses the caller’s scopes and role.

  | Tools | Class |
  | --- | --- |
  | `list_jobs`, `get_job`, `list_job_templates`, `get_org_structure`, `list_members`, `list_rejection_reasons` | read — the ids the other tools take |
  | `list_candidates`, `get_application`, `list_review_queue`, `list_my_tasks`, `get_next_steps` | read |
  | `list_interviews`, `find_interview_slots`, `get_debrief`, `list_offers` | read — amounts only for people allowed to see them |
  | `get_pipeline_report`, `get_jobs_overview`, `get_source_report`, `get_team_activity`, `get_offer_report` | read — aggregates, never fairness data |
  | `list_automations`, `try_automation`, `get_application_fields`, `run_report` | read — trying a rule sends nothing |
  | `create_automation` | write — saved switched off for a person to turn on |
  | `find_earlier_applicants` | write — refreshes the list with quoted lines, writes to nobody |
  | `create_job`, `update_job`, `duplicate_job`, `pause_job`, `move_candidate`, `transfer_application`, `add_note`, `propose_rejection`, `draft_offer`, `submit_offer` | write |
  | `publish_job`, `resume_job`, `close_job`, `schedule_interview`, `cancel_interview` | outward — waits for a person's approval on the stack |
  | `reject_candidate`, `send_offer` | critical — always a draft a person executes |
- **Events** (CloudEvents on Kafka, also sent as signed webhooks): JSON Schemas in [`contracts/events`](contracts/events). They are checked when each event is emitted and in CI.

## Tests

| Layer       | Command            | What runs                                                                                            |
| ----------- | ------------------ | ---------------------------------------------------------------------------------------------------- |
| Unit        | `make test`        | Python domain and service tests (Hypothesis included), plus Vitest for both web apps                 |
| Integration | `make integration` | The API, workers and platform against real PostgreSQL, Kafka, SMTP and free OpenRouter models        |
| Contract    | CI                 | Schemathesis against the running API; event and configuration contracts                              |
| End to end  | `make e2e`         | Playwright on desktop and mobile with axe accessibility checks, against the compose stack            |
| Load        | `make load`        | k6 scenarios whose thresholds are the SLOs (see [`load/`](load))                                     |
| AI evals    | `make evals`       | Golden sets for every prompt, gated on the thresholds of the product doc (see [`prompts/`](prompts)) |

## Deploy

Images are built with `docker buildx bake` and published to GHCR by `release.yml`. The Helm chart in [`deploy/helm/kadr`](deploy/helm/kadr) brings Gateway API routes, HPA and KEDA scaling, PodDisruptionBudgets, default-deny NetworkPolicies, a CloudNativePG cluster, migrations as a pre-upgrade hook, CronJobs, ServiceMonitors and alert rules.

```bash
helm upgrade --install kadr deploy/helm/kadr -n kadr --create-namespace -f values.production.yaml
```

## Observability

Structured JSON logs with trace ids, OpenTelemetry traces, and Prometheus metrics on `/metrics`: request rate and latency per route, outbox backlog, screening backlog, and worker events. Every alert in the chart has a runbook in [`docs/runbooks`](docs/runbooks).

## Security and privacy

STRIDE threat model: [`docs/threat-model.md`](docs/threat-model.md). In short: tenant isolation with RLS, roles checked on every route, PII never in events, masking and minimization before any model, signed and SSRF-safe webhooks, rate limits that can't be bypassed with spoofed headers, and CodeQL, gitleaks, Trivy and ZAP in CI.

## Contributing

Conventional Commits; `make lint test` before pushing. Code carries no comments or docstrings (`scripts/check_no_comments.py`): names and tests explain it. Every user-facing string exists in English and Persian.

Keep implementation decisions near the relevant tests in the maintainer guides for [hiring and delivery](docs/maintainers/hiring.md), [résumé intake](docs/maintainers/intake.md) and [interface behavior](docs/maintainers/interface.md).

## License

Proprietary. © Resana AI.
