# 0012 · A company's look and formats, set once for every product

- **Status:** accepted
- **Date:** 2026-11-07

## Context

Each product had its own accent (sky for Kadr and Pazira, copper for Fori, violet for Moaref) and
its own idea of the company's language and calendar. Companies asked for their own brand in the
tools their people use every day, and for one place to say "Persian, Jalali, weeks start on
Saturday" instead of choosing it in every export and every product.

## Decision

Resana Core keeps a **workspace** for each company (`orgs.settings.workspace`, next to the brand
color and logo it already had):

- **Brand.** Owners and admins pick a preset or any color on `/orgs/{id}/workspace` and choose
  whether every product should use it. Core derives the tokens a product needs (`accent`,
  `accent_strong` for white-on-color buttons, `accent_fg` for text, `accent_soft`) for light and
  dark surfaces, shading the color until text reaches WCAG AA (4.5:1) and indicators 3:1, so no
  brand color makes a product unreadable.
- **Formats.** Default language, calendar (Jalali or Gregorian), first day of the week, digits and
  table density. Exports and scheduled reports already follow them.
- **One endpoint.** `GET /platform/v1/public/orgs/{org_id}/appearance` returns the name, logo URL,
  brand, tokens and formats (public, cached for five minutes); `GET`/`PUT
  /platform/v1/orgs/{org_id}/workspace` read and change them over the API.
- **Products apply it.** Kadr, Pazira, Moaref and Fori render a small server component in their
  signed-in layout that reads the appearance and, when the company opted in, overrides their accent
  variables for light and dark. It accepts only plain colors (hex or `rgb(r g b / a)`), so the
  endpoint cannot inject CSS, and it renders nothing when Core is unreachable.

## Consequences

- A company's people see its color in every product within five minutes of saving it, and the
  products stay legible whatever the color.
- Products keep their own accent until a company opts in; their marks and icons are unchanged.
- Ahanroba and Niroo keep their own Core edition (ADR 0010), so they will follow once they read
  the shared Core's appearance.
