# Integrations hub

Core is the one place where a company connects an outside service. A connection is made once, by
an owner or an admin, and from then on every Resana product, the Copilot and any MCP client can
use it through the same routes and the same rules. No product keeps its own copy of a client or
of a credential.

Everything here is automatic. A job is shared on LinkedIn by the Posts API, a picture goes to
Instagram by content publishing, a messenger is reached by its bot API, an interview becomes a
real calendar event with a meeting link. Where a site has no API at all (most job boards), the
browser overlay acts in the recruiter's own signed-in tab instead; those sites are listed in the
same catalogue, with whether a browser is paired and online, so a page can show both kinds side
by side.

## What a connection is

| Kind | How it is made | Examples |
|---|---|---|
| OAuth 2 | The person is sent to the provider, agrees, and comes back. Core keeps the access and refresh tokens. PKCE is used wherever the provider supports it. | LinkedIn, GitHub, Google |
| Bot token | The token from the messenger's bot builder, checked at once. | Telegram, Bale, Rubika, Eitaa |
| API key | A long-lived key or token and the account it belongs to, checked at once. | Instagram, WhatsApp Business, Zoom, Skyroom |
| Incoming webhook | The address the service gave for one channel. | Slack, Microsoft Teams |

The OAuth application can belong to the deployment (set once in configuration, and then a
company only clicks through the provider's consent page) or to the company (its own client id
and secret, entered with the connection).

LinkedIn, GitHub and Google can also be connected by one person for themselves. A personal
connection is seen and used only by that person, and when both exist the personal one is used
for that person's calls.

A connection is `pending` until the provider's consent page has been answered, `active` once the
provider has confirmed it, `error` when the provider refused a call for lack of permission, and
`expired` when a grant ended and could not be renewed. The health check asks the provider again
at any time. Signing in again repairs an expired connection without making a new one.

## What Core does on every call

- Secrets are sealed with the same envelope as every other connector secret and never leave
  Core. Listing a connection shows the account it belongs to and nothing that could be used to
  act as it.
- Calls go through one sender. It retries on a busy or failing provider with a short back-off,
  waits as long as the provider asks when that is a few seconds, and hands a longer wait back to
  the caller instead of holding the request open.
- An idempotency key on an action makes a repeat return the first answer instead of acting
  twice. Calendar events carry their own request id, so the same interview never becomes two
  events even without the key.
- Each call writes one audit event: who or which agent, for which company, which provider and
  action, and how it ended. The words of a message, a token and an address are never in it.
- A trace span is recorded for each attempt with the provider, the method, the host and the
  status. The address itself is left out on purpose, because bot tokens and webhook secrets live
  in it; automatic HTTP tracing is switched off for these calls for the same reason.
- A connection belongs to one company. Another company gets "not found" for it on every route.

## Messages coming back

Telegram, Bale, Rubika and WhatsApp can deliver what people write to the company's bot or
number. Each connection has its own address that cannot be guessed, and a delivery is accepted
only when it passes the provider's own check: Telegram's secret token, Meta's subscription
handshake and body signature. Bale and Rubika offer no such check, so for them the unguessable
address is the only guard.

An accepted delivery becomes an event that products subscribe to. The event carries ids, the
kind (a start from a deep link, a message, a button tap) and, for starts and taps, the short
token that Resana itself put in the link or on the button. What the person wrote stays in Core
for a day and is read by id by a product that is allowed to.

## Agents

Every action of a connected service is a tool on Core's MCP gateway, named after the provider
and the action. The tools exist only while the connection is active, and they follow the rules
the gateway already has for product tools:

- reading is free, an internal note to the team's own channel is allowed, and anything that
  reaches a person outside the company waits for a person's approval;
- an approval covers exactly the arguments it was given for, once;
- a company can switch a tool off or make even a read ask first;
- a viewer's agent can read and nothing else.

## A candidate's own profile

A careers site can let a candidate bring a name, an email, a photo and, from GitHub, public
repository signals from an account they already have. The candidate agrees at the provider,
Core reads the profile once, hands it to the site through a single-use token that expires in
five minutes, and keeps no token for the candidate's account.

## Providers

| Provider | What Resana does with it | What the partner has to grant first |
|---|---|---|
| LinkedIn | Share a job as a post from a company page or a person; read the signed-in member's name, email and photo. | A LinkedIn app with Sign In with LinkedIn using OpenID Connect and Share on LinkedIn, both self-serve. Posting as a company page needs the Community Management API approved for the app and a page role for the person who connects. LinkedIn's own job posting and Apply with LinkedIn are for approved partners only and are not used. |
| GitHub | Read a person's public profile and what their public repositories show, for sourcing and as evidence. | A GitHub OAuth app. Nothing needs review. |
| Google | Free and busy times, calendar events with a Meet link and invitations, mail sent from the connected address. | A Google OAuth client. The calendar and mail scopes are sensitive, so Google asks for app verification before people outside a test project can grant them. |
| Telegram | Messages and buttons from the company's bot to a channel or a person, deep links, replies and button taps coming back. | A bot from BotFather, added as an administrator to the channel it posts in. |
| Bale | The same as Telegram. | A bot from Bale's bot builder, added to the channel. |
| Rubika | Messages with buttons and replies coming back. | A bot token from Rubika. |
| Eitaa | Messages to a channel or a group. | An Eitaayar token and the bot's membership in the channel. |
| Instagram | A job ad as a picture post with a caption, the count of posts left today, a tracked link for the profile. | A Meta app with the Instagram business basic and content publishing permissions after app review, a professional Instagram account and a long-lived token. |
| WhatsApp Business | Approved template messages, free-form answers within a day of a person writing, replies coming back. | A verified Meta business, a registered number, templates approved by Meta, and the app secret to accept replies. |
| Slack | Alerts for the recruiting team in a channel. | An incoming-webhook address for that channel. |
| Microsoft Teams | Alerts for the recruiting team in a channel. | A workflow webhook address for that channel. |
| Zoom | A meeting link for an interview from the company's own account. | A Server-to-Server OAuth app in the company's Zoom account with meeting write and user read scopes. |
| Skyroom | A room for an interview and a personal entry link for each person. | A Skyroom plan that includes the web service, and its API key. |

## What has been tested, and what has not

Every connector is driven by the test suite against a stand-in server that plays each provider:
the consent round trip and its failure cases, the request each provider would receive (address,
headers, body, signatures), token renewal, rate limits and outages, inbound deliveries, company
isolation, roles, approvals and the audit trail. No test uses the network or a real credential.

None of the connectors has been run against the real service from this repository. Before one
goes live, a deployer needs the grant in the table above and should run that provider's health
check and one real call in a test account. The request shapes for Bale, Rubika, Eitaa, Skyroom,
Zoom, WhatsApp, Slack, Teams and Google follow each provider's public documentation as it was
understood when the connector was written; LinkedIn posts, GitHub sign-in, Instagram publishing
and Telegram's webhook check were read against the current documentation at that time.

## Configuration

`PLATFORM_INTEGRATION_APPS` holds the deployment's own OAuth applications by provider.
`PLATFORM_INTEGRATION_RETURN_ORIGINS` lists extra web origins a person may be sent back to after
consent; Core's own address and every first-party product address are always allowed.
`PLATFORM_INTEGRATION_URLS` replaces a provider's base address and exists for tests and for
regional endpoints. The address to register with each OAuth provider is Core's public address
followed by `/platform/v1/integrations/oauth/callback`.
