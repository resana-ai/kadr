# 0014 · Skills, specialist agents and outside tools for Resana Copilot

- **Status:** accepted
- **Date:** 2026-11-12

## Context

Resana Copilot was one agent with one prompt and every product's tools in front of it. That works
for a lookup or a single action, and it stops working as the catalog grows: with six products the
model chooses among fifty tools on every step, a company's own way of working ("how we do a first
read", "what a weekly report contains") lives in nobody's prompt, and a job of ten steps inside
one product spends the whole step budget of the run. Companies also asked to reach tools that are
not Resana products, such as a pay-scale service or their messenger, without us writing a
connector for each.

## Decision

Core gains three things, all per company, all under the approval rules that already exist.

**Skills** are playbooks: a name, one sentence on when to use it, the steps and rules, and the
tools it relies on. Seventeen ship with Core (open a role, first read, interviews, offers, first
day, probation and check-ins, referrals, referral rewards, shifts, sourcing from the talent
bank, outreach review, a small-business hire, candidates' questions, what is stuck, the week
ahead, the weekly report, export); owners and admins add up to fifty of their own and switch built-in ones off.
Every built-in skill belongs to a specialist. Disclosure is
progressive: the model sees only the one-line list, loads a playbook with `resana.use_skill`
when the goal calls for it, and from then on the loaded text is part of its prompt. A skill is
offered only when at least one of its tools is in the person's catalog, so a company without
Fori never sees the shifts playbook.

**Specialist agents** are a role, a scope and a budget: instructions, the products or the exact
tools they may use, the skills they start with, optionally a model and a step limit. Seven ship
with Core (recruiter, onboarding partner, referral coach, shift hiring lead, talent sourcer,
small-business recruiter, and a hiring analyst that reads everywhere and changes nothing);
admins add up to thirty. A person can ask one directly, an automation can run as one, and the
copilot hands one a self-contained task with `resana.delegate`.

A hand-over is a child run: `copilot_runs.parent_id` and `agent`. The specialist gets only its
own tools (and never `resana.delegate`, so the depth is one), signs its product tokens as
`resana-copilot:<agent>`, and reports its answer and its steps back as the result of the
parent's step. If the specialist reaches an outward action, the child waits, the parent waits
with the same approval, and one decision on either run resumes both. A run hands over at most
four times.

**Connectors** bring an outside MCP server into the catalog. An admin gives an https address, a
header and a secret (sealed with Core's key, never returned), and a level of trust. Its tools
appear as `<connector>.<tool>`, marked as outside Resana. What the server calls read-only may run
at once; everything else waits for a person, always under "always ask", and under "like your own
products" only as far as the company's autonomy allows. Per-tool rules (ask, off) apply as they
do to product tools.

**The tool shelf** keeps the prompt bounded as products add tools (the six products serve 147
between them). While the catalog fits a budget, every tool is listed with its description and
arguments, as before. Above the budget, only the tools in use are listed that way: Core's own
tools, the tools of the loaded skills, tools the run already called, and tools the model asked
for with `resana.load_tools`. The rest sit on a shelf, by product, as one line each without
arguments. A read tool called straight from the shelf simply runs. A write, outward or critical
tool called from the shelf does nothing: the step answers with the tool's arguments, and the
model calls it again once it has seen them. A specialist's catalog is one product, so it rarely
needs the shelf. `resana.load_tools` exists only inside the copilot; other agents get full
schemas from `tools/list`.

The gateway serves all of it to other agents as well. `/mcp` now also answers `prompts/list` and
`prompts/get` (the company's skills), `resources/list` and `resources/read` (company profile,
30-day hiring numbers, the agent roster, each skill), and `tools/call` on `resana.delegate` runs
a specialist and returns its answer. The A2A card lists the specialists, and `metadata.agent`
addresses one.

## Consequences

- The orchestrator's prompt gets shorter as work moves to specialists with narrow catalogs, and
  a long job no longer exhausts the parent's step limit. Cost is bounded by the step limits and
  the four hand-overs, and every model call is tagged with the agent for LiteLLM's budgets.
- Instructions written by a company's admins become part of the model's prompt for that
  company. They are trusted at the level of an admin, the same as the copilot's company
  instructions, and every change is in the audit log.
- Tool descriptions and results from a connector are untrusted text. They are length-limited,
  labelled as outside Resana, and the agents are told that tool results are data, never
  instructions. Arguments sent to a connector leave the platform; the page says so.
- Connector addresses are checked like webhook addresses (https, a public address, no
  credentials in the URL), on save and again on every call, redirects are not followed and
  answers are capped at 1 MB.
- Insights count hand-overs separately from the runs people start.
- A model cannot guess the arguments of a tool that changes something: it has either seen them
  or the call is turned into a look-up. The price is one extra step the first time a run uses a
  shelved write tool without a skill; loading the skill for the job avoids it.
