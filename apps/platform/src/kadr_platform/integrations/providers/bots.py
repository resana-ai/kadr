import hmac
import re
from collections.abc import Mapping
from typing import Any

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

START_PAYLOAD = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CALLBACK_BYTES = 64
TEXT_LIMIT = 4096
GUARD_HEADER = "x-telegram-bot-api-secret-token"
BUTTONS = {
    "type": "array",
    "maxItems": 8,
    "items": obj({"text": TEXT, "url": TEXT, "data": TEXT}, ("text",)),
}
SEND = Action(
    "send_message",
    "outward",
    "Send a message from the company's bot to a chat, a channel or a person who started the "
    "bot; without chat_id it goes to the connection's own channel. Buttons open a link (url) "
    "or come back to Resana as a tap (data). reply_to is the id of an earlier message in "
    "the same chat to answer under.",
    obj({"chat_id": TEXT, "text": TEXT, "buttons": BUTTONS, "reply_to": TEXT}, ("text",)),
)
DEEP_LINK = Action(
    "deep_link",
    "read",
    "Make a link that opens the bot and hands it a short payload, for a referral or to tie a "
    "chat to a candidate.",
    obj({"payload": TEXT}, ("payload",)),
)
UPDATES_ON = Action(
    "enable_updates",
    "write",
    "Have the messenger deliver the bot's messages and button taps to Resana.",
    obj({}),
)
UPDATES_OFF = Action("disable_updates", "write", "Stop delivering the bot's updates.", obj({}))
ANSWER = Action(
    "answer_callback",
    "write",
    "Acknowledge a button tap, optionally with a short notice.",
    obj({"callback_query_id": TEXT, "text": TEXT}, ("callback_query_id",)),
)
TOKEN = Field("bot_token", "Bot token", secret=True, help="From the messenger's bot builder.")
CHAT = Field(
    "chat_id",
    "Default chat or channel",
    required=False,
    help="An @username or a numeric id; used when a call names no chat.",
)


def _method(link: Link, name: str) -> str:
    return f"{link.base()}/bot{link.secrets.get('bot_token') or ''}/{name}"


async def _call(link: Link, name: str, payload: dict[str, Any]) -> Any:
    response = await link.request("POST", _method(link, name), json=payload)
    body = response.json()
    if not isinstance(body, dict) or not body.get("ok"):
        raise ProviderError(
            f"{link.provider.id}: {str((body or {}).get('description') or 'not ok')[:200]}",
            code="rejected",
        )
    return body.get("result")


def _keyboard(buttons: Any) -> dict[str, Any] | None:
    rows = []
    for button in buttons if isinstance(buttons, list) else []:
        if not isinstance(button, dict) or not button.get("text"):
            continue
        key: dict[str, Any] = {"text": str(button["text"])[:64]}
        if button.get("url"):
            key["url"] = str(button["url"])
        else:
            data = str(button.get("data") or "")
            if not data or len(data.encode()) > CALLBACK_BYTES:
                raise ProviderError(
                    f"button data must be 1 to {CALLBACK_BYTES} bytes", code="bad_request"
                )
            key["callback_data"] = data
        rows.append([key])
    return {"inline_keyboard": rows} if rows else None


async def health(link: Link) -> dict[str, Any]:
    me = await _call(link, "getMe", {})
    link.config["bot_username"] = str(me.get("username") or "")
    link.config["bot_id"] = str(me.get("id") or "")
    return {"account": link.config["bot_username"] or str(me.get("first_name") or "")}


async def send_message(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    chat = str(args.get("chat_id") or link.config.get("chat_id") or "").strip()
    if not chat:
        raise ProviderError("chat_id is required", code="bad_request")
    payload: dict[str, Any] = {"chat_id": chat, "text": need(args, "text")[:TEXT_LIMIT]}
    keyboard = _keyboard(args.get("buttons"))
    if keyboard:
        payload["reply_markup"] = keyboard
    earlier = str(args.get("reply_to") or "").strip()
    if earlier.isdigit() and link.provider.id == "telegram":
        payload["reply_parameters"] = {
            "message_id": int(earlier),
            "allow_sending_without_reply": True,
        }
    elif earlier.isdigit():
        payload["reply_to_message_id"] = int(earlier)
    sent = await _call(link, "sendMessage", payload)
    return {"message_id": str(sent.get("message_id")), "chat_id": chat}


async def deep_link(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    payload = need(args, "payload")
    if not START_PAYLOAD.match(payload):
        raise ProviderError(
            "a start payload is 1 to 64 letters, digits, _ or -", code="bad_request"
        )
    username = str(link.config.get("bot_username") or "")
    if not username:
        raise ProviderError("the bot has no username yet; check the connection", code="not_ready")
    return {"url": f"{link.base('public')}/{username}?start={payload}"}


async def enable_updates(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "url": str(link.config["webhook_url"]),
        "allowed_updates": ["message", "callback_query"],
    }
    if link.provider.id == "telegram":
        payload["secret_token"] = str(link.secrets["webhook_secret"])
    await _call(link, "setWebhook", payload)
    link.config["updates"] = True
    return {"enabled": True, "url": payload["url"]}


async def disable_updates(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    await _call(link, "deleteWebhook", {})
    link.config["updates"] = False
    return {"enabled": False}


async def answer_callback(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {"callback_query_id": need(args, "callback_query_id")}
    if args.get("text"):
        payload["text"] = str(args["text"])[:200]
    await _call(link, "answerCallbackQuery", payload)
    return {"answered": True}


def verify(link: Link, headers: Mapping[str, str], body: bytes) -> bool:
    if link.provider.id != "telegram":
        return True
    given = headers.get(GUARD_HEADER) or ""
    return hmac.compare_digest(given, str(link.secrets.get("webhook_secret") or ""))


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _person(sender: Any) -> dict[str, str]:
    sender = sender if isinstance(sender, dict) else {}
    name = " ".join(
        str(sender.get(key) or "") for key in ("first_name", "last_name") if sender.get(key)
    )
    return {
        "from_id": str(sender.get("id") or ""),
        "from_name": name or str(sender.get("username") or ""),
    }


def events(link: Link, update: Any) -> list[dict[str, Any]]:
    if not isinstance(update, dict):
        return []
    tap = update.get("callback_query")
    if isinstance(tap, dict):
        about = _dict(tap.get("message"))
        return [
            {
                "kind": "tap",
                "chat_id": str((about.get("chat") or {}).get("id") or ""),
                "payload": str(tap.get("data") or ""),
                "callback_query_id": str(tap.get("id") or ""),
                **_person(tap.get("from")),
            }
        ]
    message = update.get("message")
    if not isinstance(message, dict):
        return []
    text = str(message.get("text") or "")
    base = {
        "chat_id": str((message.get("chat") or {}).get("id") or ""),
        "message_id": str(message.get("message_id") or ""),
        **_person(message.get("from")),
    }
    if text.startswith("/start"):
        return [{"kind": "start", "payload": text[6:].strip(), **base}]
    return [{"kind": "message", "text": text[:TEXT_LIMIT], **base}]


def _bot(provider_id: str, name: str, name_fa: str, api: str, public: str) -> Driver:
    return Driver(
        provider=Provider(
            id=provider_id,
            name=name,
            name_fa=name_fa,
            category="messenger",
            auth="bot_token",
            summary=f"A {name} bot: messages to candidates and channels, buttons, deep links.",
            fields=(TOKEN, CHAT),
            actions=(SEND, DEEP_LINK, UPDATES_ON, UPDATES_OFF, ANSWER),
            bases={"api": api, "public": public},
            webhooks=True,
        ),
        health=health,
        actions={
            "send_message": send_message,
            "deep_link": deep_link,
            "enable_updates": enable_updates,
            "disable_updates": disable_updates,
            "answer_callback": answer_callback,
        },
        verify=verify,
        events=events,
    )


TELEGRAM = _bot("telegram", "Telegram", "تلگرام", "https://api.telegram.org", "https://t.me")
BALE = _bot("bale", "Bale", "بله", "https://tapi.bale.ai", "https://ble.ir")


async def rubika_call(link: Link, name: str, payload: dict[str, Any]) -> Any:
    url = f"{link.base()}/{link.secrets.get('bot_token') or ''}/{name}"
    body = (await link.request("POST", url, json=payload)).json()
    if not isinstance(body, dict) or body.get("status") != "OK":
        raise ProviderError(
            f"rubika: {str((body or {}).get('status') or 'not ok')[:200]}", code="rejected"
        )
    return body.get("data") or {}


async def rubika_health(link: Link) -> dict[str, Any]:
    bot = (await rubika_call(link, "getMe", {})).get("bot") or {}
    link.config["bot_username"] = str(bot.get("username") or "")
    return {"account": link.config["bot_username"] or str(bot.get("bot_title") or "")}


async def rubika_send(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    chat = str(args.get("chat_id") or link.config.get("chat_id") or "").strip()
    if not chat:
        raise ProviderError("chat_id is required", code="bad_request")
    payload: dict[str, Any] = {"chat_id": chat, "text": need(args, "text")[:TEXT_LIMIT]}
    rows = [
        {
            "buttons": [
                {
                    "id": str(b.get("data") or b.get("url") or n),
                    "type": "Simple",
                    "button_text": str(b["text"])[:64],
                }
            ]
        }
        for n, b in enumerate(args.get("buttons") or [])
        if isinstance(b, dict) and b.get("text")
    ]
    if rows:
        payload["inline_keypad"] = {"rows": rows}
    sent = await rubika_call(link, "sendMessage", payload)
    return {"message_id": str(sent.get("message_id") or ""), "chat_id": chat}


async def rubika_updates(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    await rubika_call(
        link,
        "updateBotEndpoints",
        {"url": str(link.config["webhook_url"]), "type": "ReceiveUpdate"},
    )
    link.config["updates"] = True
    return {"enabled": True, "url": str(link.config["webhook_url"])}


def rubika_events(link: Link, payload: Any) -> list[dict[str, Any]]:
    update = payload.get("update") if isinstance(payload, dict) else None
    if not isinstance(update, dict) or update.get("type") != "NewMessage":
        return []
    message = _dict(update.get("new_message"))
    text = str(message.get("text") or "")
    base = {
        "chat_id": str(update.get("chat_id") or ""),
        "message_id": str(message.get("message_id") or ""),
        "from_id": str(message.get("sender_id") or ""),
        "from_name": "",
    }
    if text.startswith("/start"):
        return [{"kind": "start", "payload": text[6:].strip(), **base}]
    return [{"kind": "message", "text": text[:TEXT_LIMIT], **base}]


RUBIKA = Driver(
    provider=Provider(
        id="rubika",
        name="Rubika",
        name_fa="روبیکا",
        category="messenger",
        auth="bot_token",
        summary="A Rubika bot for messages to candidates and channels.",
        fields=(TOKEN, CHAT),
        actions=(SEND, UPDATES_ON),
        bases={"api": "https://botapi.rubika.ir/v3"},
        webhooks=True,
    ),
    health=rubika_health,
    actions={"send_message": rubika_send, "enable_updates": rubika_updates},
    events=rubika_events,
)


async def eitaa_call(link: Link, name: str, data: dict[str, str]) -> Any:
    url = f"{link.base()}/{link.secrets.get('bot_token') or ''}/{name}"
    body = (await link.request("POST", url, data=data)).json()
    if not isinstance(body, dict) or not body.get("ok"):
        raise ProviderError(
            f"eitaa: {str((body or {}).get('description') or 'not ok')[:200]}", code="rejected"
        )
    return body.get("result") or {}


async def eitaa_health(link: Link) -> dict[str, Any]:
    me = await eitaa_call(link, "getMe", {})
    link.config["bot_username"] = str(me.get("username") or me.get("first_name") or "")
    return {"account": link.config["bot_username"]}


async def eitaa_send(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    chat = str(args.get("chat_id") or link.config.get("chat_id") or "").strip()
    if not chat:
        raise ProviderError("chat_id is required", code="bad_request")
    text = need(args, "text")
    for button in args.get("buttons") or []:
        if isinstance(button, dict) and button.get("url"):
            text = f"{text}\n\n{button.get('text')}: {button['url']}"
    sent = await eitaa_call(link, "sendMessage", {"chat_id": chat, "text": text[:TEXT_LIMIT]})
    return {"message_id": str(sent.get("message_id") or ""), "chat_id": chat}


EITAA = Driver(
    provider=Provider(
        id="eitaa",
        name="Eitaa",
        name_fa="ایتا",
        category="messenger",
        auth="bot_token",
        summary="An Eitaa channel or group through Eitaayar.",
        fields=(
            Field("bot_token", "Eitaayar token", secret=True),
            Field("chat_id", "Channel or group", help="The @username or id to post in."),
        ),
        actions=(SEND,),
        bases={"api": "https://eitaayar.ir/api"},
    ),
    health=eitaa_health,
    actions={"send_message": eitaa_send},
)

DRIVERS = (TELEGRAM, BALE, RUBIKA, EITAA)
