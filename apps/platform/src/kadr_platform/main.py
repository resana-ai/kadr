import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import structlog
import yaml
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from kadr_common.bus import Publisher
from kadr_common.telemetry import setup_logging, setup_tracing
from kadr_platform.api import (
    a2a,
    oidc,
    v1_assist,
    v1_companion,
    v1_copilot,
    v1_ecosystem,
    v1_exports,
    v1_hub,
    v1_identity,
    v1_insights,
    v1_integrations,
    v1_services,
    v1_team,
    v1_workspace,
)
from kadr_platform.errors import ProblemError, problem_handler
from kadr_platform.i18n import Translator
from kadr_platform.runtime import Runtime
from kadr_platform.services import ai, oauth
from kadr_platform.settings import Settings, get_settings
from kadr_platform.templating import web_env
from kadr_platform.web import (
    routes_account,
    routes_admin,
    routes_auth,
    routes_companion,
    routes_copilot,
    routes_exports,
    routes_insights,
    routes_market,
    routes_org,
    routes_sso,
    routes_team,
)
from kadr_platform.web.core import SignInRequiredError, locale_for
from kadr_platform.workers import runner

log = structlog.get_logger(__name__)

ROOT = Path(__file__).resolve().parent
PROMPTS = ROOT.parent.parent / "prompts"
JSON_PREFIXES = (
    "/platform/",
    "/oauth/token",
    "/oauth/register",
    "/oauth/revoke",
    "/oauth/userinfo",
    "/.well-known",
)


async def register_platform_prompts(rt: Runtime) -> None:
    directory = Path(rt.settings.prompts_dir) if rt.settings.prompts_dir else PROMPTS
    if not directory.exists():
        return
    async with rt.sessionmaker() as session, session.begin():
        for path in sorted(directory.glob("*.yaml")):
            spec = yaml.safe_load(path.read_text(encoding="utf-8"))
            await ai.register_prompt(
                session,
                product="platform",
                prompt_id=str(spec["id"]),
                spec={
                    "title": spec["title"],
                    "system": spec["system"],
                    "user": spec["user"],
                    "output_schema": spec["output_schema"],
                    "params": spec.get("params") or {},
                },
                registered_by="platform",
            )


async def bootstrap(rt: Runtime) -> None:
    async with rt.sessionmaker() as session, session.begin():
        await oauth.bootstrap_clients(session, rt.settings.clients)
    await register_platform_prompts(rt)


def _is_json(request: Request) -> bool:
    path = request.url.path
    return path.startswith(JSON_PREFIXES) or "application/json" in request.headers.get("accept", "")


async def _problem(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, ProblemError):
        raise exc
    if _is_json(request):
        return await problem_handler(request, exc)
    t = Translator(locale_for(request))
    key = f"errors.{exc.code}"
    html = web_env.get_template("error.html").render(
        t=t,
        lang=t.locale,
        dir=t.dir,
        user=None,
        avatar=None,
        csrf="",
        brand=t("brand"),
        path=request.url.path,
        lang_fa="?lang=fa",
        lang_en="?lang=en",
        is_dev=False,
        title=t("errors.generic_title"),
        message=t(key) if t.has(key) else exc.detail,
    )
    return Response(html, status_code=exc.status, media_type="text/html")


async def _sign_in(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, SignInRequiredError):
        raise exc
    return RedirectResponse(f"/signin?{urlencode({'next': exc.next_url})}", status_code=303)


def create_app(
    settings: Settings | None = None,
    *,
    publisher: Publisher | None = None,
    runtime: Runtime | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        setup_logging("resana-platform", settings.log_level, json=settings.log_json)
        rt = runtime or Runtime.build(settings, publisher=publisher)
        app.state.rt = rt
        background: list[asyncio.Task[Any]] = []
        if runtime is None:
            await rt.start()
        await bootstrap(rt)
        if settings.workers_embedded and runtime is None:
            background.append(asyncio.create_task(runner.run(rt, port=8019, inbound_smtp=True)))
        try:
            yield
        finally:
            for task in background:
                task.cancel()
            await asyncio.gather(*background, return_exceptions=True)
            if runtime is None and not background:
                await rt.stop()

    app = FastAPI(
        title="Resana platform",
        summary="Identity, organizations, billing, consent, communications, files, documents, AI and integrations.",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Resana-Org", "Idempotency-Key"],
            allow_credentials=False,
        )
    app.add_exception_handler(ProblemError, _problem)
    app.add_exception_handler(SignInRequiredError, _sign_in)
    app.mount("/static", StaticFiles(directory=ROOT / "web" / "static"), name="static")
    for router in (
        oidc.router,
        v1_identity.router,
        v1_ecosystem.router,
        v1_services.router,
        v1_integrations.router,
        v1_copilot.router,
        v1_copilot.mcp_router,
        v1_assist.router,
        v1_companion.router,
        v1_hub.router,
        v1_team.router,
        v1_exports.router,
        v1_workspace.router,
        v1_insights.router,
        a2a.router,
        routes_auth.router,
        routes_sso.router,
        routes_account.router,
        routes_companion.router,
        routes_org.router,
        routes_admin.router,
        routes_market.router,
        routes_copilot.router,
        routes_team.router,
        routes_exports.router,
        routes_insights.router,
    ):
        app.include_router(router)
    if settings.otel_endpoint:
        setup_tracing("resana-core", settings.otel_endpoint)
        FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz,readyz,metrics,static")
        HTTPXClientInstrumentor().instrument()

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz(request: Request) -> JSONResponse:
        rt: Runtime = request.app.state.rt
        checks: dict[str, bool] = {}
        try:
            async with rt.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            checks["database"] = True
        except Exception:
            checks["database"] = False
        checks["storage"] = await rt.storage.ready()
        ok = all(checks.values())
        return JSONResponse(
            {"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503
        )

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> RedirectResponse:
        return RedirectResponse("/static/img/resana-favicon.svg", status_code=301)

    return app
