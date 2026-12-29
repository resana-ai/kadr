# Resana Core

Resana Core is the shared platform behind the Resana hiring products (Kadr, Pazira, Moaref, Fori,
Ahanroba, Niroo). It owns identity and organizations, billing and usage, consent, messages, files
and documents, and it is where the AI lives: the model router, the MCP gateway that puts every
product's tools behind one URL, Resana Copilot with its specialists, skills and automations, and
the in-page assistant.

This page covers the two AI parts that are built on LangChain, LangGraph and deepagents: the
[agent runtime](#agent-runtime) and the [in-page assistant](#in-page-assistant).

## Agent runtime

A Copilot run is one row in `platform.copilot_runs` and one LangGraph thread. The row is the
contract with the web apps, MCP and A2A: its `steps`, `status`, `answer` and
`pending_approval_id` are what they read. The graph is how the run is executed.

```mermaid
flowchart TD
    start([start]) -->|new run| think
    start -->|run with steps and no checkpoint| resolve
    think -->|one tool call| act
    think -->|answer, or the step limit| finish
    act -->|result recorded| think
    act -->|the step needs a person| approve
    approve -->|approve or reject arrives| resolve
    resolve -->|approved step replayed| think
    resolve -->|the replay needs a person again| approve
    finish --> done([end])
```

| Node | What it does |
| --- | --- |
| `think` | Loads the person's catalog, skills and specialists once, stops at the company's step limit, and asks the model for the next step through a LangChain chat model. |
| `act` | Runs exactly one tool call. It refuses unknown tools, skips a call that already succeeded with the same arguments, makes the model read a shelved tool before changing anything with it, and writes the step to the run row before and after the call. |
| `approve` | Calls LangGraph's `interrupt`. The run stops here, with its state in the checkpointer, until a person decides. |
| `resolve` | Replays every step the person approved through the gateway, exactly as approved, and records it as an `approved_retry` step. |
| `finish` | Marks the run done. |

State is small: `messages` (the model's tool calls and what they returned), `waiting` (the
approval a paused run is waiting for) and `verdict` (the decision it was resumed with). Everything
that belongs to one execution and must not be stored, such as the database session, the person,
the company settings and the tools, travels as the graph's context (`Bench`).

### Tools

Every tool in the gateway catalog becomes a LangChain `StructuredTool` (`agentic/tools.py`). The
tool's function calls the gateway, so the rules stay where they were: tenancy, the person's
permissions, the tool's class (`read`, `write`, `outward`, `critical`), the company's per-tool
rules and approvals. A dot is not allowed in a function name, so `fori.publish_job` is offered to
the model as `fori__publish_job` and mapped back before anything is recorded.

When tools are bound as functions, each one also takes an optional `why`: one sentence the model
writes for the person. It becomes the step's thought and the text shown with an approval request,
and it is never sent to the product.

### Approvals and checkpoints

When the gateway answers `pending_approval`, `act` marks the run `waiting_approval` and the graph
parks on the interrupt in `approve`. `POST /platform/v1/copilot/runs/{id}/decisions` records the
decision on the step and resumes the thread with `Command(resume=...)`; any worker can do that,
because the state is in Postgres.

- The checkpointer is `AsyncPostgresSaver` from `langgraph-checkpoint-postgres`. Its tables
  (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`) live in the
  `platform` schema and are created when Core starts, outside any open transaction.
- The thread id is the run id. A run's checkpoints are deleted when it ends; the run row is the
  lasting record.
- If Postgres refuses the checkpointer, Core logs `copilot.checkpointer_unavailable`, keeps
  checkpoints in memory and tries Postgres again after a minute.
- A waiting run that has no checkpoint (it started before this runtime, or the process restarted
  on the in-memory saver) resumes from its row: the graph is entered at `resolve`.

### Engines

| `PLATFORM_COPILOT_ENGINE` | How the model step works |
| --- | --- |
| `structured` (default) | `StepChatModel`, a LangChain chat model over Core's model router. The model gets the same prompt as before and answers with one JSON step; the router keeps its fallbacks, repair attempt and cool-downs. |
| `native` | `ChatOpenAI` from `langchain-openai` against the gateway provider (LiteLLM), with the tools that are ready bound as functions and the run's steps replayed as a tool-calling transcript. Requests carry the tenant tags and the end user, and the company's model is asked first with the others as fallbacks. If tool calling fails, the step falls back to the structured engine. |

Both engines take one tool call per step, so a run reads the same in the product whichever engine
produced it.

### Specialists

In a normal run the lead agent hands work over with the `resana.delegate` tool. The specialist
runs as a child run, with its own row, its own thread and only the tools it is allowed, and its
report comes back as the tool's result. If the specialist needs a person, the parent waits on the
same approval and continues when the child finishes.

### Deep runs

A run started with `"mode": "deep"` (or every run, with `PLATFORM_COPILOT_MODE=deep`) is for goals
with several parts. It is a LangChain `create_agent` loop assembled from deepagents' building
blocks:

```mermaid
flowchart LR
    goal([goal]) --> model
    model -->|one tool call| ledger{ledger}
    ledger -->|write_todos| plan[plan in state]
    ledger -->|ls, read_file, write_file, edit_file| files[virtual files in state]
    ledger -->|task| specialist[specialist child run]
    ledger -->|product tool| gateway[MCP gateway]
    gateway -->|needs a person| pause([interrupt])
    specialist -->|needs a person| pause
    plan --> model
    files --> model
    specialist --> model
    gateway --> model
    model -->|answer| done([end])
```

- **Planning:** `TodoListMiddleware` gives the agent `write_todos`. The latest plan is returned
  as `plan` on the run.
- **Notes:** deepagents' `FilesystemMiddleware` on a `StateBackend` gives `ls`, `read_file`,
  `write_file` and `edit_file`. The files exist in the graph state of that run only; there is no
  shell and no access to a real file system.
- **Sub-agents:** deepagents' `SubAgentMiddleware` gives the `task` tool with one
  `CompiledSubAgent` per enabled specialist. Calling it starts the same child run as
  `resana.delegate` does.
- **The ledger** (`agentic/deep.py`) is the middleware that keeps a deep run inside the rules. It
  records every tool call as a step on the run row, applies the same checks as `act`, keeps the
  agent to one tool call per turn, stops at the company's step limit, and pauses on a LangGraph
  interrupt when a step needs a person. After the decision the tool call is replayed from the
  step, so nothing runs twice.
- `ModelCallLimitMiddleware` bounds a run that keeps planning without acting, and
  `ModelFallbackMiddleware` falls back from the gateway's models to the structured engine.

Planning and note steps are recorded as `resana.write_todos`, `resana.write_file` and so on; they
do not count against the company's step limit. A deep run that loses its checkpoint continues as
a normal run from its row.

`create_deep_agent` itself is not used: it adds a general-purpose sub-agent that holds every tool,
a summarizer and provider profiles on its own, and the Copilot must not have a path to a tool that
is not recorded and gated. `langchain-mcp-adapters` is not used either: the gateway's tools are
already objects in this process, and reaching them through an MCP client session would drop the
person's identity and the guarded HTTP client for no gain.

### Code map

| Module | Holds |
| --- | --- |
| `agentic/runner.py` | The run graph: state, nodes, compilation, resume. |
| `agentic/bench.py` | `Bench`, the context of one execution: catalog, skills, specialists, models, hand-overs, replay of approved steps. |
| `agentic/deep.py` | The deep agent, its ledger and the specialists as sub-agents. |
| `agentic/driver.py` | `drive` and `spawn`: pick the graph, map failures to the run row, resume the parent, clean up checkpoints. |
| `agentic/tools.py` | Gateway tools as LangChain tools. |
| `agentic/models.py` | `StepChatModel` and the `ChatOpenAI` factory for the gateway provider. |
| `agentic/checkpoint.py` | The Postgres checkpointer and its in-memory fallback. |
| `agentic/prompting.py` | Prompts, the tool shelf and the step schema. |
| `agentic/assist.py` | The in-page assistant's graph. |
| `services/copilot.py` | What the API calls: start, decide, briefing, settings, views. |

### Settings

| Variable | Values | Default |
| --- | --- | --- |
| `PLATFORM_COPILOT_ENGINE` | `structured`, `native` | `structured` |
| `PLATFORM_COPILOT_MODE` | `steps`, `deep` | `steps` |
| `PLATFORM_COPILOT_CHECKPOINTER` | `postgres`, `memory` | `postgres` |

`POST /platform/v1/copilot/runs` also accepts `"mode": "steps"` or `"mode": "deep"` for one run.

## In-page assistant

Two routes answer for one part of a page. Both are for a signed-in person in a company
(`Authorization` and `X-Resana-Org`, like `GET /platform/v1/copilot/briefing`).

### `POST /platform/v1/ai/assist`

```json
{
  "product": "kadr",
  "surface": "pipeline",
  "task": "summarize",
  "locale": "en",
  "title": "Hiring pipeline",
  "context": {"open_roles": 4, "candidates": 37, "stalled": 6},
  "instruction": "What needs my attention?"
}
```

`task` is `summarize`, `classify`, `suggest`, `explain` or `draft`. `classify` needs `labels`
(2 to 12 of `{"value", "description"}`). `context` is what the page already shows, at most
16 000 bytes. `refresh: true` skips the cache.

```json
{
  "task": "summarize",
  "headline": "6 of 37 candidates are stalled across 4 open roles.",
  "points": [{"text": "6 candidates have not moved.", "tone": "warn"}],
  "label": null,
  "actions": [{"label": "Review stalled", "prompt": "List the 6 stalled candidates in Kadr"}],
  "draft": null,
  "source": "model",
  "model": "resana-fast",
  "cached": false,
  "generated_at": "2026-11-13T08:00:00+00:00"
}
```

### `POST /platform/v1/ai/classify`

```json
{
  "product": "pazira",
  "surface": "inbox",
  "labels": [{"value": "question", "description": "asks something"}, {"value": "thanks"}],
  "items": [{"id": "msg_1", "text": "When does the interview start?"}]
}
```

Up to 25 items are sorted in one model call. Every id comes back once and in order:

```json
{
  "items": [{"id": "msg_1", "label": "question", "confidence": 0.8, "rationale": "Asks when."}],
  "source": "model",
  "model": "resana-fast",
  "cached": false
}
```

### How an answer is made

```mermaid
flowchart LR
    start([request]) --> prepare
    prepare -->|a model may be asked| generate
    prepare -->|no model, or the AI budget is used up| fallback
    generate -->|structured output| verify
    generate -->|unavailable, or over the time budget| fallback
    verify -->|usable| done([response])
    verify -->|not usable, first time| generate
    verify -->|not usable again| fallback
    fallback --> done
```

- **prepare** writes the prompt from the request and masks personal data (emails, phone numbers,
  card and national id numbers) before it leaves Core.
- **generate** asks the model router for structured output inside a time budget
  (`PLATFORM_AI_ASSIST_BUDGET_SECONDS`, 20 seconds by default).
- **verify** cuts the answer to the response shape, keeps only labels that were given, and drops
  every point, action and rationale that cites a number the page does not show. Numbers are
  compared by value, the length of a list counts as shown, and a share such as 0.42 allows 42. An
  empty headline, a headline or draft with a number that is not shown, or an answer whose points
  were all dropped is sent back to the model once.
- **fallback** is deterministic: the headline is the title (or the surface), the points are the
  simple top-level fields of the context, and every label is null. The response says
  `"source": "rules"`, and Core logs one `ai.assist_fallback` line with the product, the surface,
  the task and the reason (`timeout`, `unavailable`, `invalid`, `number_check`, `budget` or `off`),
  never the content.

The model can never make these routes fail. What can fail is the request itself: 413 for a
context that is too large, 422 for a request that does not fit, 429 past 60 requests a minute per
person and route.

Model answers are cached for 15 minutes per company, person and request. Every answered request
writes one `ai_calls` row and usage records (`ai_requests`, `ai_tokens`) under the request's
product, and one audit event (`ai.assist` or `ai.classify`) that carries the product, the surface,
the task and the source, never the content.

## Tests

```bash
uv run --frozen pytest apps/platform/tests apps/api/tests/integration/test_copilot.py apps/api/tests/integration/test_copilot_graph.py apps/api/tests/integration/test_agent_team.py apps/api/tests/integration/test_ai_assist.py
```

The integration tests start Core against a throwaway Postgres and script the model, so they are
deterministic: `test_copilot_graph.py` covers the checkpoint, approve, reject, resume without a
checkpoint, the native engine against a fake gateway, and deep runs; `test_ai_assist.py` covers
both in-page routes.
