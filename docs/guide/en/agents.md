# Kadr · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Hire two support engineers. Draft the opening, add one essential screening question and inspect the form as a candidate. After the first application arrives, compare the evidence with the same criteria used for the next person.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> For each open role in Kadr, show the total number of applications, how many are new and how many need review. Leave the pipeline unchanged.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Kadr](../../images/assistant-guide.png)

## Search Kadr roles

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Kadr
    Person->>Run: kadr_roles
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_jobs
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Check the résumé excerpt against the original file. A missing date is a question to resolve with the applicant. A screening suggestion never substitutes for an accountable decision.

Reserve screenings against the workspace plan before processing a batch. When an upload is interrupted, inspect the ticket and reservation first. A ZIP may hit the intake service limit earlier than the plan limit.

## Registered workflows

### Check job and referral channels

`channel_review` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `kadr.list_jobs`
2. `moaref.list_referable_jobs`
3. `ahanroba.list_pools`

### Search Kadr roles

`kadr_roles` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `kadr.list_jobs`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 21 · `outward` × 18 · `read` × 43 · `write` × 48

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Compare intake throughput, the screening backlog and outstanding reservations. A slow model can increase the queue even when the web tier has spare capacity. Check one application through to its saved evidence before increasing concurrency.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
