# Kadr deployment

Map the web service on port 3000 to `KADR_WEB_URL`, careers on 3100 to `CAREERS_PUBLIC_URL` and the API on 8000 to `KADR_API_URL`. The API address must be reachable by Core and by Fori. Set the careers domain without scheme in `CAREERS_PRIMARY_HOSTS`. Use separate `CAREERS_SECRET` and `CAREERS_REVALIDATE_SECRET` values. The web OAuth redirect path is `/api/auth/callback`.

Create the database owner `kadr`, the application role `kadr_app` and reporting role `kadr_reports` before migration. The runtime roles must have no superuser or row security bypass privileges. Supply separate `KADR_MIGRATION_DATABASE_URL` and `KADR_DATABASE_URL` values and provide a worker database role that can create its deduplication schemas in `KADR_WORKER_DATABASE_URL`. Back up `KADR_ENCRYPTION_MASTER_KEY` with the database. Configure `KADR_REDIS_URL`.

Core and Kadr share the secrets named `CORE_CLIENT_SECRET_KADR`, `CORE_CLIENT_SECRET_KADR_WEB`, `CORE_CLIENT_SECRET_KADR_PUBLISHER`, `CORE_CLIENT_SECRET_KADR_INTAKE` and `CORE_CLIENT_SECRET_KADR_SCREENING`. The broker drives intake, screening and careers cache updates. Kadr sends AI requests to Core. Configure the provider and free model allowlist there. Companion links use `FORI_WEB_URL` and `NIROO_PUBLIC_URL`.

## Disposable integration check

Run `../fori-temp/.venv/bin/python scripts/core_smoke.py` from Kadr inside a disposable OpenSandbox after bringing up the APIs and migrating their databases. Install Fori’s dev dependency group, including the Testcontainers library imported by its integration harness. It expects Core on loopback port 8899 with test secrets, Mailpit on 8026, and Kadr, Niroo and Fori on 8801, 8802 and 8803. Start a Core worker to deliver verification codes. In the sandbox, Mailpit SMTP listens on 1026 with STARTTLS disabled. Use `FORI_ROOT` for a different checkout path. Install the three product manifests on the same Core. The script creates a new account, verifies the email code, creates the organization, installs the products and checks OAuth tokens and saved hiring records. It requests a Fori service credential scoped to Kadr transfer destinations and lists eligible jobs. The default run ends there.

For the full handoff, point Fori’s `FORI_KADR_API_URL` at `http://localhost:8801`, export the disposable Fori API’s environment to the test shell, and run with `TEST_KADR_TRANSFER=1`. The script publishes the job on the sandbox careers site and creates a Fori requisition. It seeds two synthetic interview records in the loopback database so no SMS is sent. The consent check rejects one applicant, the listing finds the job, and Kadr rejects a forged partner and a missing consent reference. Fori sends the consenting applicant to the selected job through a scoped service token. The script checks the issued grant reference, idempotent replay, duplicate refusal and a single saved application. Dispose of the test databases and mailbox after the run.

## External Core launch

Use `compose.production.yaml` from this repository as the Coolify Compose path. The development Compose file starts a separate identity system. The production file expects an existing Resana Core v2, PostgreSQL, Redis or Valkey, and a Kafka-compatible broker on a private network. It exposes container ports to the deployment proxy. It does not publish database ports or configure DNS.

1. Copy `deploy/resana/product.yaml` to Core's product manifest directory and include it in `CORE_PRODUCT_MANIFESTS`. Set the same public URLs and matching OAuth secrets on Core and this application. Require HTTPS origins without a trailing slash. `CORE_PUBLIC_URL` must exactly match the token issuer. `CORE_INTERNAL_URL` must reach the same Core service, including `/oauth/token`, `/.well-known/jwks.json` and `/platform/v1`.
2. Provision the data services. Pass SQLAlchemy async URLs beginning with `postgresql+asyncpg://` to Python. Set `KAFKA_BOOTSTRAP` to the broker address and configure a dedicated Redis database. Protect all services with network controls. Supply the environment through the deployment secret manager. Use random, unrelated keys of at least 32 bytes. Never copy development credentials to a deployment.
3. Validate with `docker compose -f compose.production.yaml config --quiet` in a deployment sandbox. Run the migration service once, let the API health check pass, and verify sign-in, organization access and sign-out with an isolated account. Check the registered product URL and the MCP endpoint from Core. Verify webhook reachability and real message delivery with test recipients before enabling outbound channels.
4. The optional companion URLs configure links to the other tools. Build and run the web service with the same public URLs so pre-rendered pages and dynamic routes agree. Rebuild after a public URL change. No provider key belongs in a frontend build argument.

Read the acceptance criteria in the suite's `docs/hire` directory. The root integration report lists the evidence from OpenSandbox and remaining checks. The Compose definition has passed configuration validation. Deployment, resource sizing and third-party delivery remain unverified.

## Review today's applications

In the applicant inbox, open **Follow-up list**. The list uses the active records on this page after search and filtering. **Priority** shows missed stage targets, flagged applications and records in the same stage for at least seven days. Items link to their pipeline and selected application. Checking a row hides it from this page's plan until **Restore** or a reload. The checkbox never changes a candidate's stage. **Copy counts only** groups remaining items by suggested action without names, contact details or record identifiers.

## Prepare a read-only Copilot review

The first dashboard section is **Hire Copilot**. Choose **AI hiring review** to request an AI recommendation based on aggregate hiring counts, or **Hiring activity** to see the counts and connected products without using a model. Both start with 30 days and also accept 7 or 90 days. **Market comparison** asks for a public role in Core. These options work with a linked organization even before the first hire. The command menu filters the same three options without sending typed searches to Copilot.

Choose **Review hiring channels** on the dashboard or open **Jobs**, then select an open role published on the careers site. **Review Kadr only** finds matching roles with `kadr_roles`. **Preview in Copilot** prepares `channel_review` across Kadr, Moaref and Ahanroba. Use the first option in a Kadr-only installation. Only distinct public titles that pass the length and character checks are eligible. Drafts, removed postings, arbitrary search terms and applicant records stay out of the link.

Production Compose sets `RESANA_HIRE_COPILOT_URL` at runtime to the public Core origin plus `/copilot`. The launcher stays hidden without a valid endpoint. Outside local development this requires HTTPS. Configure Core with its Hire Copilot playbooks, registered MCP tools and a running agent worker. The link uses the signed-in organization, chosen language and playbook. The optional input travels in the URL fragment through sign-in. Verify the workspace and selected input in Core before choosing **Start**. Opening the link alone does not run a tool.

## Niroo project import

The optional `POST /v1/project-imports/niroo` operation accepts a Core-issued service token for `niroo-api` with audience `kadr` and scope `kadr.projects:import`. Both products must be installed in the target organization. Kadr verifies membership and draft creation permission, then creates a private job for the reviewing owner. Entries in the activity log link the source project to the resulting job. Repeated requests for the same organization and project return the original job ID. The candidate transfer scope is separate.

In the disposable stack above, set Niroo's `NIROO_API_KADR_API_URL=http://localhost:8801` and run `TEST_NIROO_PROJECT=only ../fori-temp/.venv/bin/python scripts/core_smoke.py`. This variant needs the Fori harness and Core client registration but no running Fori API. It tests stale reviews, denied access, concurrent submissions, the resulting job, empty applications and installation removal and restoration using an isolated test company.

## Shared interview and assessment activity

Pass `external_ref = kadr:<application_id>` when the hiring team creates a Vaght booking link, a Sohbat interview invitation or a Tavan employer assessment invitation. Use the full Kadr application identifier starting with `app_`. The reference points to a single active application in the organization. Never put candidate details in the reference.

In the Kadr application panel, open **Link a booking, interview or assessment** and select **Copy reference**. This control requires job management and contact access. It rechecks the active application before copying. For a hidden or anonymous candidate it stays unavailable. Confirm the candidate and job in the same organization before adding the reference to another product.

* In Vaght, use **Reference** on the scheduling link.
* In Sohbat, use **Your own reference** on the invitation.
* In Tavan, use the third column of the candidate invitation row, after the name and contact.

Submit the invitation in the issuing product. Select **Check the latest activity** in Kadr to refresh the application timeline.

### Reviewing a completed interview or assessment

Deploy the updated Sohbat and Tavan APIs and recruiter pages before enabling review in Kadr. Set `KADR_SOHBAT_WEB_URL` and `KADR_TAVAN_WEB_URL` on the Kadr API to the trusted HTTPS origins of the recruiter apps. In Helm, put the two variables under `config.extra`. Production Compose supplies `https://sohbat.resana.dwin.codes` and `https://tavan.resana.dwin.codes`. An unset API setting disables review for that source. Use HTTP only on loopback for development.

Open **Timeline** for the active application. The latest notice for each product stays visible as you page through the dated history. A newer notice can supersede a review. Refresh if the status changes. To see a report you must be signed into the issuing product with permission to read it in the same organization.

`GET /v1/applications/{application_id}/activity` includes a `shared` summary. Its `review` flag means a recruiter can request an access check. At click time, `GET /v1/applications/{application_id}/shared/{activity_id}/review` rechecks the human recruiter's job management and contact permissions, candidate visibility, active application, latest activity and both product installations. Successful requests log `shared.review_requested`. The destination comes from the configured origin and the validated session or attempt ID. Ignore URLs in incoming events.

The destination page passes the opaque `kadr_application` parameter through to Sohbat's `GET /v1/sessions/{session_id}/report` or Tavan's `GET /v1/attempts/{attempt_id}/report`. The source rechecks the original reference and its own permissions and consent before returning a report. Sohbat requires a completed invitation, confirmed disclosure and active processing and disclosure consent. Tavan requires an employer attempt and a visible invitation with matching reference and valid sharing consent. A mismatch or withdrawn permission blocks the linked view. Keep query strings out of access logs. The source retains the report. Kadr receives no report data or additional grants.

### Event delivery

Kadr intake subscribes to the following Kafka topics. Its internal service identity forwards a minimal notice to `POST /internal/v1/shared-activity`. Recruiters can see the resulting activity on the application and job timelines using their existing access.

| Topic | Timeline entries |
| --- | --- |
| `vaght.booking` | Created, rescheduled, cancelled, completed, host or guest absence and corrections |
| `sohbat.invitation` | Opened, started, expired, withdrawn, revoked or an alternative requested |
| `sohbat.session`, `sohbat.report` | Interview ended and report ready for human review |
| `tavan.invitation` | Opened, started, expired, withdrawn or cancelled |
| `tavan.attempt` | Employer assessment ended and a new grading revision is ready for review |

An invitation update must name a valid invitation and the matching product's interview or assessment ID. Kadr records the producer's change time and at most one entry per invitation and status. A late delivery can add an earlier milestone to the history. The timeline does not assert current invitation validity or email delivery. To act on a request, check the original invitation in the issuing product.

Upgrade the API schema through `0013` before starting workers. Set `KADR_INTAKE_VAGHT_SOURCE`, `KADR_INTAKE_SOHBAT_SOURCE` and `KADR_INTAKE_TAVAN_SOURCE` to the exact public origins used by each producer, including the evaluator and grader. Production Compose defaults to the corresponding subdomains of `resana.dwin.codes`. Restrict topic writes to the designated producer on the broker. A CloudEvent source is a routing check and anyone with write access can supply one. Protect replay topics as carefully as the primary topics.

The API checks both installations with Core and matches the tenant, active application and resource. A reference on a host-issued Vaght scheduling link or an employer invitation identifies the application. For a guest-initiated Vaght MCP booking, the authenticated guest ID must match the applicant’s existing Core account. Unknown sources and missing MCP guest IDs are rejected. A matching email address or phone number is never sufficient.

Vaght moves create new booking IDs. An update received before its original booking waits in `pending_vaght_updates` for up to seven days from first receipt. The application timeline stays unchanged until Kadr accepts the original booking. Reschedules must identify an earlier booking on the same application. Each accepted move releases the next link, and an absence correction waits for an absence of the same party. Recovery keeps the producer timestamps and only applies to the original candidate. It runs in the transaction that accepts the prerequisite. The existing `purge` job removes expired rows, and application deletion removes pending updates immediately. No contact information or guest account identifiers enter the waiting table.

This recovery covers new deliveries only. For older missing activities, arrange a controlled replay from the producer while the original records are still retained. Downgrading below `0013` drops waiting rows. Drain or archive the affected events before a rollback.

The first delivery cannot prove that a human selected the intended applicant. The handler therefore adds attributed timeline entries only. It cannot schedule a Kadr interview, retrieve report content, issue a grant, send a message, move an application or make a decision. A reference such as `vaght:<booking_id>` on a derived room needs a separate mapping and is ignored.

Run `apps/api/tests/integration/test_shared_activity.py` and `apps/api/tests/integration/test_vaght_ordering.py` with a dedicated PostgreSQL cluster in `KADR_TEST_PG_ADMIN`. Set `KADR_TEST_SHARED_KAFKA` to a private disposable Kafka broker to exercise the real transport. The test publishes synthetic records to the product topics. Never point it at a shared broker.
