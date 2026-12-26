import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from kadr_api.middleware import RateLimiter, RateLimitMiddleware, client_ip, public_limits
from kadr_api.settings import Settings, get_settings


def request(peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded is not None else []
    return Request({"type": "http", "headers": headers, "client": (peer, 40000)})


def test_public_clients_cannot_spoof_their_address() -> None:
    assert client_ip(request("203.0.113.7", "1.1.1.1")) == "203.0.113.7"


def test_trusted_proxies_pass_the_real_client_through() -> None:
    assert client_ip(request("10.2.0.4", "198.51.100.9")) == "198.51.100.9"
    assert client_ip(request("10.2.0.4", "1.1.1.1, 198.51.100.9")) == "198.51.100.9"
    assert client_ip(request("172.18.0.5", "198.51.100.9, 10.2.0.7")) == "198.51.100.9"


def test_internal_traffic_without_a_chain_keeps_the_peer() -> None:
    assert client_ip(request("10.2.0.4")) == "10.2.0.4"
    assert client_ip(request("10.2.0.4", "10.9.9.9, 10.2.0.8")) == "10.9.9.9"
    assert client_ip(request("10.2.0.4", "not-an-ip")) == "not-an-ip"


def test_public_limits_follow_settings() -> None:
    settings = Settings(
        ratelimit_apply_per_minute=50,
        ratelimit_uploads_per_apply=3,
        ratelimit_portal_links_per_hour=7,
        ratelimit_public_read_per_minute=99,
    )
    limits = {limit.name: limit for _, _, _, limit in public_limits(settings)}
    assert limits["apply"].limit == 50
    assert limits["uploads"].limit == 150
    assert (limits["portal_links_ip"].limit, limits["portal_links_ip"].window) == (7, 3600)
    assert limits["public_read"].limit == 99


@pytest.mark.anyio
async def test_interactive_ai_routes_have_their_own_budget() -> None:
    app = FastAPI()
    app.state.ratelimiter = RateLimiter()
    app.add_middleware(RateLimitMiddleware)

    @app.post("/v1/jobs/{job_id}/ai-draft")
    async def draft(job_id: str) -> dict[str, str]:
        return {"job": job_id}

    @app.post("/v1/jobs/{job_id}/notes")
    async def note(job_id: str) -> dict[str, str]:
        return {"job": job_id}

    limit = get_settings().ratelimit_ai_per_minute
    headers = {"Authorization": "Bearer someone"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        codes = [
            (await client.post("/v1/jobs/j1/ai-draft", headers=headers)).status_code
            for _ in range(limit + 1)
        ]
        assert codes[:limit] == [200] * limit
        assert codes[-1] == 429
        assert (await client.post("/v1/jobs/j1/notes", headers=headers)).status_code == 200
