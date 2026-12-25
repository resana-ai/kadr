import asyncio
import base64
import email
import hashlib
import io
import os
import re
import secrets
import socket
import threading
import time
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import default as default_policy
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import asyncpg
import httpx
import jwt
import uvicorn
from aiosmtpd.controller import Controller

API_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = API_ROOT.parents[1]
PLATFORM_ROOT = REPO_ROOT / "apps" / "platform"
WEB_REDIRECT = "http://localhost:3000/api/auth/callback"
AGENT_REDIRECT = "http://127.0.0.1:33418/callback"
PASSWORD = f"Kadr-{secrets.token_urlsafe(18)}-9a"
KADR_SCOPES = (
    "kadr.jobs:read kadr.jobs:write kadr.publications:write kadr.applications:read "
    "kadr.applications:write kadr.candidates:read kadr.candidates:write kadr.interviews:read "
    "kadr.interviews:write kadr.offers:read kadr.offers:write kadr.reports:read "
    "kadr.settings:read kadr.settings:write kadr.referrals:write kadr.transfers:write "
    "kadr.handoffs:read kadr.privacy:write"
)
AGENT_SCOPES = (
    "kadr.jobs:read kadr.jobs:write kadr.publications:write kadr.applications:read "
    "kadr.applications:write kadr.candidates:read kadr.interviews:read kadr.interviews:write "
    "kadr.offers:read kadr.offers:write kadr.reports:read"
)
PERSONAS: dict[str, tuple[str, str]] = {
    "negar": ("Negar Ahmadi", "owner"),
    "leila": ("Leila Sadeghi", "admin"),
    "sara": ("Sara Rezaei", "recruiter"),
    "ali": ("Ali Mohammadi", "hiring_manager"),
    "maryam": ("Maryam Karimi", "interviewer"),
    "reza": ("Reza Hosseini", "interviewer"),
    "amir": ("Amir Nouri", "viewer"),
    "kian": ("Kian Sharifi", "employee"),
}
CSRF = re.compile(r'name="csrf" value="([^"]+)"')
CODE = re.compile(r"\b(\d{6})\b")


AI = bool(os.environ.get("OPENROUTER_API_KEY"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def admin_url() -> Iterator[str]:
    url = os.environ.get("KADR_TEST_PG_ADMIN")
    if url:
        yield url
        return
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    from testcontainers.community.postgres import PostgresContainer

    image = os.environ.get("KADR_TEST_PG_IMAGE", "mirror.gcr.io/library/postgres:18-alpine")
    with PostgresContainer(
        image, username="kadr", password="kadr", dbname="postgres", driver=None
    ) as pg:
        yield pg.get_connection_url().replace("postgresql+psycopg2://", "postgresql://")


async def provision(admin: str, name: str, *, kadr_roles: bool) -> None:
    conn = await asyncpg.connect(admin)
    try:
        await conn.execute(f'CREATE DATABASE "{name}"')
        if kadr_roles:
            for role, password in (("kadr_app", "kadr_app"), ("kadr_reports", "kadr_reports")):
                exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
                if not exists:
                    await conn.execute(f"CREATE ROLE {role} LOGIN PASSWORD '{password}'")
    finally:
        await conn.close()


async def drop_database(admin: str, name: str) -> None:
    conn = await asyncpg.connect(admin)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


class QuietServer(uvicorn.Server):
    def install_signal_handlers(self) -> None:
        return None


def serve_in_thread(app: Any, port: int) -> tuple[QuietServer, threading.Thread]:
    server = QuietServer(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    return server, thread


@dataclass
class Mail:
    to: str
    subject: str
    text: str
    message: EmailMessage

    @property
    def code(self) -> str | None:
        match = CODE.search(self.text)
        return match.group(1) if match else None

    def link(self, pattern: str) -> str | None:
        match = re.search(pattern, self.text)
        return match.group(0) if match else None

    def attachment(self, content_type: str) -> str | None:
        for part in self.message.walk():
            if part.get_content_type() == content_type and part.get_filename():
                return str(part.get_content())
        return None


class MailSink:
    def __init__(self) -> None:
        self.messages: list[Mail] = []
        self._lock = threading.Lock()

    async def handle_DATA(self, server: Any, session: Any, envelope: Any) -> str:
        parsed = email.message_from_bytes(
            envelope.original_content or envelope.content, policy=default_policy
        )
        assert isinstance(parsed, EmailMessage)
        body = parsed.get_body(preferencelist=("plain",))
        text = str(body.get_content()) if body is not None else ""
        with self._lock:
            for rcpt in envelope.rcpt_tos:
                self.messages.append(
                    Mail(rcpt.lower(), str(parsed.get("Subject", "")), text, parsed)
                )
        return "250 OK"

    def to(self, address: str) -> list[Mail]:
        with self._lock:
            return [m for m in self.messages if m.to == address.lower()]

    def latest(self, address: str) -> Mail | None:
        found = self.to(address)
        return found[-1] if found else None


def start_sink() -> tuple[MailSink, Controller, int]:
    sink = MailSink()
    port = free_port()
    controller = Controller(sink, hostname="127.0.0.1", port=port)
    controller.start()
    return sink, controller, port


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    return verifier, challenge


def valid_national_id(prefix: str = "1010386543") -> str:
    tens = int(prefix[9]) + 2
    coefficients = (29, 27, 23, 19, 17, 29, 27, 23, 19, 17)
    remainder = sum((int(prefix[i]) + tens) * coefficients[i] for i in range(10)) % 11
    return prefix + str(0 if remainder == 10 else remainder)


@dataclass
class Person:
    key: str
    name: str
    email: str
    browser: httpx.AsyncClient
    id: str = ""


@dataclass
class User:
    client: httpx.AsyncClient
    headers: dict[str, str]
    bearer: Callable[[], Awaitable[str]] | None = None

    async def request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        fresh = {"Authorization": f"Bearer {await self.bearer()}"} if self.bearer else {}
        headers = {**self.headers, **fresh, **kw.pop("headers", {})}
        return await self.client.request(method, url, headers=headers, **kw)

    async def get(self, url: str, **kw: Any) -> httpx.Response:
        return await self.request("GET", url, **kw)

    async def post(self, url: str, **kw: Any) -> httpx.Response:
        return await self.request("POST", url, **kw)

    async def patch(self, url: str, **kw: Any) -> httpx.Response:
        return await self.request("PATCH", url, **kw)

    async def put(self, url: str, **kw: Any) -> httpx.Response:
        return await self.request("PUT", url, **kw)

    async def delete(self, url: str, **kw: Any) -> httpx.Response:
        return await self.request("DELETE", url, **kw)


class CoreRouter:
    def __init__(self) -> None:
        self.handlers: dict[str, list[Any]] = {}
        self.history: dict[str, list[Any]] = {}

    def subscribe(self, topics: list[str], handler: Any) -> None:
        for topic in topics:
            self.handlers.setdefault(topic, []).append(handler)

    async def publish(self, topic: str, key: str, payload: bytes) -> None:
        from kadr_common.events import CloudEvent

        event = CloudEvent.from_bytes(payload)
        self.history.setdefault(topic, []).append(event)
        for handler in self.handlers.get(topic, []):
            await handler(topic, event)


@dataclass
class Stack:
    app: Any
    client: httpx.AsyncClient
    platform_url: str
    platform_app: Any
    prt: Any
    sink: MailSink
    core: CoreRouter
    run_id: str
    inbound_port: int
    people: dict[str, Person] = field(default_factory=dict)
    tokens: dict[tuple[str, str], str] = field(default_factory=dict)
    workers: dict[str, Any] = field(default_factory=dict)
    org: str = ""
    other_org: str = ""
    agent_client: str = ""

    def uid(self, key: str) -> str:
        return self.people[key.removeprefix("usr_")].id

    def email_of(self, key: str) -> str:
        return self.people[key.removeprefix("usr_")].email

    def browser(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.platform_url, timeout=60, follow_redirects=False)

    async def page(self, browser: httpx.AsyncClient, path: str) -> str:
        res = await browser.get(path)
        assert res.status_code == 200, (
            f"GET {path} -> {res.status_code} {res.headers.get('location', '')}: {res.text[:300]}"
        )
        match = CSRF.search(res.text)
        assert match, f"no form on {path}"
        return match.group(1)

    async def form(
        self, browser: httpx.AsyncClient, page: str, action: str, data: dict[str, str], **kw: Any
    ) -> httpx.Response:
        csrf = await self.page(browser, page)
        return await browser.post(action, data={**data, "csrf": csrf}, **kw)

    async def wait_mail(
        self,
        address: str,
        *,
        after: int,
        contains: str | None = None,
        attachment: str | None = None,
    ) -> Mail:
        for _ in range(100):
            await self.pump()
            for mail in self.sink.to(address)[after:]:
                if (contains is None or contains in mail.text) and (
                    attachment is None or mail.attachment(attachment) is not None
                ):
                    return mail
            await asyncio.sleep(0.05)
        raise AssertionError(f"no email for {address}")

    async def signup(self, key: str, name: str, *, email_address: str | None = None) -> Person:
        browser = self.browser()
        address = email_address or f"{key}.{self.run_id}@diginow.example"
        before = len(self.sink.to(address))
        res = await self.form(
            browser,
            "/signup",
            "/signup",
            {"name": name, "email": address, "password": PASSWORD, "accept": "yes"},
        )
        assert res.status_code == 200, res.text[:300]
        mail = await self.wait_mail(address, after=before)
        csrf = CSRF.search(res.text)
        assert csrf, "verification page missing its CSRF input"
        res = await browser.post(
            "/signin/code/verify",
            data={
                "email": address,
                "code": mail.code or "",
                "purpose": "verify",
                "next": "",
                "csrf": csrf.group(1),
            },
        )
        assert res.status_code == 303, res.text[:300]
        person = Person(key, name, address, browser)
        person.id = await self.user_id(person)
        self.people[key] = person
        return person

    async def user_id(self, person: Person) -> str:
        token = await self._authorize(
            person, "kadr-web", "openid profile email", secret="kadr-web-dev-secret"
        )
        info = await person.browser.get(
            "/oauth/userinfo", headers={"Authorization": f"Bearer {token}"}
        )
        return str(info.json()["sub"])

    async def create_org(self, person: Person, name: str, name_en: str) -> str:
        res = await self.form(
            person.browser,
            "/orgs/new",
            "/orgs/new",
            {"name": name, "name_en": name_en, "city": "Tehran"},
        )
        assert res.status_code == 303, res.text[:300]
        return urlsplit(res.headers["location"]).path.rsplit("/", 1)[-1]

    async def invite(self, owner: Person, org_id: str, key: str, name: str, role: str) -> Person:
        address = f"{key}.{self.run_id}@diginow.example"
        before = len(self.sink.to(address))
        res = await self.form(
            owner.browser,
            f"/orgs/{org_id}/members",
            f"/orgs/{org_id}/members/invite",
            {"email": address, "role": role, "name": name},
        )
        assert res.status_code == 303, res.text[:300]
        mail = await self.wait_mail(address, after=before)
        link = mail.link(r"/invitations/[A-Za-z0-9_-]+")
        assert link, mail.text
        browser = self.browser()
        res = await self.form(browser, link, f"{link}/signup", {"name": name, "password": PASSWORD})
        assert res.status_code == 200, res.text[:300]
        code_mail = await self.wait_mail(address, after=before + 1)
        csrf = CSRF.search(res.text)
        assert csrf, "verification page missing its CSRF input"
        res = await browser.post(
            "/signin/code/verify",
            data={
                "email": address,
                "code": code_mail.code or "",
                "purpose": "verify",
                "next": link,
                "csrf": csrf.group(1),
            },
        )
        assert res.status_code == 303, res.text[:300]
        res = await self.form(browser, link, f"{link}/accept", {})
        assert res.status_code == 303, res.text[:300]
        person = Person(key, name, address, browser)
        person.id = await self.user_id(person)
        self.people[key] = person
        return person

    async def staff_set_plan(self, org_id: str, plan_id: str) -> None:
        admin = self.people["admin"]
        res = await self.form(
            admin.browser, "/admin/orgs", f"/admin/orgs/{org_id}/plan", {"plan_id": plan_id}
        )
        assert res.status_code == 303, res.text[:300]

    async def verify_company(self, owner: Person, org_id: str) -> None:
        res = await self.form(
            owner.browser,
            f"/orgs/{org_id}/verification",
            f"/orgs/{org_id}/verification",
            {
                "legal_name": "DigiNow Pars Co.",
                "national_id": valid_national_id(),
                "website": "https://diginow.example",
            },
        )
        assert res.status_code == 303, res.text[:300]
        page = await self.people["admin"].browser.get("/admin/orgs")
        request_id = re.search(r"/admin/verifications/(ver_[0-9A-Z]+)", page.text)
        assert request_id, "no pending verification"
        res = await self.form(
            self.people["admin"].browser,
            "/admin/orgs",
            f"/admin/verifications/{request_id.group(1)}",
            {"decision": "approve", "note": ""},
        )
        assert res.status_code == 303, res.text[:300]

    async def _authorize(
        self,
        person: Person,
        client_id: str,
        scope: str,
        *,
        secret: str | None = None,
        redirect: str = WEB_REDIRECT,
    ) -> str:
        verifier, challenge = pkce()
        state = secrets.token_urlsafe(8)
        query = urlencode(
            {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect,
                "scope": scope,
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        res = await person.browser.get(f"/oauth/authorize?{query}")
        if res.status_code == 200 and "/oauth/consent" in res.text:
            csrf = CSRF.search(res.text)
            assert csrf
            res = await person.browser.post(
                "/oauth/consent", data={"query": query, "decision": "allow", "csrf": csrf.group(1)}
            )
        assert res.status_code == 303, res.text[:300]
        location = res.headers["location"]
        params = parse_qs(urlsplit(location).query)
        assert params.get("state") == [state], location
        data = {
            "grant_type": "authorization_code",
            "code": params["code"][0],
            "redirect_uri": redirect,
            "code_verifier": verifier,
            "client_id": client_id,
        }
        if secret:
            token = await person.browser.post("/oauth/token", data=data, auth=(client_id, secret))
        else:
            token = await person.browser.post("/oauth/token", data=data)
        assert token.status_code == 200, token.text
        return str(token.json()["access_token"])

    async def register_agent(self) -> str:
        if not self.agent_client:
            res = await httpx.AsyncClient(base_url=self.platform_url).post(
                "/oauth/register",
                json={
                    "client_name": "Resana Assistant",
                    "redirect_uris": [AGENT_REDIRECT],
                    "token_endpoint_auth_method": "none",
                },
            )
            assert res.status_code == 201, res.text
            self.agent_client = str(res.json()["client_id"])
        return self.agent_client

    async def token(self, key: str, actor: str = "user") -> str:
        name = key.removeprefix("usr_")
        cache = (name, actor)
        if cache not in self.tokens or expiring(self.tokens[cache]):
            person = self.people[name]
            if actor == "agent":
                client = await self.register_agent()
                self.tokens[cache] = await self._authorize(
                    person, client, f"openid profile email {AGENT_SCOPES}", redirect=AGENT_REDIRECT
                )
            else:
                self.tokens[cache] = await self._authorize(
                    person,
                    "kadr-web",
                    f"openid profile email offline_access {KADR_SCOPES}",
                    secret="kadr-web-dev-secret",
                )
        return self.tokens[cache]

    async def service_token(self, client_id: str = "kadr-intake") -> str:
        async with httpx.AsyncClient(base_url=self.platform_url) as client:
            res = await client.post(
                "/oauth/token",
                data={"grant_type": "client_credentials"},
                auth=(client_id, f"{client_id}-dev-secret"),
            )
        res.raise_for_status()
        return str(res.json()["access_token"])

    def _bearer(self, key: str, actor: str = "user") -> Callable[[], Awaitable[str]]:
        async def current() -> str:
            return await self.token(key, actor)

        return current

    async def as_user(self, key: str, org: str | None = None, actor: str = "user") -> User:
        await self.token(key, actor)
        return User(self.client, {"X-Resana-Org": org or self.org}, self._bearer(key, actor))

    async def as_platform_user(self, key: str, org: str | None = None) -> User:
        await self.token(key)
        return User(
            httpx.AsyncClient(base_url=self.platform_url, timeout=60),
            {"X-Resana-Org": org or self.org},
            self._bearer(key),
        )

    async def as_account(self, key: str) -> User:
        await self.token(key)
        return User(
            httpx.AsyncClient(base_url=self.platform_url, timeout=60), {}, self._bearer(key)
        )

    def public(self) -> User:
        return User(self.client, {"X-Forwarded-For": visitor_ip()})

    async def as_service(self, client_id: str = "kadr-intake") -> User:
        return User(self.client, {"Authorization": f"Bearer {await self.service_token(client_id)}"})

    async def pump(self) -> int:
        from kadr_platform import outbox
        from kadr_platform.services import comms, files, webhooks

        moved = await outbox.relay_once(self.prt.sessionmaker, self.core)
        moved += await comms.dispatch_due(self.prt)
        moved += await webhooks.dispatch_due(self.prt)
        moved += await files.scan_queued(self.prt)
        return moved

    async def settle(self, rounds: int = 40) -> None:
        from kadr_api.relay import (
            forward_audit_once,
            record_hires_once,
            relay_once,
            report_usage_once,
        )

        for _ in range(rounds):
            moved = 0
            while n := await relay_once(
                self.app.state.sessionmaker, self.app.state.outbox_publisher
            ):
                moved += n
            moved += await self.app.state.bus.drain()
            await forward_audit_once(self.app.state.sessionmaker, self.app.state.platform)
            await record_hires_once(self.app.state.sessionmaker, self.app.state.platform)
            await report_usage_once(self.app.state.sessionmaker, self.app.state.platform)
            moved += await self.pump()
            if not moved:
                return
        raise AssertionError("the event pipeline did not settle")

    def events(self, topic: str) -> list[Any]:
        return list(self.app.state.bus.events(topic))

    def core_events(self, topic: str) -> list[Any]:
        return list(self.core.history.get(topic, []))

    async def run_job(self, name: str, moment: Any = None) -> int:
        from kadr_api.jobs.core import run_named

        return int(
            await run_named(name, self.app.state.sessionmaker, self.app.state.platform, moment)
        )

    async def platform_rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        from sqlalchemy import text

        async with self.prt.sessionmaker() as session:
            result = await session.execute(text(sql), params)
            return [dict(row._mapping) for row in result]

    async def send_email(
        self,
        to: str,
        *,
        sender: str,
        subject: str,
        body: str,
        attachment: tuple[str, str, bytes] | None = None,
    ) -> None:
        import aiosmtplib

        message = EmailMessage()
        message["From"] = sender
        message["To"] = to
        message["Subject"] = subject
        message["Message-ID"] = f"<{secrets.token_hex(8)}@candidate.example>"
        message.set_content(body)
        if attachment:
            name, content_type, data = attachment
            maintype, _, subtype = content_type.partition("/")
            message.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
        await aiosmtplib.send(
            message, hostname="127.0.0.1", port=self.inbound_port, start_tls=False
        )
        await asyncio.sleep(0.2)


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def make_resume(
    name: str,
    email_address: str | None,
    phone: str | None,
    skills: tuple[str, ...] = ("Python", "FastAPI", "PostgreSQL", "Docker"),
    years: int = 5,
) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph(name)
    doc.add_paragraph("Senior Backend Developer")
    if email_address:
        doc.add_paragraph(email_address)
    if phone:
        doc.add_paragraph(phone)
    doc.add_paragraph("Tehran, Iran")
    doc.add_paragraph(f"{years} years of experience building software and scalable services")
    doc.add_paragraph("Experience")
    for skill in skills:
        doc.add_paragraph(
            f"Designed and built production services with {skill} on the payments team"
        )
    doc.add_paragraph("Education: BSc in Computer Engineering")
    doc.add_paragraph("Born 1991, married")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


RAW_JOB = """We need a backend developer at DigiNow.
Design and build Python services with FastAPI and PostgreSQL
Maintain the Docker and Kubernetes infrastructure
At least 3 years of experience
Men only
On-site work in Tehran"""

RAW_JOB_FA = """ما در دیجی‌نو به یک توسعه‌دهنده‌ی بک‌اند نیاز داریم.
مسئولیت طراحی و توسعه‌ی سرویس‌های Python با FastAPI و PostgreSQL
نگهداری زیرساخت Docker و Kubernetes
حداقل ۳ سال سابقه‌ی کار
فقط آقا
کار حضوری در تهران"""

DESCRIPTION = """## About the role
We need a backend developer for the payments platform team.

## What you will do
- Design and build Python services with FastAPI and PostgreSQL
- Maintain the Docker and Kubernetes infrastructure

## What you need
- At least 3 years of relevant experience"""

CRITERIA = [
    {
        "text": "At least 3 years of backend development",
        "kind": "must",
        "weight": 3,
        "skill_ref": None,
    },
    {
        "text": "Hands-on experience with Python and FastAPI",
        "kind": "must",
        "weight": 3,
        "skill_ref": "python",
    },
    {"text": "Experience with PostgreSQL", "kind": "must", "weight": 2, "skill_ref": "postgresql"},
    {"text": "Familiarity with Kubernetes", "kind": "nice", "weight": 1, "skill_ref": "kubernetes"},
]

KNOCKOUT = {
    "question": "Can you work on-site at the Tehran office?",
    "answer_type": "yes_no",
    "expected": True,
    "justification": "The role is on-site and needs regular presence at the Tehran office.",
}


def expiring(token: str, margin: int = 120) -> bool:
    claims = jwt.decode(token, options={"verify_signature": False})
    return int(claims.get("exp", 0)) - time.time() < margin


def visitor_ip() -> str:
    return f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{secrets.randbelow(250)}"


@dataclass
class Factory:
    stack: Stack
    ip: str = field(default_factory=visitor_ip)

    async def open_job(
        self,
        user: str = "sara",
        title: str = "Python Backend Developer",
        *,
        ai: bool = False,
        **extra: Any,
    ) -> dict[str, Any]:
        api = await self.stack.as_user(user)
        source = {"raw_text": RAW_JOB} if ai else {"description_en": DESCRIPTION}
        res = await api.post(
            "/v1/jobs",
            json={
                "title": title,
                **source,
                "city": "Tehran",
                "remote_type": "onsite",
                "salary": {
                    "min": {"amount": 600_000_000, "currency": "IRR"},
                    "max": {"amount": 900_000_000, "currency": "IRR"},
                },
                **extra,
            },
        )
        assert res.status_code == 201, res.text
        job = res.json()
        description, criteria, knockouts = DESCRIPTION, CRITERIA, [KNOCKOUT]
        if ai:
            res = await api.post(f"/v1/jobs/{job['id']}/ai-draft", json={"languages": ["en"]})
            assert res.status_code == 200, res.text
            draft = res.json()
            assert draft["available"], draft
            description = draft["description_en"]
            criteria = draft["suggested_criteria"][:4] or CRITERIA
            knockouts = draft["suggested_knockouts"][:1]
        res = await api.patch(
            f"/v1/jobs/{job['id']}",
            json={"description_en": description, "criteria": criteria, "knockouts": knockouts},
            headers={"If-Match": f'"{job["version"]}"'},
        )
        assert res.status_code == 200, res.text
        res = await api.post(f"/v1/jobs/{job['id']}/criteria/confirm")
        assert res.status_code == 200, res.text
        res = await api.post(
            f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "careers"}]}
        )
        assert res.status_code == 201, res.text
        res = await api.get(f"/v1/jobs/{job['id']}")
        return dict(res.json())

    def visitor(self) -> User:
        return User(self.stack.client, {"X-Forwarded-For": self.ip})

    async def upload_resume(
        self, job_id: str, data: bytes, name: str = "resume.docx", ip: str | None = None
    ) -> dict[str, Any]:
        content_type = DOCX if name.endswith(".docx") else "application/pdf"
        res = await self.stack.client.post(
            f"/v1/public/jobs/{job_id}/uploads",
            headers={"X-Forwarded-For": ip or self.ip},
            json={"name": name, "content_type": content_type, "size": len(data)},
        )
        assert res.status_code == 201, res.text
        ticket = res.json()
        async with httpx.AsyncClient(timeout=60) as http:
            put = await http.put(
                ticket["upload_url"], content=data, headers={"Content-Type": content_type}
            )
        assert put.status_code == 204, put.text
        return {
            "resume_upload_id": ticket["upload_id"],
            "resume_name": name,
            "resume_type": content_type,
            "resume_size": len(data),
        }

    async def apply(
        self,
        job_id: str,
        *,
        name: str,
        phone: str,
        email: str | None = None,
        resume: bytes | None = None,
        with_resume: bool = True,
        **extra: Any,
    ) -> dict[str, Any]:
        from kadr_api.services import captcha

        ip = visitor_ip()
        headers = {"X-Forwarded-For": ip}
        challenge = (await self.stack.client.get("/v1/public/captcha", headers=headers)).json()
        solution = (
            f"{challenge['token']}:{captcha.solve(challenge['token'], challenge['difficulty'])}"
        )
        form = (await self.stack.client.get(f"/v1/public/jobs/{job_id}", headers=headers)).json()
        answers = [
            {"question_id": q["id"], "value": True if q["type"] == "yes_no" else "yes"}
            for q in form.get("form", {}).get("questions", [])
            if q.get("required")
        ]
        files = (
            await self.upload_resume(job_id, resume or make_resume(name, email, phone), ip=ip)
            if with_resume
            else {}
        )
        res = await self.stack.client.post(
            f"/v1/public/jobs/{job_id}/apply",
            headers=headers,
            json={
                "name": name,
                "phone": phone,
                "email": email,
                "consents": {"ai_notice_seen": True},
                "captcha_token": solution,
                "answers": answers,
                **files,
                **extra,
            },
        )
        assert res.status_code in (200, 201), res.text
        return dict(res.json())

    async def flush_messages(self) -> None:
        from datetime import UTC, datetime, timedelta

        while await self.stack.run_job("dispatch_messages", datetime.now(UTC) + timedelta(days=3)):
            pass
        await self.stack.settle()

    async def inbox(self, to: str) -> list[dict[str, Any]]:
        await self.flush_messages()
        return [{"to": m.to, "subject": m.subject, "body": m.text} for m in self.stack.sink.to(to)]

    async def portal_token(self, to: str) -> str:
        received = await self.inbox(to)
        for message in reversed(received):
            m = re.search(r"/p/([A-Za-z0-9_-]{20,})", str(message["body"]))
            if m:
                return m.group(1)
        raise AssertionError(f"no portal link sent to {to}: {[m['subject'] for m in received]}")
