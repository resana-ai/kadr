import asyncio
import json
import os
import secrets
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from api_harness import (
    API_ROOT,
    PERSONAS,
    PLATFORM_ROOT,
    CoreRouter,
    Factory,
    Stack,
    admin_url,
    drop_database,
    free_port,
    provision,
    serve_in_thread,
    start_sink,
)
from fake_providers import FakeProviders
from fake_services import (
    IDP_CLIENT_ID,
    IDP_CLIENT_SECRET,
    FakeIdp,
    FakeOutsideMcp,
    FakeProduct,
)
from hub_harness import Desk

REPO_ROOT = Path(__file__).resolve().parents[4]


def live_model_providers() -> dict[str, str]:
    from dotenv import dotenv_values

    from kadr_common.model_catalog import ModelCatalogSettings, resolve

    if os.environ.get("KADR_TEST_FREE_CHAT_ONLY") == "1":
        provider = {
            "name": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key_env": "OPENROUTER_API_KEY",
            "models": [],
            "require_free": True,
            "data_collection": "deny",
            "timeout_seconds": 95,
            "max_concurrency": 2,
            "headers": {"X-Title": "Kadr integration tests"},
        }
        with httpx.Client(timeout=20) as client:
            resolved = resolve(
                {"PLATFORM_LLM_PROVIDERS": json.dumps([provider])},
                client,
                ModelCatalogSettings(required=True, low_reasoning=True),
            )
        if not json.loads(resolved["PLATFORM_LLM_PROVIDERS"]):
            raise RuntimeError("No free structured chat model is available")
        return resolved

    dev = dotenv_values(REPO_ROOT / ".env.dev")
    providers = json.loads(str(dev["PLATFORM_LLM_PROVIDERS"]))
    for provider in providers:
        provider.update(max_concurrency=4, headers={"X-Title": "Kadr integration tests"})
    env = {
        "PLATFORM_LLM_PROVIDERS": json.dumps(providers),
        "PLATFORM_EMBEDDING_PROVIDER": str(dev["PLATFORM_EMBEDDING_PROVIDER"]),
    }
    with httpx.Client(timeout=30) as client:
        resolved = resolve(env, client, ModelCatalogSettings(required=True))
    return {k: v for k, v in resolved.items() if v}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("OPENROUTER_API_KEY"):
        return
    skip = pytest.mark.skip(reason="needs a language model: set OPENROUTER_API_KEY")
    for item in items:
        if "ai" in item.keywords:
            item.add_marker(skip)


def _migrate(root: Any, url: str) -> None:
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def admin() -> Iterator[str]:
    yield from admin_url()


def _migrated_database(admin: str) -> Iterator[dict[str, str]]:
    name = f"kadr_it_{secrets.token_hex(4)}"
    asyncio.run(provision(admin, name, kadr_roles=True))
    base = admin.rsplit("/", 1)[0].replace("postgresql://", "")
    host = base.split("@", 1)[1]
    owner = f"postgresql+asyncpg://{base}/{name}"
    _migrate(API_ROOT, owner)
    try:
        yield {"owner": owner, "app": f"postgresql+asyncpg://kadr_app:kadr_app@{host}/{name}"}
    finally:
        asyncio.run(drop_database(admin, name))


@pytest.fixture(scope="session")
def database(admin: str) -> Iterator[dict[str, str]]:
    yield from _migrated_database(admin)


@pytest.fixture
def relay_database(admin: str) -> Iterator[dict[str, str]]:
    yield from _migrated_database(admin)


@pytest.fixture(scope="session")
def platform_database(admin: str) -> Iterator[str]:
    name = f"platform_it_{secrets.token_hex(4)}"
    asyncio.run(provision(admin, name, kadr_roles=False))
    base = admin.rsplit("/", 1)[0].replace("postgresql://", "")
    url = f"postgresql+asyncpg://{base}/{name}"
    _migrate(PLATFORM_ROOT, url)
    try:
        yield url
    finally:
        asyncio.run(drop_database(admin, name))


@pytest.fixture(scope="session")
def platform_env(platform_database: str) -> Iterator[dict[str, str]]:
    sink, controller, smtp_port = start_sink()
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    run_id = "r" + secrets.token_hex(3)
    storage = tempfile.mkdtemp(prefix="platform-files-")
    idp = FakeIdp()
    idp_port = free_port()
    idp.base_url = f"http://127.0.0.1:{idp_port}"
    idp_server, idp_thread = serve_in_thread(idp.app(), idp_port)
    fake_product = FakeProduct(platform_url=url)
    product_port = free_port()
    product_server, product_thread = serve_in_thread(fake_product.app(), product_port)
    outside = FakeOutsideMcp()
    outside_port = free_port()
    outside_server, outside_thread = serve_in_thread(outside.app(), outside_port)
    ecosystem_clients = [
        {"id": "pazira", "product": "pazira", "allowed_scopes": []},
        {"id": "fori", "product": "fori", "allowed_scopes": []},
        {"id": "fori-api", "product": "fori", "allowed_scopes": ["kadr.transfers:write"]},
        {"id": "ahanroba-api", "product": "ahanroba", "allowed_scopes": ["kadr.transfers:write"]},
    ]
    clients = (
        [
            {
                "id": cid,
                "name": cid,
                "kind": "service",
                "secret": f"{cid}-dev-secret",
                "product": "kadr",
            }
            for cid in ("kadr", "kadr-intake", "kadr-screening", "kadr-publisher")
        ]
        + [
            {**c, "name": c["id"], "kind": "service", "secret": f"{c['id']}-dev-secret"}
            for c in ecosystem_clients
        ]
        + [
            {
                "id": "kadr-web",
                "name": "Kadr",
                "kind": "web",
                "secret": "kadr-web-dev-secret",
                "product": "kadr",
                "redirect_uris": ["http://localhost:3000/api/auth/callback"],
            }
        ]
    )
    env = {
        "PLATFORM_ENV": "test",
        "PLATFORM_SECRET_KEY": secrets.token_urlsafe(40),
        "PLATFORM_DATABASE_URL": platform_database,
        "PLATFORM_ISSUER": url,
        "PLATFORM_PUBLIC_URL": url,
        "PLATFORM_SMTP_HOST": "127.0.0.1",
        "PLATFORM_SMTP_PORT": str(smtp_port),
        "PLATFORM_SMTP_STARTTLS": "false",
        "PLATFORM_MAIL_FROM": "Resana <no-reply@resana.test>",
        "PLATFORM_INBOUND_DOMAIN": "in.resana.test",
        "PLATFORM_INBOUND_SMTP_HOST": "127.0.0.1",
        "PLATFORM_INBOUND_SMTP_PORT": str(free_port()),
        "PLATFORM_STORAGE_PATH": storage,
        "PLATFORM_CLIENTS": json.dumps(clients),
        "PLATFORM_STAFF_EMAILS": json.dumps([f"admin.{run_id}@resana.example"]),
        "PLATFORM_WEBHOOK_ALLOW_PRIVATE": "true",
        "PLATFORM_LOG_JSON": "false",
        "PLATFORM_LOG_LEVEL": "WARNING",
        "PLATFORM_RATELIMIT_LOGIN_PER_MINUTE": "1000",
        "PLATFORM_SSO": json.dumps(
            {
                "name": "Resana SSO",
                "issuer": idp.base_url,
                "client_id": IDP_CLIENT_ID,
                "client_secret": IDP_CLIENT_SECRET,
                "sync_orgs": True,
                "create_orgs": True,
                "default_role": "viewer",
            }
        ),
    }
    if os.environ.get("OPENROUTER_API_KEY"):
        env.update(live_model_providers())
        env["PLATFORM_LLM_PATIENCE_SECONDS"] = "120"
    os.environ.update(env)
    from kadr_platform.main import create_app as create_platform
    from kadr_platform.settings import Settings, get_settings

    get_settings.cache_clear()
    settings = Settings()
    platform_app = create_platform(settings)
    server, thread = serve_in_thread(platform_app, port)
    env["__url"] = url
    env["__run_id"] = run_id
    os.environ["KADR_TEST_PLATFORM_RUN"] = run_id
    yield {
        **env,
        "__sink": sink,
        "__app": platform_app,
        "__settings": settings,
        "__idp": idp,
        "__product": fake_product,
        "__product_url": f"http://127.0.0.1:{product_port}",
        "__outside": outside,
        "__outside_url": f"http://127.0.0.1:{outside_port}/mcp",
    }
    server.should_exit = True
    thread.join(timeout=5)
    idp_server.should_exit = True
    product_server.should_exit = True
    outside_server.should_exit = True
    idp_thread.join(timeout=5)
    product_thread.join(timeout=5)
    outside_thread.join(timeout=5)
    controller.stop()


@pytest.fixture(scope="session")
async def stack(database: dict[str, str], platform_env: dict[str, Any]) -> AsyncIterator[Stack]:
    from kadr_platform.runtime import Runtime
    from kadr_platform.workers import events as platform_events
    from kadr_platform.workers import inbound

    url = platform_env["__url"]
    env = {
        "KADR_ENV": "test",
        "KADR_DATABASE_URL": database["app"],
        "KADR_MIGRATION_DATABASE_URL": database["owner"],
        "KADR_BUS": "memory",
        "KADR_OIDC_ISSUER": url,
        "KADR_OIDC_JWKS_URL": f"{url}/.well-known/jwks.json",
        "KADR_PLATFORM_API_URL": f"{url}/platform/v1",
        "KADR_PLATFORM_TOKEN_URL": f"{url}/oauth/token",
        "KADR_PLATFORM_AI_TIMEOUT": "240",
        "KADR_CAPTCHA_DIFFICULTY": "4",
        "KADR_LOG_JSON": "false",
        "KADR_LOG_LEVEL": "WARNING",
        "KADR_EMBEDDED_RELAY": "false",
        "KADR_REGISTER_WITH_PLATFORM": "false",
        "KADR_RATELIMIT_WRITE_PER_MINUTE": "5000",
        "KADR_RATELIMIT_READ_PER_MINUTE": "20000",
    }
    os.environ.update(env)
    from kadr_api import security
    from kadr_api import settings as api_settings
    from kadr_api.main import create_app
    from kadr_api.registration import register

    api_settings.get_settings.cache_clear()
    security._jwks.cache_clear()
    prt = Runtime.build(platform_env["__settings"])
    await prt.keys.reload()
    stop = asyncio.Event()
    inbound_task = asyncio.create_task(inbound.serve(prt, stop))
    app = create_app(api_settings.get_settings())
    core = CoreRouter()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with (
            httpx.AsyncClient(
                transport=transport, base_url="http://kadr.test", timeout=300
            ) as client,
            httpx.AsyncClient(timeout=60) as uploads,
        ):
            stack = Stack(
                app=app,
                client=client,
                platform_url=url,
                platform_app=platform_env["__app"],
                prt=prt,
                sink=platform_env["__sink"],
                core=core,
                run_id=platform_env["__run_id"],
                inbound_port=int(platform_env["PLATFORM_INBOUND_SMTP_PORT"]),
            )
            await register(app.state.platform, api_settings.get_settings())
            closers = await wire_workers(stack, transport, uploads)
            app.state.bus.subscribe(
                ["kadr.job", "kadr.application", "kadr.candidate", "kadr.offer", "kadr.interview"],
                lambda topic, event: platform_events.handle(prt, topic, event),
            )
            await build_people(stack)
            yield stack
            for closer in closers:
                await closer()
    stop.set()
    await asyncio.gather(inbound_task, return_exceptions=True)
    await prt.stop()


async def build_people(stack: Stack) -> None:
    admin = await stack.signup(
        "admin", "Resana Admin", email_address=f"admin.{stack.run_id}@resana.example"
    )
    owner_name, _ = PERSONAS["negar"]
    owner = await stack.signup("negar", owner_name)
    stack.org = await stack.create_org(owner, "DigiNow", "DigiNow")
    assert admin.id
    await stack.staff_set_plan(stack.org, "kadr-enterprise")
    await stack.verify_company(owner, stack.org)
    for key, (name, role) in PERSONAS.items():
        if key != "negar":
            await stack.invite(owner, stack.org, key, name, role)
    parisa = await stack.signup("parisa", "Parisa Moradi")
    stack.other_org = await stack.create_org(parisa, "پارسیان‌تک", "ParsianTech")
    await stack.settle()


async def wire_workers(
    stack: Stack, transport: httpx.ASGITransport, uploads: httpx.AsyncClient
) -> list[Any]:
    from kadr_common.events import CORE_TOPICS
    from kadr_common.internal import InternalClient
    from kadr_common.platform import PlatformClient
    from kadr_intake.handler import TOPICS as INTAKE_TOPICS
    from kadr_intake.handler import Intake
    from kadr_publisher.handler import TOPICS as PUBLISHER_TOPICS
    from kadr_publisher.handler import Publisher
    from kadr_screening.handler import TOPICS as SCREENING_TOPICS
    from kadr_screening.handler import Screening

    closers: list[Any] = []

    def platform_for(name: str) -> PlatformClient:
        client = PlatformClient(
            f"{stack.platform_url}/platform/v1",
            client_id=name,
            client_secret=f"{name}-dev-secret",
            token_url=f"{stack.platform_url}/oauth/token",
            retries=0,
            ai_timeout=240,
        )
        closers.append(client.aclose)
        return client

    def internal_for(platform: PlatformClient) -> InternalClient:
        client = InternalClient("http://kadr.test", platform, transport=transport)
        closers.append(client.__aexit__)
        return client

    intake_platform = platform_for("kadr-intake")
    screening_platform = platform_for("kadr-screening")
    publisher_platform = platform_for("kadr-publisher")
    intake = Intake(intake_platform, internal_for(intake_platform), uploads)
    screening = Screening(screening_platform, internal_for(screening_platform))
    publisher = Publisher(publisher_platform, internal_for(publisher_platform), backoff=0.01)
    stack.workers = {"intake": intake, "screening": screening, "publisher": publisher}
    bus = stack.app.state.bus
    for topics, handler in (
        (INTAKE_TOPICS, intake),
        (SCREENING_TOPICS, screening),
        (PUBLISHER_TOPICS, publisher),
    ):
        for topic in topics:
            if topic in CORE_TOPICS.values():
                stack.core.subscribe([topic], handler)
            else:
                bus.subscribe([topic], handler)
    return closers


@pytest.fixture
def factory(stack: Stack) -> Factory:
    return Factory(stack)


@pytest.fixture(scope="session")
def providers() -> Iterator[tuple[FakeProviders, str]]:
    fake = FakeProviders()
    port = free_port()
    server, thread = serve_in_thread(fake.app(), port)
    yield fake, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
async def desk(
    stack: Stack,
    platform_env: dict[str, Any],
    providers: tuple[FakeProviders, str],
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[Desk]:
    from kadr_platform.api import v1_hub
    from kadr_platform.integrations import base
    from kadr_platform.integrations.providers import meta

    fake, origin = providers
    fake.reset()
    rt = platform_env["__app"].state.rt
    monkeypatch.setattr(rt.settings, "integration_urls", fake.urls(origin))
    monkeypatch.setattr(rt.settings, "integration_apps", {})
    monkeypatch.setattr(base, "BACKOFF", [0.0, 0.0])
    monkeypatch.setattr(meta, "POLL", [0.0, 0.0, 0.0])
    monkeypatch.setattr(v1_hub, "PUBLIC_PER_MINUTE", 100_000)
    made = Desk(stack=stack, fake=fake, origin=origin, rt=rt)
    yield made
    await made.close()
