# Run Kadr from source

Use a private development host with a fresh Docker Compose project. Keep the development credentials and uploaded résumés inside that environment. The [recruiter app](../apps/web) and [careers site](../apps/careers) both use the [same API](../apps/api). This checkout includes a development platform, so a second Core deployment is optional.

## Install and open the two clients

Use Python 3.14, uv, Node 22.12 or later, pnpm 10, GNU Make and Docker Compose. From the repository root run

```bash
uv sync --all-packages --frozen --python 3.14
pnpm install --frozen-lockfile
make dev
docker compose ps
```

The [Makefile](../Makefile) starts the [Compose services](../compose.yaml), waits for them and runs the seed through Mailpit. Keep the tracked development settings in place for a standalone trial. Do not copy development credentials into a shared installation.

| Check | Expected result |
| --- | --- |
| [Platform readiness](http://localhost:8080/readyz) | The platform is reachable before signing in. |
| [API readiness](http://localhost:8000/readyz) | The API can serve the team workspace. |
| [Recruiter app](http://localhost:3000) | Sign in with the local demo account in the [quick start](../DEVELOPMENT.md#quick-start). |
| [Careers site](http://localhost:3100/c/diginow) | A separate browser profile can browse the seeded company. |
| [Mailpit](http://localhost:8025) | Development messages stay in the private sink. |

## Preview the standalone recruiter app

Use a free port for the web build when Compose already owns port 3000. Run these commands from the repository root after installing the workspace packages.

```bash
pnpm --dir apps/web run build --webpack
PORT=3107 pnpm --dir apps/web run preview
```

Open [sign-in](http://localhost:3107/signin) and [documentation](http://localhost:3107/docs). Check [Persian sign-in](http://localhost:3107/fa/signin) and [Persian documentation](http://localhost:3107/fa/docs) in a second browser profile. Follow a link into a feature guide and use Back to return. The preview serves the compiled web app. Signing in also needs the development services and a callback registered for the preview origin.

> [!TIP]
> The preview copies the public files and compiled assets into the standalone directory, then listens on `localhost`. Binding the standalone process directly to `127.0.0.1` can cause English pages to redirect repeatedly. Stop the process with Ctrl+C before rebuilding. The container keeps its own network settings.

## Review a private application

1. Open **Jobs** and create a draft. Check **Drafts** before trying another save after a connection problem. Retrying an unchanged submission can recover the existing job. Beginning a separate submission can create another job.
2. In **Imports**, choose that draft. Use a synthetic CSV or ZIP with fictional contacts. The history panel can filter by job title, format and result. Expand a reported problem to read the recovery step.
3. If a scan produces an uncertain email or phone, compare it with the source. Re-enter only a channel you can verify. Leave the other channel on hold. Refresh if a teammate has already edited the candidate.
4. Open the candidate again after refresh and confirm that only reviewed channels offer active contact links. This walkthrough ends before outreach or publishing.

## Follow a document through the system

The [intake worker](../apps/intake) asks the document service to extract text. The API records candidate changes and source information under the active organization. Screening can request a model assessment, but the [screening worker](../apps/screening) checks quoted evidence before it contributes to a score. The recruiter makes the decision.

The [system diagram](../DEVELOPMENT.md#architecture) distinguishes the bundled platform from a connected installation. For a shared workspace, follow the [configuration reference](configuration.md) and [integration guide](integrations.md) for the same issuer, API audience, callback URLs and organization. Do not mix development sessions with production endpoints.

## Recover and stop

If startup stops before seeding, inspect `docker compose ps` and each failed service's health before retrying. If the stack is healthy and the original seed did not run, use `make seed` once. If a job exists but imports stop advancing, check the intake process and document service before submitting more copies. Keep names, raw documents and recipient details out of issue reports.

Use `make down` to stop the development stack. For a change to the import flow, inspect the [intake rationale](maintainers/intake.md) and the [contact review tests](../apps/api/tests/integration/test_contact_review.py).

