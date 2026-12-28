# 0013 · Hiring insights from the events the products already publish

- **Status:** accepted
- **Date:** 2026-11-07

## Context

Every product reported on itself (Kadr's pipeline reports, Fori's branch funnels, Moaref's referral
reports), but nobody could see one company's hiring across them: how many people applied in Kadr
and Fori this month, how many were hired and onboarded in Pazira, how many came through referrals,
and what the copilot did along the way.

## Decision

Resana Core counts it. Core's worker already consumes every product topic for automations and
webhooks; in the same transaction that marks an event as processed, it adds one to
`insight_counts (org_id, day, metric)`, where the day is the event's own time in Tehran and the
metric is the event type. Counting therefore happens exactly once per event, with no extra
consumer and no personal data (events carry ids only).

Core maps event types to the numbers people ask about: jobs published, applications (Kadr and
Fori), interviews, offers, hires, onboardings (Pazira, and a Fori hire's first shift), contracts,
referrals and rewards paid; anything else is still counted and listed. Core's own tables add the
copilot's runs, automation runs, approvals and exports.

- `/insights` shows the last 7, 30 or 90 days: key numbers with the change from the period before
  and a daily sparkline, the funnel from job to first day with the conversion between steps, a
  breakdown by product and the copilot's activity, in Persian or English with Jalali or Gregorian
  dates.
- `GET /platform/v1/insights?days=30` returns the same as JSON.
- `resana.insights` is an Export Center dataset (activity by day, product and event), and
  `resana.get_insights` is a gateway tool, so Resana Copilot and any MCP client can answer "how many
  people did we hire this month, and from where?".

## Consequences

- Insights start counting when Core runs this version; history before it is not reconstructed.
- A product contributes by publishing its events with the company in `tenantid`, which every
  product already does.
- Event names are now part of a product's reporting contract: renaming one moves its numbers
  to "other events" until Core maps the new name.
