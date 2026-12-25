import base64
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

TOKENS = {
    "linkedin": "li-access-1",
    "github": "gh-access-1",
    "google": "goog-access-1",
}


@dataclass
class Seen:
    method: str
    path: str
    raw: str
    headers: dict[str, str]
    query: dict[str, str]
    json: Any
    form: dict[str, str]


@dataclass
class FakeProviders:
    seen: list[Seen] = field(default_factory=list)
    failures: dict[str, list[int]] = field(default_factory=dict)
    replies: dict[str, Any] = field(default_factory=dict)
    containers: dict[str, list[str]] = field(default_factory=dict)
    events: dict[str, dict[str, Any]] = field(default_factory=dict)

    def calls(self, path: str) -> list[Seen]:
        return [s for s in self.seen if s.path == path or s.path.startswith(f"{path}?")]

    def last(self, path: str) -> Seen:
        return self.calls(path)[-1]

    def reset(self) -> None:
        self.seen.clear()
        self.failures.clear()
        self.replies.clear()
        self.containers.clear()
        self.events.clear()

    def urls(self, base: str) -> dict[str, str]:
        return {
            "linkedin.api": f"{base}/linkedin",
            "linkedin.authorize": f"{base}/linkedin/oauth/authorize",
            "linkedin.token": f"{base}/linkedin/oauth/token",
            "github.api": f"{base}/github",
            "github.authorize": f"{base}/github/login/oauth/authorize",
            "github.token": f"{base}/github/login/oauth/access_token",
            "google.calendar": f"{base}/google/calendar/v3",
            "google.gmail": f"{base}/google/gmail/v1",
            "google.userinfo": f"{base}/google/userinfo",
            "google.authorize": f"{base}/google/o/oauth2/v2/auth",
            "google.token": f"{base}/google/token",
            "telegram.api": f"{base}/telegram",
            "bale.api": f"{base}/bale",
            "rubika.api": f"{base}/rubika/v3",
            "eitaa.api": f"{base}/eitaa",
            "instagram.api": f"{base}/instagram/v27.0",
            "whatsapp.api": f"{base}/whatsapp/v21.0",
            "slack.hosts": "127.0.0.1",
            "teams.hosts": "127.0.0.1",
            "zoom.api": f"{base}/zoom/v2",
            "zoom.auth": f"{base}/zoom",
            "skyroom.api": f"{base}/skyroom/api",
        }

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.api_route("/{path:path}", methods=["GET", "POST", "DELETE", "PATCH", "PUT"])
        async def any_route(path: str, request: Request) -> Response:
            raw = await request.body()
            kind = request.headers.get("content-type", "")
            body: Any = None
            form: dict[str, str] = {}
            if raw and "json" in kind:
                body = json.loads(raw)
            elif raw and "form" in kind:
                form = dict(parse_qsl(raw.decode()))
            seen = Seen(
                method=request.method,
                path=f"/{path}",
                raw=request.scope.get("raw_path", b"").decode().split("?")[0],
                headers={k.lower(): v for k, v in request.headers.items()},
                query=dict(request.query_params),
                json=body,
                form=form,
            )
            self.seen.append(seen)
            queued = self.failures.get(seen.path)
            if queued:
                status = queued.pop(0)
                headers = {"Retry-After": "0"} if status == 429 else {}
                return JSONResponse({"message": f"failed with {status}"}, status, headers=headers)
            return self.answer(seen)

        return app

    def answer(self, seen: Seen) -> Response:
        path = seen.path
        if path in self.replies:
            reply = self.replies[path]
            if isinstance(reply, Response):
                return reply
            return JSONResponse(reply)
        parts = path.strip("/").split("/")
        handler = getattr(self, f"_{parts[0]}", None)
        if handler is None:
            return JSONResponse({"message": "no such fake"}, 404)
        answer: Response = handler(seen, parts[1:])
        return answer

    def _bearer(self, seen: Seen, token: str) -> bool:
        return seen.headers.get("authorization") == f"Bearer {token}"

    def _token(self, provider: str, seen: Seen) -> Response:
        if seen.form.get("grant_type") == "refresh_token":
            return JSONResponse(
                {"access_token": f"{TOKENS[provider]}-refreshed", "expires_in": 3600}
            )
        if seen.form.get("code") != "good-code":
            return JSONResponse({"error": "invalid_grant", "error_description": "bad code"}, 400)
        return JSONResponse(
            {
                "access_token": TOKENS[provider],
                "refresh_token": f"{provider}-refresh-1",
                "expires_in": 3600,
                "scope": "openid profile email",
                "token_type": "Bearer",
            }
        )

    def _linkedin(self, seen: Seen, rest: list[str]) -> Response:
        if rest[:2] == ["oauth", "token"]:
            return self._token("linkedin", seen)
        if not seen.headers.get("authorization", "").startswith("Bearer li-access-1"):
            return JSONResponse({"message": "Invalid access token", "status": 401}, 401)
        if rest == ["v2", "userinfo"]:
            return JSONResponse(
                {
                    "sub": "li_782bbtaQ",
                    "name": "Sara Rezaei",
                    "given_name": "Sara",
                    "family_name": "Rezaei",
                    "email": "sara@diginow.example",
                    "email_verified": True,
                    "picture": "https://media.example/sara.jpg",
                    "locale": {"country": "IR", "language": "fa"},
                }
            )
        if rest == ["rest", "posts"] and seen.method == "POST":
            return Response(status_code=201, headers={"x-restli-id": "urn:li:share:7001"})
        if rest[:2] == ["rest", "posts"] and seen.method == "DELETE":
            return Response(status_code=204)
        return JSONResponse({"message": "not found"}, 404)

    def _github(self, seen: Seen, rest: list[str]) -> Response:
        if rest == ["login", "oauth", "access_token"]:
            return self._token("github", seen)
        if rest == ["rate_limit"]:
            return JSONResponse({"rate": {"limit": 60, "remaining": 59}})
        if rest == ["user"]:
            if not self._bearer(seen, TOKENS["github"]):
                return JSONResponse({"message": "Bad credentials"}, 401)
            return JSONResponse(self._octocat("sara-dev"))
        if rest[:1] == ["users"] and len(rest) == 2:
            if rest[1] == "ghost":
                return JSONResponse({"message": "Not Found"}, 404)
            return JSONResponse(self._octocat(rest[1]))
        if rest[:1] == ["users"] and rest[2:] == ["repos"]:
            return JSONResponse(
                [
                    self._repo("ledger", "Go", 120, "2026-11-01T10:00:00Z"),
                    self._repo("queue", "Go", 40, "2026-10-12T10:00:00Z"),
                    self._repo("notes", "Python", 5, "2025-01-02T10:00:00Z"),
                    self._repo("dotfiles", None, 0, "2024-05-05T10:00:00Z"),
                    {**self._repo("linux", "C", 9000, "2026-11-02T10:00:00Z"), "fork": True},
                ]
            )
        return JSONResponse({"message": "Not Found"}, 404)

    def _octocat(self, login: str) -> dict[str, Any]:
        return {
            "id": 583231,
            "login": login,
            "name": "Sara Rezaei",
            "email": None,
            "company": "DigiNow",
            "location": "Tehran",
            "bio": "Backend engineer",
            "public_repos": 5,
            "followers": 310,
            "created_at": "2015-03-04T05:06:07Z",
            "avatar_url": "https://avatars.example/583231",
            "html_url": f"https://github.com/{login}",
        }

    def _repo(self, name: str, language: str | None, stars: int, pushed: str) -> dict[str, Any]:
        return {
            "name": name,
            "html_url": f"https://github.com/sara-dev/{name}",
            "description": f"The {name} project",
            "language": language,
            "stargazers_count": stars,
            "pushed_at": pushed,
            "fork": False,
        }

    def _google(self, seen: Seen, rest: list[str]) -> Response:
        if rest == ["token"]:
            return self._token("google", seen)
        if not seen.headers.get("authorization", "").startswith("Bearer goog-access-1"):
            return JSONResponse({"error": {"code": 401, "message": "Invalid Credentials"}}, 401)
        if rest == ["userinfo"]:
            return JSONResponse(
                {
                    "sub": "1092384756",
                    "name": "Sara Rezaei",
                    "given_name": "Sara",
                    "family_name": "Rezaei",
                    "email": "sara@diginow.example",
                    "email_verified": True,
                    "picture": "https://lh3.example/sara",
                }
            )
        if rest == ["calendar", "v3", "freeBusy"]:
            return JSONResponse(
                {
                    "calendars": {
                        item["id"]: {
                            "busy": [
                                {"start": "2026-11-20T09:00:00Z", "end": "2026-11-20T10:00:00Z"}
                            ]
                        }
                        for item in seen.json["items"]
                    }
                }
            )
        if rest[:3] == ["calendar", "v3", "calendars"] and seen.method == "POST":
            event_id = str(seen.json.get("id") or f"evt_{len(self.events) + 1}")
            if event_id in self.events:
                return JSONResponse(
                    {"error": {"code": 409, "message": "The requested identifier already exists."}},
                    409,
                )
            self.events[event_id] = {
                "id": event_id,
                "status": "confirmed",
                "htmlLink": f"https://calendar.google.com/event?eid={event_id}",
                "hangoutLink": "https://meet.google.com/abc-defg-hij"
                if "conferenceData" in seen.json
                else None,
            }
            return JSONResponse(self.events[event_id])
        if rest[:3] == ["calendar", "v3", "calendars"] and seen.method == "GET":
            found = self.events.get(rest[-1])
            if found is None:
                return JSONResponse({"error": {"code": 404, "message": "Not Found"}}, 404)
            return JSONResponse(found)
        if rest[:3] == ["calendar", "v3", "calendars"] and seen.method == "DELETE":
            if self.events.pop(rest[-1], None) is None:
                return JSONResponse(
                    {"error": {"code": 410, "message": "Resource has been deleted"}}, 410
                )
            return Response(status_code=204)
        if rest == ["gmail", "v1", "users", "me", "messages", "send"]:
            return JSONResponse({"id": "msg_18c", "threadId": "thr_18c", "labelIds": ["SENT"]})
        return JSONResponse({"error": {"code": 404, "message": "Not Found"}}, 404)

    def _bot(self, name: str, seen: Seen, rest: list[str]) -> Response:
        token, method = rest[0], rest[1]
        if token != "bot123:GOOD":
            return JSONResponse(
                {"ok": False, "error_code": 401, "description": "Unauthorized"}, 401
            )
        if method == "getMe":
            return JSONResponse(
                {
                    "ok": True,
                    "result": {"id": 4242, "is_bot": True, "username": f"resana_{name}_bot"},
                }
            )
        if method == "sendMessage":
            return JSONResponse(
                {"ok": True, "result": {"message_id": 77, "chat": {"id": seen.json["chat_id"]}}}
            )
        return JSONResponse({"ok": True, "result": True})

    def _telegram(self, seen: Seen, rest: list[str]) -> Response:
        return self._bot("telegram", seen, rest)

    def _bale(self, seen: Seen, rest: list[str]) -> Response:
        return self._bot("bale", seen, rest)

    def _rubika(self, seen: Seen, rest: list[str]) -> Response:
        if rest[1] != "RUBIKA-GOOD":
            return JSONResponse({"status": "INVALID_ACCESS"})
        if rest[2] == "getMe":
            return JSONResponse(
                {
                    "status": "OK",
                    "data": {"bot": {"username": "resana_rubika", "bot_title": "Resana"}},
                }
            )
        if rest[2] == "sendMessage":
            return JSONResponse({"status": "OK", "data": {"message_id": "rb_31"}})
        return JSONResponse({"status": "OK", "data": {}})

    def _eitaa(self, seen: Seen, rest: list[str]) -> Response:
        if rest[0] != "EITAA-GOOD":
            return JSONResponse({"ok": False, "description": "invalid token"}, 401)
        if rest[1] == "getMe":
            return JSONResponse({"ok": True, "result": {"username": "resana_eitaa"}})
        return JSONResponse({"ok": True, "result": {"message_id": 5}})

    def _instagram(self, seen: Seen, rest: list[str]) -> Response:
        if not self._bearer(seen, "ig-token"):
            return JSONResponse(
                {"error": {"message": "Invalid OAuth access token", "code": 190}}, 401
            )
        target = rest[1:]
        if target == ["17890"]:
            return JSONResponse({"username": "diginow.jobs", "id": "17890"})
        if target == ["17890", "media"]:
            container = f"cont_{len(self.containers) + 1}"
            self.containers[container] = list(self.replies.get("statuses") or ["FINISHED"])
            return JSONResponse({"id": container})
        if target == ["17890", "media_publish"]:
            return JSONResponse({"id": f"media_{seen.json['creation_id']}"})
        if target == ["17890", "content_publishing_limit"]:
            return JSONResponse({"data": [{"quota_usage": 3, "config": {"quota_total": 100}}]})
        if len(target) == 1 and target[0] in self.containers:
            queue = self.containers[target[0]]
            return JSONResponse({"status_code": queue.pop(0) if len(queue) > 1 else queue[0]})
        if len(target) == 1 and target[0].startswith("media_"):
            return JSONResponse({"permalink": f"https://www.instagram.com/p/{target[0]}/"})
        return JSONResponse({"error": {"message": "Unsupported request"}}, 400)

    def _whatsapp(self, seen: Seen, rest: list[str]) -> Response:
        if not self._bearer(seen, "wa-token"):
            return JSONResponse({"error": {"message": "Invalid OAuth access token"}}, 401)
        if rest[1:] == ["10600"]:
            return JSONResponse({"display_phone_number": "+98 21 5555", "verified_name": "DigiNow"})
        if rest[1:] == ["10600", "messages"]:
            return JSONResponse(
                {
                    "messaging_product": "whatsapp",
                    "contacts": [{"input": seen.json["to"], "wa_id": seen.json["to"]}],
                    "messages": [{"id": "wamid.HBgM1"}],
                }
            )
        return JSONResponse({"error": {"message": "Unsupported"}}, 400)

    def _slack(self, seen: Seen, rest: list[str]) -> Response:
        if rest != ["services", "T1", "B1", "good"]:
            return PlainTextResponse("no_service", 404)
        if not (seen.json or {}).get("text"):
            return PlainTextResponse("no_text", 400)
        return PlainTextResponse("ok")

    def _teams(self, seen: Seen, rest: list[str]) -> Response:
        return Response(status_code=202)

    def _zoom(self, seen: Seen, rest: list[str]) -> Response:
        if rest == ["oauth", "token"]:
            expected = "Basic " + base64.b64encode(b"zoom-client:zoom-secret").decode()
            if seen.headers.get("authorization") != expected:
                return JSONResponse({"reason": "Invalid client_id or client_secret"}, 401)
            return JSONResponse({"access_token": "zoom-access", "expires_in": 3600})
        if not self._bearer(seen, "zoom-access"):
            return JSONResponse({"code": 124, "message": "Invalid access token."}, 401)
        if rest == ["v2", "users", "me"] and seen.method == "GET":
            return JSONResponse({"id": "zu_1", "email": "hiring@diginow.example"})
        if rest == ["v2", "users", "me", "meetings"]:
            return JSONResponse(
                {
                    "id": 88112233,
                    "join_url": "https://zoom.us/j/88112233?pwd=x",
                    "start_url": "https://zoom.us/s/88112233?zak=y",
                    "password": "4321",
                },
                201,
            )
        if rest[:2] == ["v2", "meetings"] and seen.method == "DELETE":
            return Response(status_code=204)
        return JSONResponse({"code": 3001, "message": "Not found"}, 404)

    def _skyroom(self, seen: Seen, rest: list[str]) -> Response:
        if rest[1] != "sky-key":
            return JSONResponse({"ok": False, "error_code": 14, "error_message": "bad api key"})
        action = seen.json["action"]
        if action == "getRooms":
            return JSONResponse({"ok": True, "result": [{"id": 1}, {"id": 2}]})
        if action == "createRoom":
            return JSONResponse({"ok": True, "result": 4310})
        if action == "createLoginUrl":
            return JSONResponse({"ok": True, "result": "https://www.skyroom.online/ch/x/t/abc"})
        return JSONResponse({"ok": False, "error_message": "unknown action"})
