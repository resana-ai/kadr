# 0004 · Language models behind the platform's AI gateway, free OpenRouter models first

- **Status:** accepted
- **Date:** 2026-10-21

## Context

Kadr uses language models for job writing, inclusive-language checks, criteria suggestions, evidence extraction, drafting messages and debrief summaries. Résumés are personal data. Model availability is volatile, and this deployment must use only free models.

## Decision

- Kadr never calls a model directly. It calls `POST /platform/v1/ai/chat/completions` with a versioned `prompt_id` from `prompts/kadr/*/prompt.yaml`. The platform renders the prompt in a Jinja sandbox, masks emails, phones, cards, IBANs and national ids before any external model, and unmasks the answer.
- The platform's router tries an ordered list of models with structured output (`json_schema`, `json_object` or tools). It repairs invalid JSON once, parks a route for 30 s on 429 and for 10 minutes on 404, and waits up to a configured patience for capacity before giving up.
- `require_free: true` on a provider rejects any model id without `:free` at startup.
- Screening runs on the minimized résumé (personal fields and sensitive lines redacted) and is never automatic rejection: a person confirms every band.
- A prompt or model change ships only when `prompts/**/eval.py` passes the thresholds of the product doc §7 (`evals.yml`).

## Consequences

- Swapping or adding a model is a settings change, verified by the eval suite.
- When no model answers, every AI feature has a non-AI path: templates, rule-based inclusive checks, and manual review with `pending_ai` retries.
