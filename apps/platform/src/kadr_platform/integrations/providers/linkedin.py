from typing import Any
from urllib.parse import quote

from kadr_platform.integrations.base import (
    TEXT,
    Action,
    Driver,
    Field,
    Link,
    OAuth,
    Provider,
    ProviderError,
    need,
    obj,
)

VERSION = "202610"
COMMENTARY_LIMIT = 3000
MEMBER = ("openid", "profile", "email", "w_member_social")
PAGE = ("w_organization_social", "r_organization_social")


def _headers(link: Link) -> dict[str, str]:
    return {
        "X-Restli-Protocol-Version": "2.0.0",
        "Linkedin-Version": str(link.config.get("api_version") or VERSION),
    }


async def profile(link: Link) -> dict[str, Any]:
    body = (await link.bearer("GET", f"{link.base()}/v2/userinfo")).json()
    return {
        "id": str(body.get("sub") or ""),
        "name": str(body.get("name") or ""),
        "given_name": str(body.get("given_name") or ""),
        "family_name": str(body.get("family_name") or ""),
        "email": str(body.get("email") or ""),
        "email_verified": bool(body.get("email_verified")),
        "picture": str(body.get("picture") or ""),
        "locale": body.get("locale"),
        "profile_url": "",
    }


async def health(link: Link) -> dict[str, Any]:
    me = await profile(link)
    link.config["account"] = {"id": me["id"], "name": me["name"], "email": me["email"]}
    return {"account": me["name"] or me["email"]}


async def read_profile(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    return await profile(link)


def _author(link: Link, args: dict[str, Any]) -> str:
    organization = str(args.get("organization_id") or link.config.get("organization_id") or "")
    if organization:
        return f"urn:li:organization:{organization.rsplit(':', 1)[-1]}"
    member = str((link.config.get("account") or {}).get("id") or "")
    if not member:
        raise ProviderError("the LinkedIn account is not known yet; check the connection")
    return f"urn:li:person:{member}"


async def share(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "author": _author(link, args),
        "commentary": need(args, "text")[:COMMENTARY_LIMIT],
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if args.get("url"):
        body["content"] = {
            "article": {
                "source": str(args["url"]),
                "title": str(args.get("title") or args["text"])[:200],
                "description": str(args.get("description") or "")[:500],
            }
        }
    response = await link.bearer(
        "POST", f"{link.base()}/rest/posts", json=body, headers=_headers(link), ok=(201,)
    )
    urn = response.headers.get("x-restli-id") or ""
    if not urn:
        raise ProviderError("linkedin accepted the post but named no id", permanent=False)
    return {
        "post_id": urn,
        "url": f"https://www.linkedin.com/feed/update/{urn}/",
        "author": body["author"],
    }


async def remove_post(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    urn = need(args, "post_id")
    await link.bearer(
        "DELETE",
        f"{link.base()}/rest/posts/{quote(urn, safe='')}",
        headers={**_headers(link), "X-RestLi-Method": "DELETE"},
        ok=(204,),
    )
    return {"removed": True, "post_id": urn}


LINKEDIN = Driver(
    provider=Provider(
        id="linkedin",
        name="LinkedIn",
        name_fa="لینکدین",
        category="social",
        auth="oauth2",
        summary="Share a job as a post from a person or a company page, and read the "
        "signed-in member's name, email and photo.",
        fields=(
            Field("client_id", "Client ID"),
            Field("client_secret", "Client secret", secret=True),
            Field(
                "organization_id",
                "Company page id",
                required=False,
                help="The number in the page's admin URL. Leave empty to post as the person.",
            ),
        ),
        actions=(
            Action("profile", "read", "The connected member's name, email and photo.", obj({})),
            Action(
                "share",
                "outward",
                "Publish a post on LinkedIn: text, and optionally a link shown as an article "
                "with a title and a description.",
                obj(
                    {
                        "text": TEXT,
                        "url": TEXT,
                        "title": TEXT,
                        "description": TEXT,
                        "organization_id": TEXT,
                    },
                    ("text",),
                ),
            ),
            Action(
                "remove_post",
                "outward",
                "Take down a post this connection published.",
                obj({"post_id": TEXT}, ("post_id",)),
            ),
        ),
        oauth=OAuth(
            authorize_at="https://www.linkedin.com/oauth/v2/authorization",
            exchange_at="https://www.linkedin.com/oauth/v2/accessToken",
            scopes=MEMBER,
            pkce=False,
            sign_in_scopes=("openid", "profile", "email"),
            scopes_for={"organization_id": PAGE},
        ),
        bases={"api": "https://api.linkedin.com"},
        needs_partner=(
            "Posting as a company page needs the Community Management API on the LinkedIn app "
            f"(scopes {' and '.join(PAGE)}) and a page role for the person who connects. "
            "Posting as a person and reading the profile need only the self-serve products "
            "Share on LinkedIn and Sign In with LinkedIn using OpenID Connect. LinkedIn's own "
            "Apply with LinkedIn and job posting APIs are for approved partners."
        ),
        docs="https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api",
        profile_import=True,
        personal=True,
    ),
    health=health,
    actions={"profile": read_profile, "share": share, "remove_post": remove_post},
    profile=profile,
)

DRIVERS = (LINKEDIN,)
