from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
import pytest
from api_harness import AGENT_REDIRECT, CSRF, WEB_REDIRECT, Stack, pkce

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

WEB = ("kadr-web", "kadr-web-dev-secret")


def authorize_query(client_id: str, redirect: str, scope: str, **extra: str) -> tuple[str, str]:
    verifier, challenge = pkce()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect,
            "scope": scope,
            "state": "edge",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            **extra,
        }
    )
    return query, verifier


def code_from(res: httpx.Response) -> str:
    assert res.status_code == 303, res.text[:300]
    return parse_qs(urlsplit(res.headers["location"]).query)["code"][0]


async def test_token_endpoint_refuses_wrong_clients_and_codes(stack: Stack) -> None:
    sara = stack.people["sara"]
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        res = await http.post(
            "/oauth/token", data={"grant_type": "client_credentials"}, auth=("ghost", "nope")
        )
        assert res.status_code == 401
        assert res.json()["error"] == "invalid_client"
        res = await http.post(
            "/oauth/token", data={"grant_type": "client_credentials", "client_id": "kadr-web"}
        )
        assert res.status_code == 401
        agent = await stack.register_agent()
        res = await http.post(
            "/oauth/token", data={"grant_type": "client_credentials", "client_id": agent}
        )
        assert res.json()["error"] == "unauthorized_client"
        res = await http.post(
            "/oauth/token",
            data={"grant_type": "authorization_code", "code": "nope", "redirect_uri": WEB_REDIRECT},
            auth=WEB,
        )
        assert res.json()["error"] == "invalid_grant"
        res = await http.post(
            "/oauth/token", data={"grant_type": "refresh_token", "refresh_token": "nope"}, auth=WEB
        )
        assert res.json()["error"] == "invalid_grant"

        query, verifier = authorize_query(
            "kadr-web", WEB_REDIRECT, "profile kadr.jobs:read", nonce="n-123"
        )
        code = code_from(await sara.browser.get(f"/oauth/authorize?{query}"))
        res = await http.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "http://localhost:3000/elsewhere",
                "code_verifier": verifier,
            },
            auth=WEB,
        )
        assert res.json()["error"] == "invalid_grant"
        code = code_from(await sara.browser.get(f"/oauth/authorize?{query}"))
        res = await http.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": WEB_REDIRECT,
                "code_verifier": verifier,
            },
            auth=WEB,
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert "openid" in body["scope"].split()
        claims = jwt.decode(body["id_token"], options={"verify_signature": False})
        assert claims["nonce"] == "n-123"
        assert claims["sid"]


async def test_authorize_redirect_rules_and_growing_consent(stack: Stack) -> None:
    sara = stack.people["sara"]
    for extra, redirect in (
        ({}, "https://evil.example/callback"),
        ({"response_type": "token"}, WEB_REDIRECT),
        ({"code_challenge_method": "plain"}, WEB_REDIRECT),
    ):
        query, _ = authorize_query("kadr-web", redirect, "openid", **extra)
        res = await sara.browser.get(f"/oauth/authorize?{query}")
        assert res.status_code == 400, extra

    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        res = await http.post(
            "/oauth/register",
            json={
                "client_name": "Loopback Tool",
                "redirect_uris": [AGENT_REDIRECT],
                "token_endpoint_auth_method": "none",
            },
        )
        assert res.status_code == 201, res.text
        tool = res.json()["client_id"]

    other_port = "http://127.0.0.1:40123/callback"
    query, _ = authorize_query(tool, other_port, "openid kadr.jobs:read")
    page = await sara.browser.get(f"/oauth/authorize?{query}")
    assert page.status_code == 200
    assert "Loopback Tool" in page.text
    res = await sara.browser.post(
        "/oauth/consent",
        data={"query": query, "decision": "allow", "csrf": CSRF.search(page.text).group(1)},
    )
    assert res.headers["location"].startswith(other_port)
    code_from(res)
    again, _ = authorize_query(tool, AGENT_REDIRECT, "openid kadr.jobs:read")
    assert (await sara.browser.get(f"/oauth/authorize?{again}")).status_code == 303
    wider, _ = authorize_query(tool, AGENT_REDIRECT, "openid kadr.jobs:read kadr.reports:read")
    page = await sara.browser.get(f"/oauth/authorize?{wider}")
    assert page.status_code == 200
    res = await sara.browser.post(
        "/oauth/consent",
        data={"query": wider, "decision": "allow", "csrf": CSRF.search(page.text).group(1)},
    )
    code_from(res)
    assert (await sara.browser.get(f"/oauth/authorize?{wider}")).status_code == 303
    wrong_host, _ = authorize_query(tool, "http://127.0.0.1:33418/elsewhere", "openid")
    assert (await sara.browser.get(f"/oauth/authorize?{wrong_host}")).status_code == 400


async def test_dynamic_registration_checks_metadata(stack: Stack) -> None:
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        for metadata in (
            {"redirect_uris": ["https://tool.example/cb#frag"]},
            {"redirect_uris": ["tool.example/cb"]},
            {"redirect_uris": ["http://tool.example/cb"]},
            {"redirect_uris": [AGENT_REDIRECT], "token_endpoint_auth_method": "private_key_jwt"},
        ):
            res = await http.post("/oauth/register", json={"client_name": "Bad", **metadata})
            assert res.status_code == 400, metadata
        res = await http.post(
            "/oauth/register",
            json={
                "client_name": "Server Tool",
                "redirect_uris": ["https://tool.example/callback", "http://localhost:8765/cb"],
                "token_endpoint_auth_method": "client_secret_basic",
                "scope": "openid kadr.jobs:read",
            },
        )
        assert res.status_code == 201, res.text
        body = res.json()
        assert body["client_secret"]
        assert body["client_secret_expires_at"] == 0
        assert body["scope"] == "openid kadr.jobs:read"
        res = await http.post(
            "/oauth/token",
            data={"grant_type": "client_credentials"},
            auth=(body["client_id"], "wrong-secret"),
        )
        assert res.status_code == 401
        res = await http.post(
            "/oauth/revoke", data={"token": "unknown"}, auth=(body["client_id"], "wrong")
        )
        assert res.status_code == 401
        res = await http.post(
            "/oauth/revoke",
            data={"token": "unknown"},
            auth=(body["client_id"], body["client_secret"]),
        )
        assert res.status_code == 200
