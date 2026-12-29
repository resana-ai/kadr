# Resana browser companion

A browser extension (Manifest V3) that does Resana's work on sites that have no API. It runs in the
person's own browser, in the session they are already signed in to, so no board password is ever
stored by Resana.

## What it does

| On this kind of page | It does |
| --- | --- |
| A board's "post a job" form | Fills the form from the role, picks the category with the assistant when no option matches by name, publishes, and reports the public link, the manage link and the applicants link back to the product that asked |
| A board's applicants list | Reads the people on the page (name, contact, résumé, date), uploads each résumé file to Resana so it is parsed and screened, and imports them into the role they applied for |
| A board's job page with a close button | Closes the job and confirms the dialog |
| A profile on LinkedIn, GitHub, or any page with a person in its structured data | Shows the person, an AI read of the profile, and one click to add them to a Kadr job, an Ahanroba pool, a Niroo hire or a Moaref referral |
| A message box on LinkedIn, Telegram Web, Bale Web or Instagram | Drafts a first message with the assistant and puts it in the box; the person sends it |
| A form that asks for a person's details, on any site | Fills it from a Pazira new hire when the person opens the panel there |

Sites it knows: Jobinja, JobVision, Quera, IranTalent, e-Estekhdam, Karboom, Divar, LinkedIn,
GitHub, Telegram Web, Bale Web, Instagram.

## How it works

1. **Pairing.** In a Resana product, Settings → Browser companion → "Pair this browser" (Ahanroba
   and Niroo, which sign people in on their own, link to the same page in the Resana account). The page
   hands a one-time code to the extension, and the extension asks the person to confirm on its own
   page before anything is paired. The extension then holds a device token that either side can
   revoke.
2. **Queued work.** A product queues a task in Resana Core (`publish_job`, `remove_job`,
   `sync_applicants`, `capture_profile`, `send_message`, `fill_form`). The extension checks every
   30 seconds, and at once when a Resana page nudges it. It claims the task, opens the page in a
   background tab, does the work, reports the result and closes the tab.
3. **When the person is needed.** Signed out of the board, a captcha, or a required field it could
   not decide: the task waits with that note. After a sign-in the task resumes on the next visit to
   that site. For a half-filled form the tab stays open, the note docks away from the publish
   button, and the person's own submit is recorded as the result. Nobody copies a link into Resana.
4. **The panel.** On the sites above a small Resana button opens a panel with what is possible on
   that page. Everything it does goes through the same product tools the agents use, as the person.

The form engine does not rely on a site's CSS classes. It reads each control's label (`label`,
`aria-label`, `aria-labelledby`, placeholder, legend, the text above it), matches it to a field in
Persian or English, and fills inputs, selects, radio groups, checkboxes, custom dropdowns, tag boxes
and rich-text editors in a way script-driven pages register. The field names and choices come from
Resana Core and can be extended there without a new release; the list of sites cannot.

## Build and load

```bash
pnpm --filter @resana/overlay build
```

Load `apps/overlay/dist` as an unpacked extension (`chrome://extensions`, Developer mode).

## Tests

```bash
pnpm --filter @resana/overlay test
```

Unit tests for the engine on fixture pages (jsdom).

```bash
pnpm --filter @resana/overlay e2e
```

Loads the built extension into Chromium and drives it against fixture sites served on the real
hostnames (`fixtures/server.mjs`) and a stand-in for Core's companion API: pairing with and without
confirmation, posting on four different kinds of form, the sign-in wait, a half-filled form finished
by the person, applicants, closing a job, the profile panel, a personal-data form, and posting from
the panel for Kadr, for a Fori branch opening (`fori.post_opening`) and for a Niroo hire, whose
owner approves the ad in Niroo first. `OVERLAY_CHROMIUM=/path/to/chrome` runs the tests on a
Chromium that is already installed instead of Playwright's own build; `OVERLAY_HEADED=1` shows the
browser.

## What has and has not been verified

The fixture pages are stand-ins written for these tests: a classic form with `label for`, a
script-driven form with controlled inputs, custom dropdowns and a rich-text editor, an English form
with placeholders and a tag box, and a three-step wizard. The real employer panels of the boards
could not be opened from the environment this was built in, so nothing here has run against a live
board. The first time a company uses a board, turn "Publish without stopping" off in the extension
settings and check the filled form once.

The panel has also run against the real products on the local Resana stack, with only the
third-party pages served by the fixtures:
- A LinkedIn profile into a Kadr job. A second try says the person is already there.
- The same profile to Moaref. With no mobile on the page, no referral is made; the panel hands back
  the referrer's own link.
- The same profile into an Ahanroba pool, through the shared Core's gateway. A second try says the
  person is already there.
- A personal-data form filled from a Pazira new hire. Fields the person may see only masked stay
  empty for them to type.
- A board's applicants into a Fori opening. People without a mobile are counted, not sent.

LinkedIn and GitHub profile reading is modelled on those sites' public markup (vcard and microdata
on GitHub, section anchors and structured data on LinkedIn) and falls back to structured data and
plain text when a page looks different.

## In Kadr

A job board without a partner API is published in "companion" mode. Kadr's publisher queues the
post in Core, a paired browser does it, and the public link, the manage link and the applicants link
come back as the posting's state. Every six hours, or when someone presses "Read applicants now",
the browser reads the board's applicants page; the people come into the job as board applications,
each one once, with their résumé file. Closing the job closes the ad on the board.

The tools the panel calls in Kadr are `list_open_roles`, `import_candidate` (a person from a
profile page, deduplicated on e-mail, phone or profile URL) and `import_applicants` (a board's list,
at most 200 at a time). Résumés go to Core with `POST /platform/v1/companion/files` and a signed
upload; at most 20 per page, 10 MB each.

## In Ahanroba

On a profile page the panel lists the company's Ahanroba pools and adds the person with
`ahanroba.import_talent`, deduplicated on e-mail, phone or profile URL. Ahanroba keeps its own
accounts, so it answers the shared Core's gateway in the workspace linked to the company, as the
member with the person's verified e-mail and that member's role. Someone with no account in that
workspace is refused, and the panel says so.

## In Fori

Divar and the job boards are a branch opening's "companion" channels by default. Fori queues the
post in Core. The paired browser posts it with the company's own account and the opening's tracking
link, and the ad's links come back on the requisition page under "Where it's posted". Applicants are
read every six hours, or on "Read applicants now", and each joins the opening's review queue once.
Fori brings in only people with an Iranian mobile, because it reaches applicants by SMS. Closing the
opening closes the ad. On a board's own "post a job" page, the panel posts a chosen branch opening
with `fori.post_opening`.

This has run end to end on the local Resana stack against the fixture Jobinja. The browser was
paired from Fori, then the ad was posted and went live with its links. Its applicants were read:
the two of three with a mobile came in, with their résumés downloaded. The opening was closed, which
closed the ad, and the browser was unpaired.

## In Niroo

When Niroo is joined to Resana Core, Divar and the job boards run the same way. The hire page shows
each board ad's state, what the browser is doing, and the board's links, with "Read applicants now"
and "Close ad". Posting from a board's page with `niroo.publish_ad` puts the channel on the owner's
approval card. Nothing is posted until the owner approves it in Niroo, and the panel says so.
Niroo's side is covered by tests against a stand-in for Core's companion. It has not run on a live
stack, because the local stack runs Niroo standalone, and there board ads stay guided.

## What it is allowed to do

- It acts only on the built-in list of sites. Configuration from the server can add field names,
  never a host.
- It calls only the product tools Core allow-lists for the companion, as the paired person; a
  critical action is never one of them.
- A page cannot pair the browser by itself: the request needs the Resana marker on the page and a
  confirmation on the extension's own page.
- It never re-sends a form whose result it could not confirm.
