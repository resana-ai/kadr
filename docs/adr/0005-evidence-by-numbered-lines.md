# 0005 · Screening evidence cited by line number and verified

- **Status:** accepted
- **Date:** 2026-10-21

## Context

The product promises that every AI verdict quotes the résumé and that quotes not in the text become "unknown" (§7: valid quotes ≥ 99%). Asking models to copy quotes verbatim fails often with Persian half-spaces, digits and long lines.

## Decision

- The résumé is minimized, split into numbered lines (`L1: …`, at most 320 characters each), and the model cites `evidence_lines` instead of copying text.
- `resolve_lines` turns line numbers into quotes from our own text. `verify_quotes` checks every quote against the canonicalized original (Persian normalization, ASCII digits, whitespace).
- A `met` or `partial` verdict without surviving evidence becomes `unknown`. The band is computed by code (`band_for`), never by the model.

## Consequences

- Citation validity is measurable and close to 100% (see the evidence extractor eval).
- Explanations shown to recruiters are always real lines from the résumé.
