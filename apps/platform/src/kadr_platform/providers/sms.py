from typing import Protocol

import httpx

from kadr_platform.settings import Settings


class SmsError(Exception):
    def __init__(self, message: str, *, permanent: bool) -> None:
        super().__init__(message)
        self.permanent = permanent


class SmsSender(Protocol):
    name: str

    async def send(self, to: str, text: str) -> str: ...

    async def send_code(self, to: str, code: str) -> str: ...


def _local(phone: str) -> str:
    digits = phone.removeprefix("+")
    return "0" + digits[2:] if digits.startswith("98") else digits


class KavenegarSender:
    name = "kavenegar"

    def __init__(
        self, http: httpx.AsyncClient, api_key: str, sender: str | None, template: str | None
    ) -> None:
        self._http = http
        self._base = f"https://api.kavenegar.com/v1/{api_key}"
        self._sender = sender
        self._template = template

    async def _call(self, path: str, data: dict[str, str]) -> str:
        try:
            res = await self._http.post(f"{self._base}/{path}", data=data, timeout=15)
        except httpx.HTTPError as exc:
            raise SmsError(str(exc), permanent=False) from exc
        body = (
            res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
        )
        status = int(body.get("return", {}).get("status", res.status_code))
        if status != 200:
            message = str(body.get("return", {}).get("message", res.text[:200]))
            raise SmsError(message, permanent=status in (400, 411, 412, 414, 417, 418, 424))
        entries = body.get("entries") or [{}]
        return str(entries[0].get("messageid", ""))

    async def send(self, to: str, text: str) -> str:
        data = {"receptor": _local(to), "message": text}
        if self._sender:
            data["sender"] = self._sender
        return await self._call("sms/send.json", data)

    async def send_code(self, to: str, code: str) -> str:
        if self._template:
            return await self._call(
                "verify/lookup.json",
                {"receptor": _local(to), "token": code, "template": self._template},
            )
        return await self.send(to, code)


class SmsIrSender:
    name = "smsir"

    def __init__(
        self, http: httpx.AsyncClient, api_key: str, sender: str | None, template: str | None
    ) -> None:
        self._http = http
        self._headers = {"x-api-key": api_key, "Accept": "application/json"}
        self._sender = sender
        self._template = template

    async def _post(self, path: str, payload: dict[str, object]) -> str:
        try:
            res = await self._http.post(
                f"https://api.sms.ir/v1/{path}", json=payload, headers=self._headers, timeout=15
            )
        except httpx.HTTPError as exc:
            raise SmsError(str(exc), permanent=False) from exc
        body = res.json() if res.content else {}
        if res.status_code != 200 or int(body.get("status", 0)) != 1:
            raise SmsError(
                str(body.get("message", res.text[:200])),
                permanent=res.status_code in (400, 401, 403),
            )
        data = body.get("data") or {}
        return str(data.get("messageId") or data.get("packId") or "")

    async def send(self, to: str, text: str) -> str:
        return await self._post(
            "send/bulk",
            {"lineNumber": self._sender, "messageText": text, "mobiles": [_local(to)]},
        )

    async def send_code(self, to: str, code: str) -> str:
        if self._template:
            return await self._post(
                "send/verify",
                {
                    "mobile": _local(to),
                    "templateId": int(self._template),
                    "parameters": [{"name": "CODE", "value": code}],
                },
            )
        return await self.send(to, code)


def build_sms(settings: Settings, http: httpx.AsyncClient) -> SmsSender | None:
    if not settings.sms_provider or not settings.sms_api_key:
        return None
    key = settings.sms_api_key.get_secret_value()
    if settings.sms_provider == "kavenegar":
        return KavenegarSender(http, key, settings.sms_sender, settings.sms_template)
    return SmsIrSender(http, key, settings.sms_sender, settings.sms_template)
