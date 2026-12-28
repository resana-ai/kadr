# 0010 · An AI agent on the platform: one MCP gateway, Resana Copilot, automations and A2A

- **Status:** accepted
- **Date:** 2026-11-07

## Context

Every Resana product already exposed MCP tools with an authority class (`read`, `write`,
`outward`, `critical`) and asked Core's policies before outward actions, but an agent had to know
each product's URL, hold a token for each audience and enforce people's approvals itself. The
products were integrated with each other (events, the product gateway) but not with an agent that
could act across them, and nothing turned their events into work.

## Decision

Resana Core (Kadr's `apps/platform`) becomes the agentic layer of the Resana Hire Stack:

- **One MCP gateway.** Core lists every registered product's tools as `<product>.<tool>` at
  `/mcp` and forwards each call with a five-minute token for the person (`sub`), the product's
  audience and agent scopes, and the agent named in `act`. Outward calls without a matching
  approval become an approval request; an approved call runs once, exactly as approved (matched
  by an arguments digest); critical calls are forwarded and the product returns a draft for a
  person, and a critical call that returns `ok` is logged and treated as a draft anyway.
- **Resana Copilot.** A structured-output agent loop (plan, call, observe; at most the company's
  step limit) runs in the background, stops at `waiting_approval`, resumes after the person
  decides, refuses to repeat a call that already succeeded, and may only report actions that
  appear in its steps. It answers in the person's language.
- **Company rules.** Owners and admins choose the autonomy (ask, or trusted for outward actions),
  the products, the model alias (balanced, deep reasoning, fast), standing instructions and a rule
  per tool (`ask` or `off`). The rules hold in the gateway, in the copilot and in the products'
  own `/policies/check`, so they apply to every agent, not only ours. Critical stays critical.
- **Briefing.** The copilot reads the read tools that need no input (as the person, audited),
  masks personal data and asks the company's model for up to four next steps; Valkey caches it for
  15 minutes per person and language, and fresh briefings are rate-limited.
- **Automations.** A company maps a product event type to an instruction. Core's worker, which
  already consumes every product topic, starts a copilot run as the automation's owner when an
  event of that type arrives for the company (`tenantid`); runs are deduplicated by event id,
  throttled per automation, and notify the owner when they need approval or finish. Events carry
  ids only, so the agent looks people up through the owner's own read tools.
- **Agent2Agent.** Core publishes an agent card at `/.well-known/agent-card.json` and maps
  `message/send` and `tasks/get` at `/a2a` onto copilot runs; `waiting_approval` is the task state
  `input-required` with the link where the person approves. A calling agent can never approve.
- **Everywhere.** Every product's web app renders a launcher to Core's copilot when
  `RESANA_COPILOT_URL` is set (server-side, at request time), and Core opens with that product's
  context. Products' own agents become tools (`pazira.ask_handbook`).
- **Observability and cost.** Every model call tells LiteLLM the company (end user) and the
  product, prompt and feature (tags); with `PLATFORM_OTEL_ENDPOINT` Core traces requests and
  propagates W3C trace context to the products it calls.

## Consequences

- An agent needs one token and one URL for the whole stack, and people stay in charge of what
  leaves the company and of decisions about people, whichever agent acts.
- Products keep owning their tools, classes and data; adding a product to the copilot is
  registering its manifest with tools and agent scopes.
- Tier B products (Ahanroba, Niroo) keep their own Core edition; they reach the copilot through
  events and the launcher, not yet through the gateway.
- The copilot's quality depends on tool descriptions: live runs drove fixes to Kadr's, Fori's and
  Moaref's descriptions and arguments, and `tests/e2e/agent_journey.py` keeps checking the
  contract with the real model.
