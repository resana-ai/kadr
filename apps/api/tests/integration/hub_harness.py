import base64
import hashlib
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx
from api_harness import Stack
from fake_providers import FakeProviders

API = "/platform/v1/integrations"
RETURN = "http://localhost:3000/settings/integrations"
LINKEDIN = {"client_id": "li-client", "client_secret": "li-secret-value"}
GOOGLE = {"client_id": "g-client", "client_secret": "g-secret-value"}
GITHUB = {"client_id": "gh-app", "client_secret": "gh-app-secret"}
BOT = {"bot_token": "123:GOOD"}


def query_of(url: str) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class Recorder:
    def __init__(self) -> None:
        self.lines: list[tuple[str, dict[str, Any]]] = []

    def info(self, event: str, **fields: Any) -> None:
        self.lines.append((event, fields))

    warning = info
    error = info


@dataclass
class Desk:
    stack: Stack
    fake: FakeProviders
    origin: str
    rt: Any
    clients: dict[tuple[str, str], httpx.AsyncClient] = field(default_factory=dict)

    async def person(self, key: str, org: str | None = None) -> httpx.AsyncClient:
        org_id = org or self.stack.org
        if (key, org_id) not in self.clients:
            self.clients[(key, org_id)] = httpx.AsyncClient(
                base_url=self.stack.platform_url,
                headers={
                    "Authorization": f"Bearer {await self.stack.token(key)}",
                    "X-Resana-Org": org_id,
                },
                timeout=30,
            )
        return self.clients[(key, org_id)]

    async def service(self, client_id: str, org: str | None = None) -> httpx.AsyncClient:
        org_id = org or self.stack.org
        if (f"service:{client_id}", org_id) not in self.clients:
            self.clients[(f"service:{client_id}", org_id)] = httpx.AsyncClient(
                base_url=self.stack.platform_url,
                headers={
                    "Authorization": f"Bearer {await self.stack.service_token(client_id)}",
                    "X-Resana-Org": org_id,
                },
                timeout=30,
            )
        return self.clients[(f"service:{client_id}", org_id)]

    def visitor(self) -> httpx.AsyncClient:
        if ("visitor", "") not in self.clients:
            self.clients[("visitor", "")] = httpx.AsyncClient(
                base_url=self.stack.platform_url, timeout=30, follow_redirects=False
            )
        return self.clients[("visitor", "")]

    async def connect(
        self,
        provider: str,
        *,
        credentials: dict[str, str] | None = None,
        config: dict[str, str] | None = None,
        who: str = "negar",
        org: str | None = None,
        personal: bool = False,
    ) -> dict[str, Any]:
        client = await self.person(who, org)
        made = await client.post(
            f"{API}/connections",
            json={
                "provider": provider,
                "credentials": credentials or {},
                "config": config or {},
                "personal": personal,
                "return_to": RETURN,
            },
        )
        assert made.status_code == 201, made.text
        body: dict[str, Any] = made.json()
        return body

    async def land(self, authorize_url: str, **params: str) -> dict[str, str]:
        state = query_of(authorize_url)["state"]
        back = await self.visitor().get(f"{API}/oauth/callback", params={"state": state, **params})
        assert back.status_code == 303, back.text
        target = back.headers["location"]
        return {**query_of(target), "to": target.split("?")[0]}

    async def authorize(
        self,
        provider: str,
        *,
        credentials: dict[str, str] | None = None,
        config: dict[str, str] | None = None,
        who: str = "negar",
        org: str | None = None,
        personal: bool = False,
    ) -> dict[str, Any]:
        made = await self.connect(
            provider, credentials=credentials, config=config, who=who, org=org, personal=personal
        )
        landed = await self.land(made["authorize_url"], code="good-code")
        assert landed["status"] == "connected", landed
        client = await self.person(who, org)
        shown: dict[str, Any] = (await client.get(f"{API}/connections/{made['id']}")).json()
        return shown

    async def act(
        self,
        connection_id: str,
        action: str,
        arguments: dict[str, Any] | None = None,
        *,
        who: str = "sara",
        org: str | None = None,
        key: str | None = None,
    ) -> httpx.Response:
        client = await self.person(who, org)
        return await client.post(
            f"{API}/connections/{connection_id}/actions/{action}",
            json={"arguments": arguments or {}},
            headers={"Idempotency-Key": key} if key else {},
        )

    async def status(self, connection_id: str) -> str:
        rows = await self.stack.platform_rows(
            "select status from platform.connections where id = :id", id=connection_id
        )
        return str(rows[0]["status"])

    async def trail(self, connection_id: str) -> list[dict[str, Any]]:
        return await self.stack.platform_rows(
            "select actor, action, meta from platform.audit_events where subject = :s order by id",
            s=connection_id,
        )

    async def sealed(self, connection_id: str) -> dict[str, Any]:
        from kadr_platform.integrations import hub
        from kadr_platform.models import Connection

        async with self.stack.prt.sessionmaker() as session:
            row = await session.get(Connection, connection_id)
            assert row is not None
            return hub.secrets_of(row)

    async def expire(self, connection_id: str) -> None:
        from kadr_platform.integrations import hub
        from kadr_platform.models import Connection

        async with self.stack.prt.sessionmaker() as session:
            row = await session.get(Connection, connection_id)
            assert row is not None
            secrets = hub.secrets_of(row)
            secrets["expires_at"] = time.time() - 5
            hub.keep(row, dict(row.config), secrets)
            await session.commit()

    async def close(self) -> None:
        await self.person("negar", self.stack.org)
        await self.person("parisa", self.stack.other_org)
        people = [key for key in self.clients if not key[0].startswith(("service:", "visitor"))]
        for key in sorted(people, key=lambda found: found[0] in ("negar", "parisa")):
            listed = await self.clients[key].get(f"{API}/connections")
            for row in listed.json().get("items", []) if listed.status_code == 200 else []:
                if not row["legacy"]:
                    await self.clients[key].delete(f"{API}/connections/{row['id']}")
        for client in self.clients.values():
            await client.aclose()
        self.clients.clear()
