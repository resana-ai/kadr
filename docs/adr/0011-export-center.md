# 0011 · One export center for the whole stack

- **Status:** accepted
- **Date:** 2026-11-07

## Context

Moaref, Fori and Pazira could each export a few of their own lists, and Kadr could export
applications as CSV, but every product did it differently and nothing covered the stack: a hiring
manager could not get this week's applicants from Fori, the onboarding status from Pazira and the
copilot's own record into the files their company actually works with, in Persian, with Jalali
dates, on a schedule.

## Decision

Resana Core (Kadr's `apps/platform`) hosts the **Export Center**:

- **Datasets are the read tools people already have.** Any `read` tool a product exposes through
  the MCP gateway that needs no input it cannot describe is a dataset (`fori.list_applicants`,
  `kadr.list_jobs`, `pazira.get_onboarding_status`, ...). Core reads it as the person, with a
  five-minute token whose `act` names `resana-exports`, follows `next_cursor` (or `page`) pages up
  to 50,000 rows, and records the export in the audit chain. Company tool rules apply: a tool that
  is `off` or `ask` cannot be exported. Core adds its own datasets: members, copilot activity,
  approvals and the audit log (the last two for owners and admins).
- **Formats are first-class.** Excel files are written natively (no dependency): a header row with
  a filter, frozen panes, real dates for Gregorian, right-to-left sheets and Persian headers for
  Persian, and an About sheet with the source and filters. CSV carries a BOM for Excel and
  neutralises spreadsheet formulas. PDF is a WeasyPrint report in Vazirmatn or Sora with Persian
  digits and Jalali dates (up to 2,000 rows). JSON keeps the column labels and values.
- **Jobs and files.** An export is a job (`queued`, `running`, `done`, `failed`, `expired`); the API
  process runs it at once and Core's worker picks up anything left behind, fails jobs stuck for
  15 minutes and deletes files after 7 days. Files live in Core's file store and are downloaded
  through signed links.
- **Schedules.** People schedule any export daily, weekly or monthly at a Tehran hour; Core's worker
  fires due schedules and emails the file (attached up to 4 MB, otherwise linked) to the members
  of the company the owner chose.
- **Agents.** Core's gateway serves two tools of its own, `resana.list_export_datasets` (read) and
  `resana.export_data` (write), so Resana Copilot and any MCP client can turn "export this week's
  applicants to Excel" into a file and a link.
- **Everywhere.** `/exports` is the page, `/platform/v1/exports` and `/platform/v1/export-schedules`
  are the API, and products can link to `/exports?dataset=<product>.<tool>`.

## Consequences

- A product gets exports in four formats, schedules and agent access by exposing a read tool; it
  keeps owning its data and permissions.
- Exports are as wide as the person's own access, and every one of them is in the audit chain.
- Tool descriptions and field names now also shape files: plain, stable field names give readable
  columns, and Core translates common ones to Persian.
