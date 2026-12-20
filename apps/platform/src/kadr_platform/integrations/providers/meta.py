import asyncio
import hashlib
import hmac
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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

CAPTION_LIMIT = 2200
TAG_LIMIT = 30
POLL = [0.0, 1.0, 3.0, 6.0]
TAG = re.compile(r"[^\w؀-ۿ]+")
SIGNATURE = "x-hub-signature-256"
WORDS = {"type": "array", "items": TEXT, "maxItems": 30}


def hashtags(words: Any) -> list[str]:
    seen: list[str] = []
    for word in words if isinstance(words, list) else []:
        tag = TAG.sub("_", str(word)).strip("_")
        if tag and tag.lower() not in (s.lower() for s in seen):
            seen.append(tag)
    return [f"#{tag}" for tag in seen[:TAG_LIMIT]]


def caption_for(args: dict[str, Any]) -> str:
    persian = args.get("locale") == "fa"
    title = need(args, "title")
    company = str(args.get("company") or "").strip()
    lines = [
        (f"{company} استخدام می‌کند: {title}" if persian else f"{company} is hiring: {title}")
        if company
        else (f"فرصت شغلی: {title}" if persian else f"We are hiring: {title}")
    ]
    facts = [
        str(args.get(key)).strip() for key in ("location", "work_mode", "salary") if args.get(key)
    ]
    if facts:
        lines.append(" · ".join(facts))
    if args.get("summary"):
        lines.append(str(args["summary"]).strip())
    lines.append(
        "برای ارسال درخواست، لینک داخل بیو را باز کنید."
        if persian
        else "To apply, open the link in our bio."
    )
    tags = hashtags(args.get("tags"))
    text = "\n\n".join(lines)
    if tags:
        text = f"{text[: CAPTION_LIMIT - len(' '.join(tags)) - 2]}\n\n{' '.join(tags)}"
    return text[:CAPTION_LIMIT]


def tracked(url: str, *, source: str, medium: str, campaign: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ProviderError("url must be an absolute http(s) address", code="bad_request")
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.startswith("utm_")
    ]
    kept += [("utm_source", source), ("utm_medium", medium)]
    if campaign:
        kept.append(("utm_campaign", campaign))
    return urlunsplit(parts._replace(query=urlencode(kept)))


def _account(link: Link) -> str:
    return str(link.config.get("ig_user_id") or "")


async def instagram_health(link: Link) -> dict[str, Any]:
    body = (
        await link.bearer("GET", f"{link.base()}/{_account(link)}", params={"fields": "username"})
    ).json()
    link.config["username"] = str(body.get("username") or "")
    return {"account": link.config["username"]}


async def publish(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    image = need(args, "image_url")
    if not image.lower().startswith("https://"):
        raise ProviderError(
            "image_url must be a public https address of a JPEG", code="bad_request"
        )
    made = (
        await link.bearer(
            "POST",
            f"{link.base()}/{_account(link)}/media",
            json={"image_url": image, "caption": str(args.get("caption") or "")[:CAPTION_LIMIT]},
        )
    ).json()
    container = str(made.get("id") or "")
    if not container:
        raise ProviderError("instagram made no container", permanent=False)
    status = ""
    for wait in POLL:
        await asyncio.sleep(wait)
        status = str(
            (
                await link.bearer(
                    "GET", f"{link.base()}/{container}", params={"fields": "status_code"}
                )
            )
            .json()
            .get("status_code")
            or ""
        )
        if status != "IN_PROGRESS":
            break
    if status != "FINISHED":
        raise ProviderError(
            f"instagram did not accept the picture ({status or 'no status'})",
            code="rejected" if status in ("ERROR", "EXPIRED") else "not_ready",
            permanent=status in ("ERROR", "EXPIRED"),
        )
    media = str(
        (
            await link.bearer(
                "POST",
                f"{link.base()}/{_account(link)}/media_publish",
                json={"creation_id": container},
            )
        )
        .json()
        .get("id")
        or ""
    )
    shown = (
        await link.bearer("GET", f"{link.base()}/{media}", params={"fields": "permalink"})
    ).json()
    return {"media_id": media, "permalink": str(shown.get("permalink") or "") or None}


async def write_caption(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    return {"caption": caption_for(args)}


async def bio_link(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    url = tracked(
        need(args, "url"),
        source="instagram",
        medium="bio",
        campaign=str(args.get("campaign") or ""),
    )
    return {"url": url}


async def publishing_limit(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    body = (
        await link.bearer(
            "GET",
            f"{link.base()}/{_account(link)}/content_publishing_limit",
            params={"fields": "quota_usage,config"},
        )
    ).json()
    entry: dict[str, Any] = next(iter(body.get("data") or []), {})
    return {
        "used": int(entry.get("quota_usage") or 0),
        "limit": int((entry.get("config") or {}).get("quota_total") or 0),
    }


INSTAGRAM = Driver(
    provider=Provider(
        id="instagram",
        name="Instagram",
        name_fa="اینستاگرام",
        category="social",
        auth="api_key",
        summary="Publish a job ad as a picture post on a professional account, with a caption "
        "and a tracked link for the bio.",
        fields=(
            Field("access_token", "Access token", secret=True, help="A long-lived token."),
            Field("ig_user_id", "Instagram account id", help="The professional account's id."),
        ),
        actions=(
            Action(
                "publish",
                "outward",
                "Publish one JPEG picture with a caption on the Instagram account.",
                obj({"image_url": TEXT, "caption": TEXT}, ("image_url",)),
            ),
            Action(
                "caption",
                "read",
                "Write the caption of a job ad from its facts, with hashtags.",
                obj(
                    {
                        "title": TEXT,
                        "company": TEXT,
                        "location": TEXT,
                        "work_mode": TEXT,
                        "salary": TEXT,
                        "summary": TEXT,
                        "tags": WORDS,
                        "locale": TEXT,
                    },
                    ("title",),
                ),
            ),
            Action(
                "bio_link",
                "read",
                "The link to put in the bio, marked so that visits from Instagram are counted.",
                obj({"url": TEXT, "campaign": TEXT}, ("url",)),
            ),
            Action("publishing_limit", "read", "How many posts are left in 24 hours.", obj({})),
        ),
        bases={"api": "https://graph.instagram.com/v27.0"},
        needs_partner=(
            "A Meta app with instagram_business_basic and instagram_business_content_publish "
            "(Standard or Advanced Access after app review) and a professional Instagram "
            "account. With Facebook Login, point the API base at graph.facebook.com."
        ),
        docs="https://developers.facebook.com/docs/instagram-platform/content-publishing/",
    ),
    health=instagram_health,
    actions={
        "publish": publish,
        "caption": write_caption,
        "bio_link": bio_link,
        "publishing_limit": publishing_limit,
    },
)


def _phone(link: Link) -> str:
    return str(link.config.get("phone_number_id") or "")


async def whatsapp_health(link: Link) -> dict[str, Any]:
    body = (
        await link.bearer(
            "GET",
            f"{link.base()}/{_phone(link)}",
            params={"fields": "display_phone_number,verified_name"},
        )
    ).json()
    link.config["display_phone_number"] = str(body.get("display_phone_number") or "")
    return {"account": str(body.get("verified_name") or link.config["display_phone_number"])}


async def _message(link: Link, payload: dict[str, Any]) -> dict[str, Any]:
    body = (
        await link.bearer(
            "POST",
            f"{link.base()}/{_phone(link)}/messages",
            json={"messaging_product": "whatsapp", **payload},
        )
    ).json()
    sent: dict[str, Any] = next(iter(body.get("messages") or []), {})
    return {"message_id": str(sent.get("id") or ""), "to": payload["to"]}


async def send_template(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    template: dict[str, Any] = {
        "name": need(args, "template"),
        "language": {"code": str(args.get("language") or "en")},
    }
    values = [str(value) for value in args.get("parameters") or []]
    if values:
        template["components"] = [
            {"type": "body", "parameters": [{"type": "text", "text": value} for value in values]}
        ]
    return await _message(
        link, {"to": need(args, "to").lstrip("+"), "type": "template", "template": template}
    )


async def send_text(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    return await _message(
        link,
        {
            "to": need(args, "to").lstrip("+"),
            "type": "text",
            "text": {"body": need(args, "text")[:4096]},
        },
    )


def signed(link: Link, headers: Mapping[str, str], body: bytes) -> bool:
    secret = str(link.secrets.get("app_secret") or "")
    given = headers.get(SIGNATURE) or ""
    if not secret or not given.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(given[7:], expected)


def challenge(link: Link, query: Mapping[str, str]) -> str | None:
    if query.get("hub.mode") != "subscribe":
        return None
    token = str(link.secrets.get("verify_token") or "")
    if not token or not hmac.compare_digest(query.get("hub.verify_token") or "", token):
        return None
    return query.get("hub.challenge")


def whatsapp_events(link: Link, payload: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for entry in payload.get("entry") or [] if isinstance(payload, dict) else []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            names = {
                str(c.get("wa_id")): str((c.get("profile") or {}).get("name") or "")
                for c in value.get("contacts") or []
            }
            for message in value.get("messages") or []:
                sender = str(message.get("from") or "")
                button = message.get("button") or (message.get("interactive") or {}).get(
                    "button_reply"
                )
                if isinstance(button, dict):
                    found.append(
                        {
                            "kind": "tap",
                            "chat_id": sender,
                            "from_id": sender,
                            "from_name": names.get(sender, ""),
                            "payload": str(button.get("payload") or button.get("id") or ""),
                            "message_id": str(message.get("id") or ""),
                        }
                    )
                    continue
                found.append(
                    {
                        "kind": "message",
                        "chat_id": sender,
                        "from_id": sender,
                        "from_name": names.get(sender, ""),
                        "text": str((message.get("text") or {}).get("body") or "")[:4096],
                        "message_id": str(message.get("id") or ""),
                    }
                )
    return found


WHATSAPP = Driver(
    provider=Provider(
        id="whatsapp",
        name="WhatsApp Business",
        name_fa="واتس‌اپ بیزینس",
        category="messenger",
        auth="api_key",
        summary="Approved template messages to candidates through the WhatsApp Cloud API, and "
        "their replies.",
        fields=(
            Field("access_token", "Access token", secret=True, help="A system user token."),
            Field("phone_number_id", "Phone number id"),
            Field(
                "app_secret",
                "App secret",
                secret=True,
                required=False,
                help="Needed to accept replies; it signs what Meta sends.",
            ),
        ),
        actions=(
            Action(
                "send_template",
                "outward",
                "Send an approved template message to a phone number in international form.",
                obj(
                    {
                        "to": TEXT,
                        "template": TEXT,
                        "language": TEXT,
                        "parameters": {"type": "array", "items": TEXT, "maxItems": 10},
                    },
                    ("to", "template"),
                ),
            ),
            Action(
                "send_text",
                "outward",
                "Answer a person who wrote in the last 24 hours with a plain message.",
                obj({"to": TEXT, "text": TEXT}, ("to", "text")),
            ),
        ),
        bases={"api": "https://graph.facebook.com/v21.0"},
        needs_partner=(
            "A verified Meta business, a WhatsApp Business account with a registered phone "
            "number, and message templates approved by Meta."
        ),
        docs="https://developers.facebook.com/docs/whatsapp/cloud-api",
        webhooks=True,
        chat_is_personal=True,
    ),
    health=whatsapp_health,
    actions={"send_template": send_template, "send_text": send_text},
    verify=signed,
    events=whatsapp_events,
    challenge=challenge,
)

DRIVERS = (INSTAGRAM, WHATSAPP)
