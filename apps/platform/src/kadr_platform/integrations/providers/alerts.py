from typing import Any
from urllib.parse import urlsplit

from kadr_platform.integrations.base import (
    TEXT,
    Action,
    Driver,
    Field,
    Link,
    Provider,
    ProviderError,
    need,
    obj,
)

ALERT = Action(
    "alert",
    "write",
    "Post a short alert for the recruiting team: a title, a text and optionally a link.",
    obj({"title": TEXT, "text": TEXT, "link": TEXT, "link_label": TEXT}, ("text",)),
)
URL = Field("url", "Incoming webhook URL", secret=True)
SLACK_HOSTS = ("hooks.slack.com",)
TEAMS_HOSTS = (".webhook.office.com", ".logic.azure.com", ".powerplatform.com")


def _target(link: Link, hosts: tuple[str, ...]) -> str:
    url = str(link.secrets.get("url") or "")
    host = (urlsplit(url).hostname or "").lower()
    allowed = (
        *hosts,
        *link.rt.settings.integration_urls.get(f"{link.provider.id}.hosts", "").split(),
    )
    if not any(host == h or (h.startswith(".") and host.endswith(h)) for h in allowed if h):
        raise ProviderError(f"the webhook URL must be on {' or '.join(hosts)}", code="bad_request")
    return url


async def slack_health(link: Link) -> dict[str, Any]:
    response = await link.request("POST", _target(link, SLACK_HOSTS), json={}, ok=(200, 400))
    if response.status_code == 400 and response.text.strip() not in ("no_text", "invalid_payload"):
        raise ProviderError(f"slack: {response.text.strip()[:100]}", code="rejected")
    return {"account": "Slack channel"}


async def slack_alert(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    text = need(args, "text")[:3000]
    blocks: list[dict[str, Any]] = []
    if args.get("title"):
        blocks.append(
            {"type": "header", "text": {"type": "plain_text", "text": str(args["title"])[:150]}}
        )
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
    if args.get("link"):
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": str(args.get("link_label") or "Open")[:75],
                        },
                        "url": str(args["link"]),
                    }
                ],
            }
        )
    await link.request("POST", _target(link, SLACK_HOSTS), json={"text": text, "blocks": blocks})
    return {"delivered": True}


async def teams_health(link: Link) -> dict[str, Any]:
    _target(link, TEAMS_HOSTS)
    return {"account": "Teams channel", "checked": "address only"}


async def teams_alert(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    body: list[dict[str, Any]] = []
    if args.get("title"):
        body.append(
            {
                "type": "TextBlock",
                "text": str(args["title"])[:150],
                "weight": "Bolder",
                "size": "Medium",
            }
        )
    body.append({"type": "TextBlock", "text": need(args, "text")[:3000], "wrap": True})
    card: dict[str, Any] = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "body": body,
    }
    if args.get("link"):
        card["actions"] = [
            {
                "type": "Action.OpenUrl",
                "title": str(args.get("link_label") or "Open")[:75],
                "url": str(args["link"]),
            }
        ]
    message = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }
        ],
    }
    await link.request("POST", _target(link, TEAMS_HOSTS), json=message)
    return {"delivered": True}


SLACK = Driver(
    provider=Provider(
        id="slack",
        name="Slack",
        name_fa="اسلک",
        category="alerts",
        auth="webhook_url",
        summary="Recruiter alerts in a Slack channel through an incoming webhook.",
        fields=(URL,),
        actions=(ALERT,),
        docs="https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks",
    ),
    health=slack_health,
    actions={"alert": slack_alert},
)
TEAMS = Driver(
    provider=Provider(
        id="teams",
        name="Microsoft Teams",
        name_fa="مایکروسافت تیمز",
        category="alerts",
        auth="webhook_url",
        summary="Recruiter alerts in a Teams channel through a workflow webhook.",
        fields=(URL,),
        actions=(ALERT,),
        docs="https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook",
    ),
    health=teams_health,
    actions={"alert": teams_alert},
)

DRIVERS = (SLACK, TEAMS)
