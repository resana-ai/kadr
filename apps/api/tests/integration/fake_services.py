import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from jwt.algorithms import RSAAlgorithm

IDP_CLIENT_ID = "resana-core"
IDP_CLIENT_SECRET = "resana-core-sso-test-secret"


@dataclass
class FakeIdp:
    base_url: str = ""
    next_claims: dict[str, Any] = field(default_factory=dict)
    codes: dict[str, dict[str, Any]] = field(default_factory=dict)
    logouts: list[dict[str, str]] = field(default_factory=list)
    key: rsa.RSAPrivateKey = field(
        default_factory=lambda: rsa.generate_private_key(public_exponent=65537, key_size=2048)
    )

    def jwks(self) -> dict[str, Any]:
        public = RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        return {"keys": [{**public, "kid": "fake-idp", "use": "sig", "alg": "RS256"}]}

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/.well-known/openid-configuration")
        async def discovery() -> dict[str, Any]:
            return {
                "issuer": self.base_url,
                "authorization_endpoint": f"{self.base_url}/auth",
                "token_endpoint": f"{self.base_url}/token",
                "jwks_uri": f"{self.base_url}/jwks",
                "end_session_endpoint": f"{self.base_url}/logout",
            }

        @app.get("/jwks")
        async def jwks() -> dict[str, Any]:
            return self.jwks()

        @app.get("/auth")
        async def authorize(request: Request) -> RedirectResponse:
            params = dict(request.query_params)
            assert params["client_id"] == IDP_CLIENT_ID
            assert params["code_challenge_method"] == "S256"
            code = secrets.token_urlsafe(16)
            self.codes[code] = {
                "claims": dict(self.next_claims),
                "nonce": params["nonce"],
                "challenge": params["code_challenge"],
                "redirect_uri": params["redirect_uri"],
            }
            target = (
                f"{params['redirect_uri']}?{urlencode({'code': code, 'state': params['state']})}"
            )
            return RedirectResponse(target, status_code=302)

        @app.post("/token")
        async def token(
            request: Request,
            grant_type: Annotated[str, Form()],
            code: Annotated[str, Form()],
            redirect_uri: Annotated[str, Form()],
            code_verifier: Annotated[str, Form()],
        ) -> JSONResponse:
            basic = request.headers.get("authorization", "")
            expected = base64.b64encode(f"{IDP_CLIENT_ID}:{IDP_CLIENT_SECRET}".encode()).decode()
            if basic != f"Basic {expected}" or grant_type != "authorization_code":
                return JSONResponse({"error": "invalid_client"}, status_code=401)
            saved = self.codes.pop(code, None)
            if saved is None or saved["redirect_uri"] != redirect_uri:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            digest = hashlib.sha256(code_verifier.encode()).digest()
            if base64.urlsafe_b64encode(digest).decode().rstrip("=") != saved["challenge"]:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            now = int(time.time())
            claims = {
                "iss": self.base_url,
                "aud": IDP_CLIENT_ID,
                "iat": now,
                "exp": now + 300,
                "nonce": saved["nonce"],
                **saved["claims"],
            }
            id_token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "fake-idp"})
            return JSONResponse(
                {"access_token": "opaque", "id_token": id_token, "token_type": "Bearer"}
            )

        @app.get("/logout")
        async def logout(request: Request) -> RedirectResponse:
            params = dict(request.query_params)
            self.logouts.append(params)
            return RedirectResponse(params["post_logout_redirect_uri"], status_code=302)

        return app


MCP_TOOLS: dict[str, dict[str, Any]] = {
    "list_jobs": {"type": "object", "properties": {"status": {"type": "string"}}},
    "create_job": {
        "type": "object",
        "properties": {"title": {"type": "string"}, "city": {"type": "string"}},
        "required": ["title"],
    },
    "publish_job": {
        "type": "object",
        "properties": {"job_id": {"type": "string"}},
        "required": ["job_id"],
    },
    "reject_candidate": {
        "type": "object",
        "properties": {"application_id": {"type": "string"}},
        "required": ["application_id"],
    },
    "list_applicants": {
        "type": "object",
        "properties": {
            "stage": {"type": "string", "enum": ["new", "screen"]},
            "limit": {"type": "integer", "maximum": 100},
            "cursor": {"type": "string"},
        },
    },
}
APPLICANTS = 230


def applicants_page(arguments: dict[str, Any]) -> dict[str, Any]:
    limit = int(arguments.get("limit") or 50)
    start = int(arguments.get("cursor") or 0)
    stage = arguments.get("stage")
    rows = [
        {
            "id": f"app_{i:03d}",
            "name": f"Applicant {i}",
            "stage": "new" if i % 2 else "screen",
            "applied_at": f"2026-11-0{1 + i % 7}T09:30:00Z",
            "score": i % 100,
            "job": {"id": "job_fake_1", "title": "Backend developer"},
        }
        for i in range(start, min(start + limit, APPLICANTS))
    ]
    following = start + limit
    return {
        "items": [r for r in rows if not stage or r["stage"] == stage],
        "next_cursor": str(following) if following < APPLICANTS else None,
    }


@dataclass
class FakeProduct:
    platform_url: str
    product: str = "fori"
    hires: dict[str, dict[str, Any]] = field(default_factory=dict)
    seen: list[dict[str, Any]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def verify(self, request: Request, scope: str) -> dict[str, Any] | None:
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return None
        async with httpx.AsyncClient(base_url=self.platform_url) as client:
            keys = jwt.PyJWKSet.from_dict((await client.get("/.well-known/jwks.json")).json())
        token = header[7:]
        kid = jwt.get_unverified_header(token).get("kid")
        key = next(k for k in keys.keys if k.key_id == kid)
        claims: dict[str, Any] = jwt.decode(
            token, key.key, algorithms=["RS256"], audience=self.product, issuer=self.platform_url
        )
        if scope not in str(claims.get("scope", "")).split():
            return None
        return claims

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/internal/v1/hires/{ref}")
        async def hire(ref: str, request: Request) -> JSONResponse:
            claims = await self.verify(request, f"{self.product}.handoffs:read")
            if claims is None:
                return JSONResponse({"title": "forbidden"}, status_code=403)
            self.seen.append({"ref": ref, "org": request.headers.get("x-resana-org"), **claims})
            found = self.hires.get(ref)
            if found is None:
                return JSONResponse({"title": "not found"}, status_code=404)
            return JSONResponse(found)

        @app.post("/mcp/")
        async def mcp(request: Request) -> JSONResponse:
            claims = await self.verify(request, f"{self.product}.jobs:read")
            if claims is None:
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            body = await request.json()
            ident = body.get("id")
            if body.get("method") == "tools/list":
                tools = [
                    {
                        "name": name,
                        "description": f"{name} of {self.product}",
                        "inputSchema": schema,
                    }
                    for name, schema in MCP_TOOLS.items()
                ]
                return JSONResponse({"jsonrpc": "2.0", "id": ident, "result": {"tools": tools}})
            name = body["params"]["name"]
            arguments = body["params"].get("arguments") or {}
            self.calls.append(
                {
                    "tool": name,
                    "arguments": arguments,
                    "org": request.headers.get("x-resana-org"),
                    "claims": claims,
                }
            )
            result: dict[str, Any] = {
                "list_applicants": applicants_page(arguments),
                "list_jobs": {"items": [{"id": "job_fake_1", "title": "Backend developer"}]},
                "create_job": {"id": "job_fake_2", "status": "draft"},
                "publish_job": {"publications": [{"channel": "careers", "status": "live"}]},
                "reject_candidate": {
                    "status": "requires_human",
                    "confirm_url": f"http://{self.product}.localhost/approvals?focus=drf_1",
                },
            }[name]
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": ident,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result)}],
                        "structuredContent": result,
                        "isError": False,
                    },
                }
            )

        @app.post("/internal/v1/handoffs")
        async def handoff(request: Request) -> JSONResponse:
            claims = await self.verify(request, f"{self.product}.handoffs:write")
            if claims is None:
                return JSONResponse({"title": "forbidden"}, status_code=403)
            body = await request.json()
            self.seen.append({"handoff": body, **claims})
            return JSONResponse(
                {"redirect_url": f"http://{self.product}.localhost/import/hof_1"}, status_code=201
            )

        return app


OUTSIDE_KEY = "outside-key-for-tests"
OUTSIDE_TOOLS: list[dict[str, Any]] = [
    {
        "name": "lookup_salary",
        "description": "Median pay for a role in a city",
        "inputSchema": {
            "type": "object",
            "properties": {"role": {"type": "string"}, "city": {"type": "string"}},
            "required": ["role"],
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "postMessage",
        "description": "Post a message to the team channel",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {"name": "bad name!", "description": "never listed", "inputSchema": {"type": "object"}},
]


@dataclass
class FakeOutsideMcp:
    calls: list[dict[str, Any]] = field(default_factory=list)
    sessions: list[str] = field(default_factory=list)
    initialized: int = 0
    down: bool = False

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.post("/mcp")
        async def mcp(request: Request) -> JSONResponse:
            if self.down:
                return JSONResponse({"error": "down"}, status_code=503)
            if request.headers.get("x-api-key") != OUTSIDE_KEY:
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            body = await request.json()
            ident = body.get("id")
            method = body.get("method")
            if method == "initialize":
                session = secrets.token_hex(8)
                self.sessions.append(session)
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": ident,
                        "result": {
                            "protocolVersion": "2025-06-18",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "outside", "version": "1"},
                        },
                    },
                    headers={"Mcp-Session-Id": session},
                )
            if request.headers.get("mcp-session-id") not in self.sessions:
                return JSONResponse({"error": "no session"}, status_code=400)
            if method == "notifications/initialized":
                self.initialized += 1
                return JSONResponse({}, status_code=202)
            if method == "tools/list":
                return JSONResponse(
                    {"jsonrpc": "2.0", "id": ident, "result": {"tools": OUTSIDE_TOOLS}}
                )
            name = body["params"]["name"]
            arguments = body["params"].get("arguments") or {}
            self.calls.append({"tool": name, "arguments": arguments})
            if name == "lookup_salary":
                result: dict[str, Any] = {"role": arguments.get("role"), "median_toman": 48_000_000}
            else:
                result = {"posted": True, "id": "msg_1"}
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": ident,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result)}],
                        "structuredContent": result,
                        "isError": False,
                    },
                }
            )

        return app
