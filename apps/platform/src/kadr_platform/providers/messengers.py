from dataclasses import dataclass
from typing import Any

import httpx


class MessengerError(Exception):
    def __init__(self, message: str, *, permanent: bool, code: str = "provider_error") -> None:
        super().__init__(message)
        self.permanent = permanent
        self.code = code


@dataclass(frozen=True, slots=True)
class ChannelInfo:
    chat_id: str
    title: str
    username: str | None
    bot_username: str


@dataclass(frozen=True, slots=True)
class PostResult:
    remote_id: str
    url: str | None


PUBLIC_HOSTS = {"telegram": "https://t.me", "bale": "https://ble.ir", "eitaa": "https://eitaa.com"}


class BotApi:
    def __init__(self, http: httpx.AsyncClient, provider: str, base: str, token: str) -> None:
        self._http = http
        self.provider = provider
        self._base = f"{base.rstrip('/')}/bot{token}"

    async def _call(self, method: str, payload: dict[str, Any]) -> Any:
        try:
            res = await self._http.post(f"{self._base}/{method}", json=payload, timeout=20)
        except httpx.HTTPError as exc:
            raise MessengerError(f"{self.provider} unreachable: {exc}", permanent=False) from exc
        try:
            body = res.json()
        except ValueError as exc:
            raise MessengerError(
                f"{self.provider} returned {res.status_code}", permanent=False
            ) from exc
        if not body.get("ok"):
            description = str(body.get("description") or res.status_code)
            code = int(body.get("error_code") or res.status_code)
            if code == 401:
                raise MessengerError(description, permanent=True, code="invalid_token")
            if code == 403:
                raise MessengerError(description, permanent=True, code="bot_not_allowed")
            if code == 400:
                raise MessengerError(description, permanent=True, code="bad_request")
            raise MessengerError(description, permanent=code < 500 and code != 429)
        return body.get("result")

    async def verify(self, chat: str) -> ChannelInfo:
        me = await self._call("getMe", {})
        info = await self._call("getChat", {"chat_id": chat})
        member = await self._call("getChatMember", {"chat_id": info["id"], "user_id": me["id"]})
        status = str(member.get("status", ""))
        can_post = status == "creator" or (
            status == "administrator" and member.get("can_post_messages", True)
        )
        if not can_post:
            raise MessengerError(
                "the bot must be an administrator that can post in this channel",
                permanent=True,
                code="bot_not_admin",
            )
        return ChannelInfo(
            chat_id=str(info["id"]),
            title=str(info.get("title") or info.get("username") or chat),
            username=info.get("username"),
            bot_username=str(me.get("username") or ""),
        )

    def _url(self, username: str | None, message_id: str) -> str | None:
        if not username:
            return None
        host = PUBLIC_HOSTS[self.provider]
        if self.provider == "telegram":
            return f"{host}/{username}/{message_id}"
        return f"{host}/{username}"

    async def post(
        self, chat_id: str, text: str, *, username: str | None, button: tuple[str, str] | None
    ) -> PostResult:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[:4096],
            "disable_web_page_preview": False,
        }
        if button:
            payload["reply_markup"] = {"inline_keyboard": [[{"text": button[0], "url": button[1]}]]}
        result = await self._call("sendMessage", payload)
        message_id = str(result["message_id"])
        return PostResult(message_id, self._url(username, message_id))

    async def edit(
        self, chat_id: str, remote_id: str, text: str, *, button: tuple[str, str] | None
    ) -> None:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": int(remote_id),
            "text": text[:4096],
        }
        if button:
            payload["reply_markup"] = {"inline_keyboard": [[{"text": button[0], "url": button[1]}]]}
        await self._call("editMessageText", payload)

    async def delete(self, chat_id: str, remote_id: str) -> None:
        await self._call("deleteMessage", {"chat_id": chat_id, "message_id": int(remote_id)})


class EitaaApi:
    provider = "eitaa"

    def __init__(self, http: httpx.AsyncClient, base: str, token: str) -> None:
        self._http = http
        self._base = f"{base.rstrip('/')}/{token}"

    async def _call(self, method: str, data: dict[str, str]) -> Any:
        try:
            res = await self._http.post(f"{self._base}/{method}", data=data, timeout=20)
        except httpx.HTTPError as exc:
            raise MessengerError(f"eitaa unreachable: {exc}", permanent=False) from exc
        try:
            body = res.json()
        except ValueError as exc:
            raise MessengerError(f"eitaa returned {res.status_code}", permanent=False) from exc
        if not body.get("ok"):
            raise MessengerError(
                str(body.get("description") or res.status_code),
                permanent=res.status_code < 500,
                code="invalid_token" if res.status_code == 401 else "provider_error",
            )
        return body.get("result")

    async def verify(self, chat: str) -> ChannelInfo:
        me = await self._call("getMe", {})
        username = chat.removeprefix("@")
        return ChannelInfo(
            chat_id=chat,
            title=username,
            username=username,
            bot_username=str(me.get("username") or me.get("first_name") or ""),
        )

    async def post(
        self, chat_id: str, text: str, *, username: str | None, button: tuple[str, str] | None
    ) -> PostResult:
        body = text if not button else f"{text}\n\n{button[0]}: {button[1]}"
        result = await self._call("sendMessage", {"chat_id": chat_id, "text": body[:4096]})
        message_id = str(result.get("message_id", ""))
        return PostResult(message_id, f"{PUBLIC_HOSTS['eitaa']}/{username}" if username else None)

    async def edit(
        self, chat_id: str, remote_id: str, text: str, *, button: tuple[str, str] | None
    ) -> None:
        raise MessengerError(
            "eitaa does not support editing posts", permanent=True, code="unsupported"
        )

    async def delete(self, chat_id: str, remote_id: str) -> None:
        raise MessengerError(
            "eitaa does not support deleting posts", permanent=True, code="unsupported"
        )
