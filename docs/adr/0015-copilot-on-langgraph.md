# 0015 · Resana Copilot runs on LangGraph, LangChain and deepagents

- **Status:** accepted
- **Date:** 2026-11-13
- **Changes:** the runtime described in [0010](0010-agents-on-the-platform.md) and
  [0014](0014-skills-specialists-and-connectors.md); the rules in both stay as they are

## Context

The first Copilot was a loop we wrote ourselves: ask the model for one step, run it through the
gateway, write the step on the run's row, repeat. It worked, and it carried everything a run
needs in one function: retries, the step limit, approvals, resuming after a person decides,
delegation to a specialist. Three things made it hard to keep. A run that waited for an approval
could only be resumed by replaying it from its row. A worker that died mid-run left no state
behind. And every new behaviour (planning, notes, sub-agents) meant another branch in the loop.

## Decision

A Copilot run is a LangGraph state graph with five nodes: `think`, `act`, `approve`, `resolve`,
`finish`. The run's row stays the contract with the web apps, MCP and A2A; the graph is how the
run is executed.

- **Tools.** Every tool in the gateway catalog becomes a LangChain `StructuredTool` whose function
  calls the gateway. Tenancy, the person's permissions, the tool's class, the company's per-tool
  rules and approvals stay in the gateway, where they were.
- **Approvals.** `approve` is a LangGraph `interrupt`. The state is kept by a Postgres
  checkpointer (thread id = run id) and removed when the run ends. A decision resumes the thread;
  a waiting run with no checkpoint is entered at `resolve` and continues from its row. If Postgres
  refuses the checkpointer, Core says so in the log and keeps checkpoints in memory.
- **Two engines.** `structured` (the default) asks the model for one JSON step through the
  existing model router, so prompts and budgets are unchanged. `native` binds the tools as
  functions on a chat model that talks to LiteLLM, with the company's tags on every request, and
  falls back to `structured` on error.
- **Deep runs.** `"mode": "deep"` runs a LangChain agent loop with a to-do list, notes in virtual
  files and one sub-agent per specialist, built from deepagents' middleware. A ledger middleware
  records every call as a step, applies the same checks, keeps one tool call per turn and pauses
  on the same interrupt for approvals.

We use deepagents' building blocks, not `create_deep_agent`: that helper adds a general-purpose
sub-agent that holds every tool, which would give the Copilot a path to tools that leaves no step
behind. We also do not use an MCP client inside Core: the gateway's tools are already in-process
objects, and a client session would lose the person's identity and the guarded HTTP client.

## Consequences

- A run survives a worker restart and resumes exactly where a person left it.
- The run view gains `plan` (empty for normal runs) and `POST /platform/v1/copilot/runs` takes an
  optional `mode`. Nothing else in the API changed, so the products' Copilot dock, MCP and A2A
  clients work as before.
- Core opens one more small Postgres pool per process and creates the checkpoint tables on start.
- The runtime, its settings and how to add a node are described in
  [`apps/platform/README.md`](../../apps/platform/README.md).
