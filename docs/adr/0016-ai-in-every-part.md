# 0016 · AI in every part of the products: the dock, the page assistant and the classifier

- **Status:** accepted
- **Date:** 2026-11-13

## Context

Resana Copilot was a page in Core. A person in Kadr or Pazira could send it a question from the
command menu, and the answer opened in another tab. That made the AI a place people went to,
while the work, the numbers and the lists stayed in the products without it. We wanted the
opposite: the AI where the work is, on every page, in a form that fits what the page shows.

## Decision

Three parts, each small, each the same in every product.

**The Copilot dock** is a chat that opens beside the page (`@resana/ui/ai`, `CopilotDock`). It
starts a normal Copilot run through the product's own server (`/api/copilot/*`, an allow-listed,
same-origin proxy that carries the person's token and organisation), tells the run which page
it was asked from, shows each step, and renders an approval where the run waits for one. "Brief
me on this page" is the first thing it offers.

**The page assistant** is `POST /platform/v1/ai/assist`: a page sends what it already shows the
person and a task (`summarize`, `suggest`, `explain`, `classify`, `draft`) and gets back a
headline, up to five points with a tone, an optional label and up to three next steps the person
can hand to Copilot. It is its own small graph: prepare, generate, verify, fall back.

**The classifier** is `POST /platform/v1/ai/classify`: up to 25 short texts and a list of labels,
one model call, one label with a reason per text.

Rules that hold for all three:

- An answer comes only from what was sent. A number that is not in the context fails the check;
  after one repair attempt the answer is written by rules instead and says so (`source: "rules"`).
- The model never blocks a page: no model, a slow model or a spent budget give a rules answer
  with status 200, and the page part hides itself when the route is not there at all.
- Personal data is masked before the model as in every other AI call; answers are cached for 15
  minutes per company and person; calls are rate limited, metered and audited without content.
- Where a page is about people, the AI describes the work, never the person: the read of a
  pipeline is in counts, and a referral's read says where it stands and what the recruiter does
  next.
- Ahanroba and Niroo sign people in through their own identity, so they serve the same two
  routes natively (`/v1/ai/assist`, `/v1/ai/classify`) with the same contract, and their dock
  answers from the page itself.

## Consequences

- A product adds an AI part to a page in a few lines: `AiInsight` for a read, `AiExplain` for a
  chart, `AiSort` with `AiTag` for a list, `AiDraftButton` for a form.
- Every product's server gains one proxy route, and nothing in a browser ever holds a token.
- The page assistant costs a model call per page view that shows one, bounded by the cache, the
  rate limit and the monthly AI budget.
