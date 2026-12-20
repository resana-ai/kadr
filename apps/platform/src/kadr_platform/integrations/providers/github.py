import asyncio
import time
from collections import Counter
from typing import Any

import httpx

from kadr_platform.integrations.base import (
    RETRY_AFTER_CAP,
    TEXT,
    Action,
    Driver,
    Field,
    Link,
    OAuth,
    Provider,
    ProviderError,
    failure,
    need,
    obj,
)

API_VERSION = "2022-11-28"
REPOS = 100
TOP = 5


def _limited(response: httpx.Response) -> int | None:
    if response.status_code not in (403, 429):
        return None
    retry = response.headers.get("retry-after")
    if retry and retry.isdigit():
        return int(retry)
    if response.headers.get("x-ratelimit-remaining") == "0":
        reset = response.headers.get("x-ratelimit-reset") or ""
        return max(int(reset) - int(time.time()), 1) if reset.isdigit() else 60
    return None


async def _get(link: Link, path: str, **params: Any) -> Any:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION}
    token = str(link.secrets.get("access_token") or "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(2):
        response = await link.request(
            "GET",
            f"{link.base()}{path}",
            headers=headers,
            params=params or None,
            ok=(200, 403, 404, 429),
        )
        wait = _limited(response)
        if wait is None:
            break
        if wait > RETRY_AFTER_CAP or attempt:
            raise ProviderError(
                "github: the rate limit is used up",
                code="rate_limited",
                permanent=False,
                status=response.status_code,
                retry_after=wait,
            )
        await asyncio.sleep(wait)
    if response.status_code != 200:
        raise failure("github", response)
    return response.json()


def _person(body: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(body.get("id") or ""),
        "login": str(body.get("login") or ""),
        "name": str(body.get("name") or body.get("login") or ""),
        "email": str(body.get("email") or ""),
        "company": str(body.get("company") or ""),
        "location": str(body.get("location") or ""),
        "bio": str(body.get("bio") or ""),
        "public_repos": int(body.get("public_repos") or 0),
        "followers": int(body.get("followers") or 0),
        "member_since": str(body.get("created_at") or "")[:10],
        "picture": str(body.get("avatar_url") or ""),
        "profile_url": str(body.get("html_url") or ""),
    }


async def profile(link: Link) -> dict[str, Any]:
    return _person(await _get(link, "/user"))


async def health(link: Link) -> dict[str, Any]:
    if not link.secrets.get("access_token"):
        await _get(link, "/rate_limit")
        return {"account": "public data only"}
    me = await profile(link)
    link.config["account"] = {"id": me["id"], "name": me["name"], "login": me["login"]}
    return {"account": me["login"]}


async def read_profile(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    username = str(args.get("username") or "").strip().lstrip("@")
    if not username:
        return await profile(link)
    return _person(await _get(link, f"/users/{username}"))


async def signals(link: Link, args: dict[str, Any]) -> dict[str, Any]:
    username = need(args, "username").lstrip("@")
    person = _person(await _get(link, f"/users/{username}"))
    repos = await _get(
        link, f"/users/{username}/repos", per_page=REPOS, sort="pushed", type="owner"
    )
    own = [r for r in repos if isinstance(r, dict) and not r.get("fork")]
    languages = Counter(str(r["language"]) for r in own if r.get("language"))
    ranked = sorted(own, key=lambda r: int(r.get("stargazers_count") or 0), reverse=True)
    pushed = sorted((str(r.get("pushed_at") or "") for r in own), reverse=True)
    return {
        **person,
        "repositories": len(own),
        "forks_of_others": len(repos) - len(own),
        "stars": sum(int(r.get("stargazers_count") or 0) for r in own),
        "languages": [{"name": name, "repositories": n} for name, n in languages.most_common(TOP)],
        "last_push": pushed[0][:10] if pushed and pushed[0] else None,
        "top_repositories": [
            {
                "name": str(r.get("name") or ""),
                "url": str(r.get("html_url") or ""),
                "description": str(r.get("description") or "")[:200],
                "language": r.get("language"),
                "stars": int(r.get("stargazers_count") or 0),
                "pushed": str(r.get("pushed_at") or "")[:10],
            }
            for r in ranked[:TOP]
        ],
    }


GITHUB = Driver(
    provider=Provider(
        id="github",
        name="GitHub",
        name_fa="گیت‌هاب",
        category="sourcing",
        auth="oauth2",
        summary="Public profiles and repository signals for sourcing and as evidence for "
        "technical roles.",
        fields=(
            Field("client_id", "Client ID"),
            Field("client_secret", "Client secret", secret=True),
        ),
        actions=(
            Action(
                "profile",
                "read",
                "A GitHub user's public profile; the connected account when no username is given.",
                obj({"username": TEXT}),
            ),
            Action(
                "signals",
                "read",
                "What a person's public repositories show: languages, stars, recent activity "
                "and their best-known repositories.",
                obj({"username": TEXT}, ("username",)),
            ),
        ),
        oauth=OAuth(
            authorize_at="https://github.com/login/oauth/authorize",
            exchange_at="https://github.com/login/oauth/access_token",
            scopes=("read:user", "user:email"),
            sign_in_scopes=("read:user", "user:email"),
        ),
        bases={"api": "https://api.github.com"},
        docs="https://docs.github.com/en/rest/users/users",
        profile_import=True,
        personal=True,
    ),
    health=health,
    actions={"profile": read_profile, "signals": signals},
    profile=profile,
)

DRIVERS = (GITHUB,)
