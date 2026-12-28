# Kadr threat model

STRIDE review of the deployed system, kept up to date with every high-risk feature. Target: OWASP ASVS level 2.

## Assets

| Asset | Why it matters |
|---|---|
| Candidate personal data: contact details, résumés, answers, self-identification | Personal data of people who are not our customers; leaks are legal and reputational incidents |
| Hiring decisions: scorecards, notes, votes, offers, compensation | Confidential to the hiring team; compensation is encrypted at rest |
| Organization configuration: members, roles, webhooks, careers sites | Takeover of an organization or its public pages |
| Service credentials: OIDC client secrets, service tokens, OpenRouter key, encryption master key | Lateral movement and data access |
| Audit trail | Evidence for disputes and data-subject requests |

## Trust boundaries

1. **Internet → gateway → `kadr-careers` / `kadr-web` / `kadr-api` public routes.** Anonymous visitors, applicants and bots.
2. **Browser → `kadr-web` server → `kadr-api`.** Staff with an OIDC session. The access token stays in an HttpOnly cookie and is attached server-side.
3. **Agents → MCP (`/mcp`).** OAuth tokens with `actor=agent`; `critical` actions become drafts for a human.
4. **Workers → `kadr-api` internal API.** Service tokens with the `kadr.internal` scope, inside the cluster network policy.
5. **`kadr-api` / platform → external services.** Job boards, SMS, email, OpenRouter. Outbound HTTPS only.

## STRIDE

| Threat | Where | Mitigation in the code |
|---|---|---|
| **S**poofing a staff user | `kadr-api` | Every request carries a platform-issued JWT verified against JWKS (issuer, audience, expiry). Organization membership and role are resolved from the platform, not from the token or headers. |
| Spoofing an organization | `X-Resana-Org` header | The header only selects among organizations the verified user belongs to. RLS binds the session to that tenant (ADR 0002). |
| Spoofing a client address to dodge rate limits | public routes | `X-Forwarded-For` is honoured only from trusted proxy CIDRs and read from the right (ADR 0008). Unit tests cover spoofing. |
| Spoofing a candidate in the portal | `/v1/public/applications/{token}` | 32-byte random portal tokens stored as SHA-256 hashes, 90-day expiry. Offer acceptance needs an OTP sent to the candidate's verified contact. |
| **T**ampering with another tenant's rows | database | RLS on every tenant table; `kadr_app` has no `BYPASSRLS`. Cross-tenant tests in the integration suite. |
| Tampering through lost updates | jobs, settings, careers site | `ETag` / `If-Match` on mutable resources; `409` on version mismatch. |
| Replaying writes | all `POST` routes | `Idempotency-Key` stored per tenant and scope with the original response. |
| Tampering with uploads | résumés and imports | Uploads go straight to platform storage through short-lived signed URLs. Type and size limits are enforced. ClamAV scanning is mandatory outside dev (`PLATFORM_REQUIRE_MALWARE_SCAN`). The web upload relay only forwards to the platform's own origin. |
| Prompt injection in résumés | screening | The model only returns line numbers and verdicts. Quotes are taken from our own text and verified. Bands are computed by code. Nothing the model writes is executed, and no candidate is ever rejected automatically (ADR 0005). |
| **R**epudiation of decisions | moves, rejections, offers, reveals | Every state change writes an activity row and an outbox event. Audit records are forwarded to the platform's append-only audit log. Revealing an anonymized identity requires a written reason. |
| **I**nformation disclosure across roles | applications, notes, scorecards | The role and capability matrix (`domain/permissions.py`) is checked on every route. Interviewers see others' feedback only after submitting their own. Private notes are visible to their author only. |
| Disclosure to model providers | AI gateway | PII masking before any external model. Minimized résumés (names, contacts, birth dates, gender words, sensitive lines removed). Only `:free` OpenRouter models, configured explicitly (ADR 0004). |
| Disclosure in errors and logs | all services | RFC 9457 problems without stack traces. Settings errors hide input values. Structured logs never include résumé text or tokens. |
| Disclosure through the careers site | `kadr-careers` | Only published content and open jobs are served. Salary is shown only when the job marks it visible. A strict CSP on every response. |
| **D**enial of service on public routes | apply, uploads, captcha, portal | Per-address limits, a proof-of-work captcha with single-use tokens, request size limits, and HPA/KEDA autoscaling. |
| Exhausting model quotas | screening | Monthly screening quotas per plan are reserved before a call. Failed runs are not charged. The interactive AI features are rate limited. |
| **E**levation through agents | MCP | Agent tokens cannot execute `critical` tools. They create `ActionDraft`s that only a human session in `kadr-web` can execute. |
| Elevation through webhooks (SSRF) | customer webhooks | Private and link-local destinations are refused outside dev (`PLATFORM_WEBHOOK_ALLOW_PRIVATE=false`). Every delivery is signed with HMAC. |
| Elevation inside the cluster | Kubernetes | Non-root, read-only root filesystem, dropped capabilities, seccomp `RuntimeDefault`, default-deny NetworkPolicies, and one service account per component. |

## Residual risks and follow-ups

- **Free model terms.** Free OpenRouter routes may log prompts (`data_collection: allow` is required for most of them). Masking and minimization reduce what leaves, but production tenants with strict residency requirements need a self-hosted model route with `external: false`.
- **Captcha strength.** Proof of work slows bots but doesn't stop a determined attacker with compute. Watch the apply rate per job and add an interactive challenge if abuse appears.
- **Sealed fields.** Offer compensation and voluntary self-identification answers are sealed per tenant with keys derived from the master key. Rotating the master key needs a re-encryption job (not built yet).
- **Secrets in CI.** The OpenRouter key is a repository secret, used only by the integration, e2e and eval jobs. Fork PRs don't receive it.

## Verification

- Unit and integration tests for tenancy, permissions, captcha, client addresses and portal tokens.
- `security.yml`: CodeQL, gitleaks, dependency review, `pip-audit` and `pnpm audit`. `ci.yml`: Trivy and hadolint on every image, and a ZAP baseline scan of the careers site and recruiter sign-in against the compose stack.
- Prompt evals gate any model or prompt change (`evals.yml`).
