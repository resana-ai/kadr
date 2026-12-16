import asyncio
import time
import uuid
from datetime import datetime
from typing import Any, Self

import httpx
import structlog
from pydantic import BaseModel, Field

from kadr_common.paths import segment

log = structlog.get_logger(__name__)


class PlatformError(Exception):
    def __init__(self, status: int, detail: str, body: dict[str, Any] | None = None) -> None:
        super().__init__(f"platform error {status}: {detail}")
        self.status = status
        self.detail = detail
        self.body = body or {}


class PlatformUnavailableError(PlatformError):
    pass


def _seg(value: object) -> str:
    found = segment(value)
    if found is None:
        raise PlatformError(404, "not an identifier")
    return found


class Member(BaseModel):
    user_id: str
    name: str
    email: str | None = None
    role: str
    avatar_color: str | None = None


class Invitation(BaseModel):
    invitation_id: str
    name: str
    email: str
    role: str
    status: str = "invited"


class Org(BaseModel):
    id: str
    name: str
    name_en: str | None = None
    slug: str
    plan: str = "free"
    verified: bool = False
    logo_url: str | None = None


class Entitlements(BaseModel):
    plan: str
    limits: dict[str, int | None]
    usage: dict[str, int] = Field(default_factory=dict)
    reserved: dict[str, int] | None = None


class FileRef(BaseModel):
    id: str
    name: str
    content_type: str
    size: int
    sha256: str
    scan_status: str = "pending"


class UploadTicket(BaseModel):
    file_id: str
    upload_url: str
    expires_at: datetime
    part_size: int


class ParsedField(BaseModel):
    value: Any
    confidence: float
    source: str | None = None


class ParsedDocument(BaseModel):
    document_id: str
    status: str
    method: str | None = None
    pages: list[str] = Field(default_factory=list)
    fields: dict[str, ParsedField] = Field(default_factory=dict)
    language: str | None = None


class RenderedDocument(BaseModel):
    document_id: str
    url: str
    sha256: str
    content_type: str = "application/pdf"


class AiResult(BaseModel):
    output: dict[str, Any]
    model_version: str
    prompt_version: str


class MatchScore(BaseModel):
    score: float
    explanation: list[dict[str, Any]] = Field(default_factory=list)


class Otp(BaseModel):
    otp_id: str
    expires_at: datetime
    channel: str


class OtpVerification(BaseModel):
    verified: bool
    step_up_token: str | None = None
    bound_hash: str | None = None


class SentMessage(BaseModel):
    message_id: str
    status: str
    channel: str


class Connection(BaseModel):
    id: str
    provider: str
    kind: str
    status: str
    display_name: str
    partnership: bool = False
    config: dict[str, Any] = Field(default_factory=dict)
    last_error: str | None = None


class BusySlot(BaseModel):
    start: datetime
    end: datetime


class Holiday(BaseModel):
    date: str
    title: str
    title_en: str | None = None
    jalali: str


class PlatformClient:
    def __init__(
        self,
        base_url: str,
        *,
        client_id: str,
        client_secret: str,
        token_url: str,
        timeout: float = 5.0,
        ai_timeout: float = 30.0,
        retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )
        self._client_id = client_id
        self._client_secret = client_secret
        self._token_url = token_url
        self._ai_timeout = ai_timeout
        self._retries = retries
        self._token: str | None = None
        self._token_exp = 0.0
        self._lock = asyncio.Lock()
        self._capabilities: tuple[float, dict[str, Any]] | None = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def service_token(self) -> str:
        async with self._lock:
            if self._token and time.monotonic() < self._token_exp - 30:
                return self._token
            try:
                res = await self._http.post(
                    self._token_url,
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=(self._client_id, self._client_secret),
                )
            except httpx.HTTPError as exc:
                raise PlatformUnavailableError(0, f"token endpoint unreachable: {exc}") from exc
            if res.status_code != 200:
                raise PlatformUnavailableError(res.status_code, "could not obtain a service token")
            body = res.json()
            self._token = str(body["access_token"])
            self._token_exp = time.monotonic() + float(body.get("expires_in", 300))
            return self._token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        org_id: str | None = None,
        idempotent: bool | None = None,
        idempotency_key: str | None = None,
        request_timeout: float | None = None,
        on_behalf_of: str | None = None,
    ) -> Any:
        headers = {"Authorization": f"Bearer {on_behalf_of or await self.service_token()}"}
        if org_id:
            headers["X-Resana-Org"] = org_id
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        elif method == "POST":
            headers["Idempotency-Key"] = uuid.uuid4().hex
        retry = (
            idempotent
            if idempotent is not None
            else (method == "GET" or idempotency_key is not None)
        )
        attempts = 1 + (self._retries if retry else 0)
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                res = await self._http.request(
                    method,
                    path,
                    json=json,
                    params=params,
                    headers=headers,
                    timeout=request_timeout or httpx.USE_CLIENT_DEFAULT,
                )
            except httpx.HTTPError as exc:
                last = exc
                await asyncio.sleep(0.1 * 2**attempt)
                continue
            if res.status_code >= 500 or res.status_code == 429:
                last = PlatformUnavailableError(res.status_code, res.text[:200])
                await asyncio.sleep(0.1 * 2**attempt)
                continue
            if res.status_code >= 400:
                body = res.json() if res.headers.get("content-type", "").endswith("json") else {}
                raise PlatformError(
                    res.status_code,
                    str(body.get("detail") or body.get("title") or res.text[:200]),
                    body,
                )
            if res.status_code == 204 or not res.content:
                return None
            return res.json()
        log.warning("platform.unavailable", path=path, error=str(last))
        raise PlatformUnavailableError(503, f"{method} {path} failed: {last}") from last

    async def capabilities(self, ttl: float = 60.0) -> dict[str, Any]:
        if self._capabilities and time.monotonic() - self._capabilities[0] < ttl:
            return self._capabilities[1]
        body = dict(await self._request("GET", "/capabilities"))
        self._capabilities = (time.monotonic(), body)
        return body

    async def channel_available(self, channel: str) -> bool:
        try:
            caps = await self.capabilities()
        except PlatformError:
            return True
        return bool(caps.get("channels", {}).get(channel, False))

    async def register_product(self, product_id: str, manifest: dict[str, Any]) -> dict[str, Any]:
        return dict(
            await self._request(
                "PUT", f"/products/{_seg(product_id)}", json=manifest, idempotent=True
            )
        )

    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> dict[str, Any]:
        prefix = "prompts/kadr/"
        if not prompt_id.startswith(prefix):
            raise PlatformError(404, "not a Kadr prompt")
        name = prompt_id.removeprefix(prefix)
        return dict(
            await self._request(
                "PUT", f"/ai/prompts/prompts/kadr/{_seg(name)}", json=spec, idempotent=True
            )
        )

    async def create_connection(
        self, org_id: str, *, provider: str, bot_token: str, channel: str, on_behalf_of: str
    ) -> Connection:
        body = await self._request(
            "POST",
            "/connections",
            json={"provider": provider, "bot_token": bot_token, "channel": channel},
            org_id=org_id,
            on_behalf_of=on_behalf_of,
            idempotent=False,
        )
        return Connection.model_validate(body)

    async def delete_connection(
        self, org_id: str, connection_id: str, *, on_behalf_of: str
    ) -> None:
        await self._request(
            "DELETE",
            f"/connections/{_seg(connection_id)}",
            org_id=org_id,
            on_behalf_of=on_behalf_of,
            idempotent=True,
        )

    async def get_org(self, org_id: str) -> Org:
        return Org.model_validate(await self._request("GET", f"/orgs/{_seg(org_id)}"))

    async def installed_products(self, org_id: str) -> set[str]:
        body = await self._request("GET", f"/orgs/{_seg(org_id)}/products")
        return {str(row["product"]) for row in body["items"] if row.get("org_id") == org_id}

    async def org_members(self, org_id: str) -> list[Member]:
        body = await self._request("GET", f"/orgs/{_seg(org_id)}/members")
        return [Member.model_validate(m) for m in body["items"] if m.get("user_id")]

    async def invite_member(
        self, org_id: str, *, email: str, name: str, role: str, on_behalf_of: str
    ) -> Invitation:
        body = await self._request(
            "POST",
            f"/orgs/{_seg(org_id)}/invitations",
            json={"email": email, "name": name, "role": role},
            org_id=org_id,
            on_behalf_of=on_behalf_of,
        )
        return Invitation.model_validate(body)

    async def authz_check(self, *, user_id: str, relation: str, object_: str, org_id: str) -> bool:
        body = await self._request(
            "POST",
            "/authz/check",
            json={"user": user_id, "relation": relation, "object": object_},
            org_id=org_id,
            idempotent=True,
        )
        return bool(body["allowed"])

    async def write_relations(
        self, org_id: str, tuples: list[dict[str, str]], *, delete: bool = False
    ) -> None:
        await self._request(
            "DELETE" if delete else "POST",
            "/authz/relations",
            json={"tuples": tuples},
            org_id=org_id,
            idempotent=True,
        )

    async def entitlements(self, org_id: str, product: str = "kadr") -> Entitlements:
        return Entitlements.model_validate(
            await self._request("GET", "/entitlements", params={"product": product}, org_id=org_id)
        )

    async def reserve_screening(self, org_id: str, *, key: str) -> str:
        body = await self._request(
            "POST",
            "/usage/reservations",
            json={
                "org_id": org_id,
                "unit": "ai_screening",
                "quantity": 1,
                "expires_in_seconds": 86400,
            },
            org_id=org_id,
            idempotency_key=key,
        )
        if body.get("left") != 1:
            raise PlatformError(409, "screening reservation already used or expired")
        return _seg(body["id"])

    async def release_screening(self, org_id: str, reservation_id: str) -> None:
        await self._request(
            "DELETE",
            f"/usage/reservations/{_seg(reservation_id)}",
            org_id=org_id,
            idempotent=True,
        )

    async def report_usage(
        self,
        org_id: str,
        *,
        unit: str,
        quantity: int,
        idempotency_key: str,
        reservation_id: str | None = None,
    ) -> None:
        await self._request(
            "POST",
            "/usage",
            json={
                "product": "kadr",
                "unit": unit,
                "quantity": quantity,
                **({"reservation_id": reservation_id} if reservation_id else {}),
            },
            org_id=org_id,
            idempotency_key=idempotency_key,
        )

    async def notify(
        self,
        org_id: str,
        *,
        user_ids: list[str],
        kind: str,
        title: str | dict[str, str],
        body: str | dict[str, str],
        link: str | None = None,
        topic: str | None = None,
        interview: dict[str, str | int] | None = None,
        idempotency_key: str,
    ) -> None:
        await self._request(
            "POST",
            "/notifications",
            json={
                "product": "kadr",
                "user_ids": user_ids,
                "kind": kind,
                "title": title,
                "body": body,
                "link": link,
                **({"topic": topic} if topic else {}),
                **({"interview": interview} if interview else {}),
            },
            org_id=org_id,
            idempotency_key=idempotency_key,
        )

    async def send_message(
        self,
        org_id: str,
        *,
        channel: str,
        to: str,
        subject: str | None,
        body: str,
        idempotency_key: str,
        transactional: bool = True,
        reply_to_ref: str | None = None,
    ) -> SentMessage:
        payload = {
            "product": "kadr",
            "channel": channel,
            "to": to,
            "subject": subject,
            "body": body,
            "transactional": transactional,
            "reply_ref": reply_to_ref,
        }
        return SentMessage.model_validate(
            await self._request(
                "POST", "/messages", json=payload, org_id=org_id, idempotency_key=idempotency_key
            )
        )

    async def message_text(self, org_id: str, message_id: str) -> str:
        body = await self._request("GET", f"/messages/{_seg(message_id)}", org_id=org_id)
        return str(body.get("text") or "")

    async def create_inbound_address(self, org_id: str, *, ref: str) -> dict[str, str]:
        return dict(
            await self._request(
                "POST",
                "/inbound-addresses",
                json={"product": "kadr", "ref": ref},
                org_id=org_id,
                idempotent=True,
            )
        )

    async def create_upload(
        self, org_id: str | None, *, name: str, content_type: str, size: int
    ) -> UploadTicket:
        body = await self._request(
            "POST",
            "/files",
            json={"name": name, "content_type": content_type, "size": size, "product": "kadr"},
            org_id=org_id,
            idempotent=False,
        )
        return UploadTicket.model_validate(body)

    @staticmethod
    def _file_scope(org_id: str | None, application_id: str | None) -> dict[str, Any]:
        if application_id is None:
            return {}
        if not org_id or not application_id:
            raise PlatformError(404, "missing application scope")
        return {"application_id": application_id}

    async def get_file(
        self, file_id: str, *, org_id: str | None = None, application_id: str | None = None
    ) -> FileRef:
        result = await self._request(
            "GET",
            f"/files/{_seg(file_id)}",
            org_id=org_id,
            params=self._file_scope(org_id, application_id),
        )
        return FileRef.model_validate(result)

    async def file_url(
        self,
        file_id: str,
        ttl_seconds: int = 300,
        *,
        org_id: str | None = None,
        application_id: str | None = None,
    ) -> str:
        body = await self._request(
            "GET",
            f"/files/{_seg(file_id)}/url",
            org_id=org_id,
            params={"ttl": ttl_seconds, **self._file_scope(org_id, application_id)},
        )
        return str(body["url"])

    async def download(self, file_id: str, *, org_id: str) -> bytes:
        if not org_id:
            raise PlatformError(404, "archive unavailable")
        path = f"/files/{_seg(file_id)}"
        info = await self._request("GET", path, org_id=org_id)
        if (
            not isinstance(info, dict)
            or info.get("id") != file_id
            or info.get("org_id") != org_id
            or info.get("product") != "kadr"
        ):
            raise PlatformError(404, "archive unavailable")
        scan = info.get("scan_status")
        if scan == "infected":
            raise PlatformError(451, "blocked archive")
        if scan not in ("clean", "not_scanned"):
            raise PlatformError(425, "archive scan incomplete")
        body = await self._request(
            "GET", f"{path}/url", org_id=org_id, params={"ttl": 300, "for": "service"}
        )
        if not isinstance(body, dict) or not isinstance(body.get("url"), str):
            raise PlatformError(422, "missing archive ticket")
        try:
            link = httpx.URL(body["url"])
        except httpx.InvalidURL as exc:
            raise PlatformError(422, "invalid archive ticket") from exc
        expires, signature = link.params.get("exp"), link.params.get("sig")
        if not expires or not signature or not link.path.endswith(f"{path}/content"):
            raise PlatformError(422, "invalid archive ticket")
        res = await self._http.get(
            f"{path}/content",
            params={"exp": expires, "sig": signature},
            headers={"X-Resana-Org": org_id},
        )
        if res.status_code != 200:
            raise PlatformError(res.status_code, "file download failed")
        return res.content

    async def delete_file(self, file_id: str) -> None:
        await self._request("DELETE", f"/files/{_seg(file_id)}", idempotent=True)

    async def parse_document(
        self,
        file_id: str,
        *,
        retain: bool = True,
        org_id: str | None = None,
        application_id: str | None = None,
    ) -> ParsedDocument:
        body = await self._request(
            "POST",
            "/documents/parse",
            org_id=org_id,
            params=self._file_scope(org_id, application_id),
            json={"file_id": file_id, "retain": retain, "kind": "resume"},
            idempotent=True,
            request_timeout=self._ai_timeout,
        )
        return ParsedDocument.model_validate(body)

    async def render_document(self, org_id: str, *, html: str, title: str) -> RenderedDocument:
        body = await self._request(
            "POST",
            "/documents/render",
            json={"html": html, "title": title, "format": "pdf"},
            org_id=org_id,
            idempotent=True,
            request_timeout=self._ai_timeout,
        )
        return RenderedDocument.model_validate(body)

    async def ai(
        self,
        prompt_id: str,
        payload: dict[str, Any],
        *,
        org_id: str | None = None,
        locale: str = "en",
    ) -> AiResult:
        body = await self._request(
            "POST",
            "/ai/chat/completions",
            json={
                "prompt_id": prompt_id,
                "input": payload,
                "locale": locale,
                "response_format": "json",
            },
            org_id=org_id,
            idempotent=True,
            request_timeout=self._ai_timeout,
        )
        return AiResult.model_validate(body)

    async def match_score(
        self, *, criteria: list[dict[str, Any]], text: str, org_id: str | None = None
    ) -> MatchScore:
        body = await self._request(
            "POST",
            "/match/score",
            json={"criteria": criteria, "text": text},
            org_id=org_id,
            idempotent=True,
            request_timeout=self._ai_timeout,
        )
        return MatchScore.model_validate(body)

    async def send_otp(
        self, *, destination: str, channel: str, purpose: str, bind_hash: str
    ) -> Otp:
        body = await self._request(
            "POST",
            "/otp",
            json={
                "destination": destination,
                "channel": channel,
                "purpose": purpose,
                "bind_hash": bind_hash,
            },
            idempotent=False,
        )
        return Otp.model_validate(body)

    async def verify_otp(self, otp_id: str, code: str) -> OtpVerification:
        return OtpVerification.model_validate(
            await self._request(
                "POST", f"/otp/{_seg(otp_id)}/verify", json={"code": code}, idempotent=False
            )
        )

    async def create_grant(
        self,
        org_id: str,
        *,
        subject: str,
        contact: str,
        purpose: str,
        data: list[str],
        idempotency_key: str,
    ) -> str:
        body = await self._request(
            "POST",
            "/grants",
            json={
                "org_id": org_id,
                "subject": subject,
                "contact": contact,
                "purpose": purpose,
                "data": data,
            },
            org_id=org_id,
            idempotency_key=idempotency_key,
        )
        return str(body["grant_id"])

    async def put_hire(self, org_id: str, ref_id: str, record: dict[str, Any]) -> None:
        await self._request(
            "PUT", f"/hires/{_seg(ref_id)}", json=record, org_id=org_id, idempotent=True
        )

    async def check_grant(self, grant_id: str) -> bool:
        body = await self._request("GET", "/grants/check", params={"grant_id": grant_id})
        return bool(body["valid"])

    async def dsr_result(self, dsr_id: str, *, status: str, summary: dict[str, Any]) -> None:
        await self._request(
            "POST",
            f"/dsr/{_seg(dsr_id)}/result",
            json={"product": "kadr", "status": status, "summary": summary},
            idempotent=True,
        )

    async def connections(self, org_id: str) -> list[Connection]:
        body = await self._request("GET", "/connections", org_id=org_id)
        return [Connection.model_validate(c) for c in body["items"]]

    async def connector(
        self,
        org_id: str,
        provider: str,
        action: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        return dict(
            await self._request(
                "POST",
                f"/connectors/{_seg(provider)}/{_seg(action)}",
                json=payload,
                org_id=org_id,
                idempotency_key=idempotency_key,
            )
        )

    async def companion_status(self, org_id: str) -> dict[str, Any]:
        return dict(await self._request("GET", "/companion/status", org_id=org_id))

    async def companion_task(self, org_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return dict(
            await self._request(
                "POST", "/companion/tasks", json=body, org_id=org_id, idempotent=True
            )
        )

    async def companion_get(self, org_id: str, task_id: str) -> dict[str, Any]:
        return dict(await self._request("GET", f"/companion/tasks/{_seg(task_id)}", org_id=org_id))

    async def companion_cancel(self, org_id: str, task_id: str) -> dict[str, Any]:
        return dict(
            await self._request(
                "POST", f"/companion/tasks/{_seg(task_id)}/cancel", org_id=org_id, idempotent=True
            )
        )

    async def companion_tasks(
        self, org_id: str, *, ref: str | None = None, open_only: bool = False
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"open_only": str(open_only).lower()}
        if ref:
            params["ref"] = ref
        data = await self._request("GET", "/companion/tasks", params=params, org_id=org_id)
        return list(data.get("items", []))

    async def free_busy(
        self,
        org_id: str,
        *,
        user_ids: list[str],
        start: datetime,
        end: datetime,
        include_off_hours: bool = True,
    ) -> dict[str, list[BusySlot]]:
        body = await self._request(
            "POST",
            "/connectors/calendar/free_busy",
            json={
                "user_ids": user_ids,
                "from": start.isoformat(),
                "to": end.isoformat(),
                "include_off_hours": include_off_hours,
            },
            org_id=org_id,
            idempotent=True,
        )
        return {
            uid: [BusySlot.model_validate(s) for s in slots] for uid, slots in body["busy"].items()
        }

    async def create_calendar_event(
        self, org_id: str, payload: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]:
        return await self.connector(
            org_id, "calendar", "create_event", payload, idempotency_key=idempotency_key
        )

    async def upsert_resana_job(self, org_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return dict(
            await self._request("POST", "/jobs", json=payload, org_id=org_id, idempotent=True)
        )

    async def patch_resana_job(
        self, org_id: str, resana_job_id: str, patch: dict[str, Any]
    ) -> None:
        await self._request(
            "PATCH", f"/jobs/{_seg(resana_job_id)}", json=patch, org_id=org_id, idempotent=True
        )

    async def get_resana_application(
        self, application_id: str, *, org_id: str, grant_id: str | None
    ) -> dict[str, Any]:
        params = {"grant_id": grant_id} if grant_id else None
        return dict(
            await self._request(
                "GET", f"/applications/{_seg(application_id)}", params=params, org_id=org_id
            )
        )

    async def holidays(self, year: int, region: str = "IR") -> list[Holiday]:
        body = await self._request(
            "GET", "/reference/holidays", params={"year": year, "region": region}
        )
        return [Holiday.model_validate(h) for h in body["items"]]

    async def audit(
        self,
        org_id: str,
        *,
        actor: dict[str, str],
        action: str,
        subject: str,
        meta: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        await self._request(
            "POST",
            "/audit/events",
            json={
                "product": "kadr",
                "actor": actor,
                "action": action,
                "subject": subject,
                "meta": meta or {},
            },
            org_id=org_id,
            idempotency_key=idempotency_key,
        )

    async def webhook_subscriptions(self, org_id: str) -> list[dict[str, Any]]:
        body = await self._request(
            "GET", "/webhook-subscriptions", params={"product": "kadr"}, org_id=org_id
        )
        return list(body["items"])

    async def create_webhook_subscription(
        self, org_id: str, *, url: str, events: list[str]
    ) -> dict[str, Any]:
        return dict(
            await self._request(
                "POST",
                "/webhook-subscriptions",
                json={"product": "kadr", "url": url, "events": events},
                org_id=org_id,
                idempotent=False,
            )
        )

    async def delete_webhook_subscription(self, org_id: str, sub_id: str) -> None:
        await self._request(
            "DELETE", f"/webhook-subscriptions/{_seg(sub_id)}", org_id=org_id, idempotent=True
        )

    async def test_webhook_subscription(self, org_id: str, sub_id: str) -> dict[str, Any]:
        return dict(
            await self._request(
                "POST",
                f"/webhook-subscriptions/{_seg(sub_id)}/test",
                org_id=org_id,
                idempotent=False,
            )
        )

    async def webhook_deliveries(self, org_id: str, sub_id: str) -> list[dict[str, Any]]:
        body = await self._request(
            "GET", f"/webhook-subscriptions/{_seg(sub_id)}/deliveries", org_id=org_id
        )
        return list(body["items"])
