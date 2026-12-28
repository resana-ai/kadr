# 0007 · English by default, Persian everywhere

- **Status:** accepted
- **Date:** 2026-10-21

## Context

Kadr serves Iranian companies, many of which hire in English. Every surface must work fully in both languages.

## Decision

- English is the default locale for the recruiter app, careers sites, the candidate portal, emails and SMS. Persian is chosen per user, per applicant and per page, and switches the layout to right-to-left.
- Content that companies write has both languages side by side: job descriptions (`description_en`, `description_fa`), stage names (`name`, `name_en`), organization names and careers-site content.
- AI prompts take the target language as an input. Drafts, reasons and summaries follow the reader's locale.
- Jalali dates and Persian digits are presentation choices made at render time. Data is stored in UTC with ASCII digits.

## Consequences

- Every message key exists in `en.json` and `fa.json`, and a test fails if one is missing.
- E2E tests run the main paths in English and check right-to-left Persian.
