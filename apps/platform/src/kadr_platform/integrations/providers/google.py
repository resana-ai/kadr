import base64
import hashlib
from email.message import EmailMessage
from typing import Any
from urllib.parse import quote

from kadr_common.ids import new_id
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

CALENDAR = "https://www.googleapis.com/auth/calendar.events"
FREE_BUSY = "https://www.googleapis.com/auth/calendar.freebusy"
MAIL = "https://www.googleapis.com/auth/gmail.send"
SIGN_IN = ("openid", "email", "profile")
EMAILS = {"type": "array", "items": TEXT, "maxItems": 50}


async def profile(link: Link) -> dict[str, Any]:
    body = (await link.bearer("GET", link.base("userinfo"))).json()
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
    return {"account": me["email"] or me["name"]}


async def read_profile(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    return await profile(link)


def _calendar(link: Link, args: dict[str, Any]) -> str:
    return quote(str(args.get("calendar_id") or link.config.get("calendar_id") or "primary"))


def event_id_for(request_id: str) -> str:
    return hashlib.sha256(request_id.encode()).hexdigest()[:40]


async def free_busy(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    calendars = [str(c) for c in args.get("calendars") or []] or ["primary"]
    body = {
        "timeMin": need(args, "start"),
        "timeMax": need(args, "end"),
        "timeZone": str(args.get("time_zone") or "UTC"),
        "items": [{"id": calendar} for calendar in calendars],
    }
    found = (await link.bearer("POST", f"{link.base('calendar')}/freeBusy", json=body)).json()
    return {
        "calendars": {
            name: {
                "busy": [
                    {"start": str(slot.get("start")), "end": str(slot.get("end"))}
                    for slot in (entry or {}).get("busy") or []
                ],
                "errors": [str(e.get("reason")) for e in (entry or {}).get("errors") or []],
            }
            for name, entry in (found.get("calendars") or {}).items()
        }
    }


async def create_event(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    zone = str(args.get("time_zone") or "UTC")
    body: dict[str, Any] = {
        "summary": need(args, "summary")[:300],
        "description": str(args.get("description") or "")[:8000],
        "start": {"dateTime": need(args, "start"), "timeZone": zone},
        "end": {"dateTime": need(args, "end"), "timeZone": zone},
        "attendees": [{"email": str(email)} for email in args.get("attendees") or []],
    }
    if args.get("location"):
        body["location"] = str(args["location"])[:500]
    params = {"sendUpdates": "all"}
    request = str(args.get("request_id") or "").strip()
    if request:
        body["id"] = event_id_for(request)
    if args.get("meet", True):
        body["conferenceData"] = {
            "createRequest": {
                "requestId": request or new_id("cal"),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }
        params["conferenceDataVersion"] = "1"
    events = f"{link.base('calendar')}/calendars/{_calendar(link, args)}/events"
    answer = await link.bearer("POST", events, json=body, params=params, ok=(200, 409))
    if answer.status_code == 409:
        if not request:
            raise ProviderError("google: the event already exists", code="rejected", status=409)
        answer = await link.bearer("GET", f"{events}/{body['id']}")
    made = answer.json()
    entry = next(
        (
            point.get("uri")
            for point in (made.get("conferenceData") or {}).get("entryPoints") or []
            if point.get("entryPointType") == "video"
        ),
        None,
    )
    return {
        "event_id": str(made.get("id") or ""),
        "html_link": str(made.get("htmlLink") or ""),
        "meet_link": str(made.get("hangoutLink") or entry or "") or None,
        "status": str(made.get("status") or "confirmed"),
    }


async def cancel_event(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    request = str(args.get("request_id") or "").strip()
    event = quote(event_id_for(request) if request else need(args, "event_id"))
    await link.bearer(
        "DELETE",
        f"{link.base('calendar')}/calendars/{_calendar(link, args)}/events/{event}",
        params={"sendUpdates": "all"},
        ok=(200, 204, 410),
    )
    return {"cancelled": True}


async def send_mail(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    message = EmailMessage()
    message["To"] = need(args, "to")
    message["Subject"] = need(args, "subject")
    if args.get("reply_to"):
        message["Reply-To"] = str(args["reply_to"])
    sender = str((link.config.get("account") or {}).get("email") or "")
    if sender:
        message["From"] = sender
    message.set_content(need(args, "text"))
    if args.get("html"):
        message.add_alternative(str(args["html"]), subtype="html")
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    sent = (
        await link.bearer("POST", f"{link.base('gmail')}/users/me/messages/send", json={"raw": raw})
    ).json()
    if not sent.get("id"):
        raise ProviderError("google accepted the mail but named no id", permanent=False)
    return {"message_id": str(sent["id"]), "thread_id": str(sent.get("threadId") or "")}


GOOGLE = Driver(
    provider=Provider(
        id="google",
        name="Google",
        name_fa="گوگل",
        category="calendar",
        auth="oauth2",
        summary="Calendar free/busy, events with a Meet link, and mail sent from the connected "
        "Gmail address.",
        fields=(
            Field("client_id", "Client ID"),
            Field("client_secret", "Client secret", secret=True),
        ),
        actions=(
            Action("profile", "read", "The connected Google account.", obj({})),
            Action(
                "free_busy",
                "read",
                "When the given calendars are busy between two moments (RFC 3339).",
                obj(
                    {"start": TEXT, "end": TEXT, "calendars": EMAILS, "time_zone": TEXT},
                    ("start", "end"),
                ),
            ),
            Action(
                "create_event",
                "outward",
                "Put an event in the calendar, invite the attendees by email and, unless meet "
                "is false, attach a Google Meet link. The same request_id never makes a "
                "second event.",
                obj(
                    {
                        "summary": TEXT,
                        "description": TEXT,
                        "start": TEXT,
                        "end": TEXT,
                        "time_zone": TEXT,
                        "attendees": EMAILS,
                        "location": TEXT,
                        "meet": {"type": "boolean"},
                        "calendar_id": TEXT,
                        "request_id": TEXT,
                    },
                    ("summary", "start", "end"),
                ),
            ),
            Action(
                "cancel_event",
                "outward",
                "Cancel an event and tell its attendees; name it by event_id or by the "
                "request_id it was made with.",
                obj({"event_id": TEXT, "request_id": TEXT, "calendar_id": TEXT}),
            ),
            Action(
                "send_mail",
                "outward",
                "Send an email from the connected Gmail address.",
                obj(
                    {"to": TEXT, "subject": TEXT, "text": TEXT, "html": TEXT, "reply_to": TEXT},
                    ("to", "subject", "text"),
                ),
            ),
        ),
        oauth=OAuth(
            authorize_at="https://accounts.google.com/o/oauth2/v2/auth",
            exchange_at="https://oauth2.googleapis.com/token",
            scopes=(*SIGN_IN, CALENDAR, FREE_BUSY, MAIL),
            extra={"access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"},
            sign_in_scopes=SIGN_IN,
        ),
        bases={
            "calendar": "https://www.googleapis.com/calendar/v3",
            "gmail": "https://gmail.googleapis.com/gmail/v1",
            "userinfo": "https://openidconnect.googleapis.com/v1/userinfo",
        },
        needs_partner=(
            "The calendar and Gmail scopes are sensitive or restricted: outside a test project "
            "Google asks for app verification before other people can grant them."
        ),
        docs="https://developers.google.com/workspace/calendar/api/v3/reference",
        profile_import=True,
        personal=True,
    ),
    health=health,
    actions={
        "profile": read_profile,
        "free_busy": free_busy,
        "create_event": create_event,
        "cancel_event": cancel_event,
        "send_mail": send_mail,
    },
    profile=profile,
)

DRIVERS = (GOOGLE,)
