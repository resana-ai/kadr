import time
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

SKEW = 60


async def _zoom_token(link: Link) -> str:
    token = str(link.secrets.get("access_token") or "")
    if token and float(link.secrets.get("expires_at") or 0) - SKEW > time.time():
        return token
    response = await link.request(
        "POST",
        f"{link.base('auth')}/oauth/token",
        params={
            "grant_type": "account_credentials",
            "account_id": str(link.config.get("account_id") or ""),
        },
        auth=(
            str(link.config.get("client_id") or ""),
            str(link.secrets.get("client_secret") or ""),
        ),
    )
    body = response.json()
    link.secrets["access_token"] = str(body.get("access_token") or "")
    link.secrets["expires_at"] = time.time() + float(body.get("expires_in") or 3600)
    await link.saved()
    return str(link.secrets["access_token"])


async def _zoom(link: Link, method: str, path: str, **kwargs: Any) -> Any:
    await _zoom_token(link)
    response = await link.bearer(method, f"{link.base()}{path}", **kwargs)
    return response.json() if response.content else {}


async def zoom_health(link: Link) -> dict[str, Any]:
    me = await _zoom(link, "GET", "/users/me")
    link.config["account"] = {"id": str(me.get("id") or ""), "email": str(me.get("email") or "")}
    return {"account": str(me.get("email") or me.get("id") or "")}


async def zoom_create(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "topic": need(args, "topic")[:200],
        "type": 2,
        "start_time": need(args, "start"),
        "duration": int(args.get("duration_minutes") or 45),
        "timezone": str(args.get("time_zone") or "UTC"),
        "agenda": str(args.get("agenda") or "")[:2000],
        "settings": {"waiting_room": True, "join_before_host": False},
    }
    made = await _zoom(link, "POST", "/users/me/meetings", json=body, ok=(201,))
    return {
        "meeting_id": str(made.get("id") or ""),
        "join_url": str(made.get("join_url") or ""),
        "host_url": str(made.get("start_url") or ""),
        "password": str(made.get("password") or "") or None,
    }


async def zoom_delete(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    await _zoom(link, "DELETE", f"/meetings/{need(args, 'meeting_id')}", ok=(204,))
    return {"cancelled": True}


ZOOM = Driver(
    provider=Provider(
        id="zoom",
        name="Zoom",
        name_fa="زوم",
        category="meetings",
        auth="api_key",
        summary="A Zoom meeting link for an interview, made by the company's own Zoom account.",
        fields=(
            Field("account_id", "Account ID"),
            Field("client_id", "Client ID"),
            Field("client_secret", "Client secret", secret=True),
        ),
        actions=(
            Action(
                "create_meeting",
                "outward",
                "Schedule a Zoom meeting and return the link to join it.",
                obj(
                    {
                        "topic": TEXT,
                        "start": TEXT,
                        "duration_minutes": {"type": "integer"},
                        "time_zone": TEXT,
                        "agenda": TEXT,
                    },
                    ("topic", "start"),
                ),
            ),
            Action(
                "delete_meeting",
                "outward",
                "Cancel a Zoom meeting.",
                obj({"meeting_id": TEXT}, ("meeting_id",)),
            ),
        ),
        bases={"api": "https://api.zoom.us/v2", "auth": "https://zoom.us"},
        needs_partner=(
            "A Server-to-Server OAuth app in the company's Zoom account with the scopes "
            "meeting:write:meeting:admin and user:read:user:admin."
        ),
        docs="https://developers.zoom.us/docs/api/meetings/",
    ),
    health=zoom_health,
    actions={"create_meeting": zoom_create, "delete_meeting": zoom_delete},
)


async def _skyroom(link: Link, action: str, params: dict[str, Any]) -> Any:
    url = f"{link.base()}/{link.secrets.get('api_key') or ''}"
    body = (await link.request("POST", url, json={"action": action, "params": params})).json()
    if not isinstance(body, dict) or not body.get("ok"):
        raise ProviderError(
            f"skyroom: {str((body or {}).get('error_message') or 'not ok')[:200]}", code="rejected"
        )
    return body.get("result")


async def skyroom_health(link: Link) -> dict[str, Any]:
    rooms = await _skyroom(link, "getRooms", {})
    return {"account": f"{len(rooms) if isinstance(rooms, list) else 0} rooms"}


async def skyroom_room(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    room = await _skyroom(
        link,
        "createRoom",
        {
            "name": need(args, "name")[:64],
            "title": str(args.get("title") or args["name"])[:128],
            "guest_login": False,
            "op_login_first": True,
            "max_users": int(args.get("max_users") or 10),
        },
    )
    return {"room_id": str(room)}


async def skyroom_login(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    url = await _skyroom(
        link,
        "createLoginUrl",
        {
            "room_id": int(need(args, "room_id")),
            "user_id": need(args, "user_id")[:64],
            "nickname": need(args, "nickname")[:64],
            "access": 3 if args.get("host") else 1,
            "concurrent": 1,
            "language": "fa" if args.get("locale") == "fa" else "en",
            "ttl": int(args.get("ttl_seconds") or 7200),
        },
    )
    return {"url": str(url)}


SKYROOM = Driver(
    provider=Provider(
        id="skyroom",
        name="Skyroom",
        name_fa="اسکای‌روم",
        category="meetings",
        auth="api_key",
        summary="An online room for an interview on Skyroom, with a personal entry link for "
        "each person.",
        fields=(Field("api_key", "API key", secret=True),),
        actions=(
            Action(
                "create_room",
                "outward",
                "Make a Skyroom room for a meeting.",
                obj({"name": TEXT, "title": TEXT, "max_users": {"type": "integer"}}, ("name",)),
            ),
            Action(
                "login_url",
                "write",
                "A personal link that lets one person into a room for a limited time.",
                obj(
                    {
                        "room_id": TEXT,
                        "user_id": TEXT,
                        "nickname": TEXT,
                        "host": {"type": "boolean"},
                        "ttl_seconds": {"type": "integer"},
                        "locale": TEXT,
                    },
                    ("room_id", "user_id", "nickname"),
                ),
            ),
        ),
        bases={"api": "https://www.skyroom.online/skyroom/api"},
        needs_partner="A Skyroom plan that includes the web service, and its API key.",
        docs="https://data.skyroom.online/help/webservice.pdf",
    ),
    health=skyroom_health,
    actions={"create_room": skyroom_room, "login_url": skyroom_login},
)

DRIVERS = (ZOOM, SKYROOM)
