import argparse
import base64
import hashlib
import re
import secrets
import sys
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

CSRF = re.compile(r'name="csrf" value="([^"]+)"')
CODE = re.compile(r"\b(\d{6})\b")
REDIRECT = "http://localhost:3000/api/auth/callback"
SCOPES = (
    "openid profile email offline_access kadr.jobs:read kadr.jobs:write kadr.publications:write "
    "kadr.applications:read kadr.applications:write kadr.candidates:read kadr.candidates:write "
    "kadr.interviews:read kadr.interviews:write kadr.offers:read kadr.offers:write "
    "kadr.reports:read kadr.settings:read kadr.settings:write kadr.referrals:write "
    "kadr.transfers:write kadr.handoffs:read kadr.privacy:write"
)

JOBS: list[dict[str, Any]] = [
    {
        "title": "Senior Python Backend Engineer",
        "city": "Tehran",
        "remote_type": "hybrid",
        "employment_type": "full_time",
        "description_en": (
            "## About the role\n"
            "On the platform team you'll build services that answer millions of requests a day.\n\n"
            "## What you will do\n"
            "- Design and build FastAPI services\n"
            "- Tune PostgreSQL queries\n"
            "- Review code and support teammates\n\n"
            "## What you need\n"
            "- At least 4 years of Python\n"
            "- Experience with PostgreSQL and message queues\n\n"
            "## Nice to have\n"
            "- Kubernetes experience\n"
        ),
        "description_fa": (
            "## درباره‌ی این نقش\n"
            "در تیم پلتفرم، سرویس‌هایی می‌سازید که روزانه میلیون‌ها درخواست را پاسخ می‌دهند.\n\n"
            "## چه کارهایی انجام می‌دهید\n"
            "- طراحی و توسعه‌ی سرویس‌های FastAPI\n"
            "- بهینه‌سازی کوئری‌های PostgreSQL\n"
            "- بازبینی کد و همراهی با هم‌تیمی‌ها\n\n"
            "## چه چیزهایی لازم است\n"
            "- دست‌کم ۴ سال تجربه‌ی Python\n"
            "- تجربه‌ی کار با PostgreSQL و صف پیام\n\n"
            "## چه چیزهایی امتیاز است\n"
            "- آشنایی با Kubernetes\n"
        ),
        "salary": {
            "min": {"amount": 900_000_000, "currency": "IRR"},
            "max": {"amount": 1_300_000_000, "currency": "IRR"},
            "visible": True,
        },
        "criteria": [
            {
                "text": "At least 4 years of Python",
                "kind": "must",
                "weight": 3,
                "skill_ref": "python",
            },
            {
                "text": "PostgreSQL experience in production",
                "kind": "must",
                "weight": 2,
                "skill_ref": "postgresql",
            },
            {
                "text": "Kubernetes experience",
                "kind": "nice",
                "weight": 1,
                "skill_ref": "kubernetes",
            },
        ],
    },
    {
        "title": "Product Designer",
        "city": "Tehran",
        "remote_type": "onsite",
        "employment_type": "full_time",
        "description_en": (
            "## About the role\nYou'll shape the experience of our products from research to handoff.\n\n"
            "## What you will do\n- Run user interviews and usability tests\n- Design flows, prototypes and UI\n\n"
            "## What you need\n- A digital product design portfolio\n- Fluency in Figma\n"
        ),
        "description_fa": (
            "## درباره‌ی این نقش\nتجربه‌ی کاربری محصولات ما را از پژوهش تا تحویل طراحی می‌کنید.\n\n"
            "## چه کارهایی انجام می‌دهید\n- مصاحبه با کاربران و آزمون کاربردپذیری\n- طراحی جریان‌ها، نمونه‌ی اولیه و رابط کاربری\n\n"
            "## چه چیزهایی لازم است\n- نمونه‌کار طراحی محصول دیجیتال\n- تسلط بر Figma\n"
        ),
        "salary": None,
        "criteria": [
            {
                "text": "A digital product design portfolio",
                "kind": "must",
                "weight": 3,
                "skill_ref": "product-design",
            },
            {"text": "Fluency in Figma", "kind": "must", "weight": 2, "skill_ref": "figma"},
        ],
    },
    {
        "title": "Customer Support Specialist",
        "city": "Mashhad",
        "remote_type": "remote",
        "employment_type": "part_time",
        "description_en": (
            "## About the role\nYou'll answer customer questions over chat and phone and turn feedback into fixes.\n\n"
            "## What you need\n- Strong written and spoken communication\n- Fluent Persian and good English\n"
        ),
        "description_fa": (
            "## درباره‌ی این نقش\nبه پرسش‌های مشتریان در گفت‌وگو و تلفن پاسخ می‌دهید و بازخوردها را به تیم محصول می‌رسانید.\n\n"
            "## چه چیزهایی لازم است\n- مهارت ارتباطی نوشتاری و گفتاری خوب\n- تسلط به فارسی و انگلیسی خوب\n"
        ),
        "salary": None,
        "criteria": [
            {
                "text": "Strong written and spoken communication",
                "kind": "must",
                "weight": 2,
                "skill_ref": "communication",
            }
        ],
    },
]

SITE = {
    "headline": {
        "en": "Build products millions of people use every day",
        "fa": "با دیجی‌نو، محصولی بساز که هر روز به کار میلیون‌ها نفر می‌آید",
    },
    "intro": {
        "en": "A 40-person team in Tehran and Mashhad building business tools that small companies rely on.",
        "fa": "تیمی ۴۰ نفره در تهران و مشهد که ابزارهای کسب‌وکار برای شرکت‌های کوچک می‌سازد.",
    },
    "benefits": [
        {
            "en": "Supplementary insurance for you and your family",
            "fa": "بیمه‌ی تکمیلی برای خودتان و خانواده",
        },
        {"en": "Two remote days a week", "fa": "دو روز دورکاری در هفته"},
        {"en": "Yearly learning and conference budget", "fa": "بودجه‌ی سالانه‌ی آموزش و کنفرانس"},
    ],
    "faq": [
        {
            "q": {"en": "How long does hiring take?", "fa": "فرایند استخدام چقدر طول می‌کشد؟"},
            "a": {
                "en": "Usually under three weeks: a call, a technical interview and a final conversation.",
                "fa": "معمولاً کمتر از سه هفته، با یک تماس، یک مصاحبه‌ی فنی و یک گفت‌وگوی نهایی.",
            },
        }
    ],
    "theme": {"accent": "#0E7490", "logo_url": None},
    "sections": ["intro", "benefits", "jobs", "faq"],
}


@dataclass
class Config:
    platform: str
    api: str
    mailpit: str
    password: str
    domain: str


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    return verifier, challenge


def message_ids(cfg: Config, address: str) -> set[str]:
    with httpx.Client(base_url=cfg.mailpit, timeout=10) as mail:
        found = mail.get("/api/v1/search", params={"query": f"to:{address}", "limit": 50}).json()
    return {item["ID"] for item in found.get("messages", [])}


def new_code(cfg: Config, address: str, seen: set[str]) -> str:
    deadline = time.time() + 60
    with httpx.Client(base_url=cfg.mailpit, timeout=10) as mail:
        while time.time() < deadline:
            found = mail.get(
                "/api/v1/search", params={"query": f"to:{address}", "limit": 10}
            ).json()
            for item in found.get("messages", []):
                if item["ID"] in seen:
                    continue
                match = CODE.search(
                    mail.get(f"/api/v1/message/{item['ID']}").json().get("Text", "")
                )
                if match:
                    return match.group(1)
            time.sleep(1)
    raise SystemExit(
        f"no verification email reached {address}; is Mailpit running at {cfg.mailpit}?"
    )


def csrf_of(page: httpx.Response) -> str:
    match = CSRF.search(page.text)
    if not match:
        raise SystemExit(f"no form on {page.url}")
    return match.group(1)


def sign_in(cfg: Config, email: str, name: str) -> httpx.Client:
    browser = httpx.Client(base_url=cfg.platform, timeout=30, follow_redirects=False)
    page = browser.get("/signin")
    res = browser.post(
        "/signin",
        data={"email": email, "password": cfg.password, "csrf": csrf_of(page), "next": ""},
    )
    if res.status_code == 303:
        return browser
    seen = message_ids(cfg, email)
    page = browser.get("/signup")
    res = browser.post(
        "/signup",
        data={
            "name": name,
            "email": email,
            "password": cfg.password,
            "accept": "yes",
            "csrf": csrf_of(page),
        },
    )
    if res.status_code != 200:
        raise SystemExit(f"could not sign up {email}: {res.status_code}")
    code = new_code(cfg, email, seen)
    res = browser.post(
        "/signin/code/verify",
        data={"email": email, "code": code, "purpose": "verify", "next": "", "csrf": csrf_of(res)},
    )
    if res.status_code != 303:
        raise SystemExit(f"could not verify {email}: {res.status_code}")
    return browser


def access_token(browser: httpx.Client) -> str:
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(8)
    query = urlencode(
        {
            "response_type": "code",
            "client_id": "kadr-web",
            "redirect_uri": REDIRECT,
            "scope": SCOPES,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    res = browser.get(f"/oauth/authorize?{query}")
    if res.status_code == 200:
        res = browser.post(
            "/oauth/consent", data={"query": query, "decision": "allow", "csrf": csrf_of(res)}
        )
    params = parse_qs(urlsplit(res.headers["location"]).query)
    token = browser.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": params["code"][0],
            "redirect_uri": REDIRECT,
            "code_verifier": verifier,
            "client_id": "kadr-web",
        },
        auth=("kadr-web", "kadr-web-dev-secret"),
    )
    token.raise_for_status()
    return str(token.json()["access_token"])


def ensure_org(browser: httpx.Client) -> str:
    page = browser.get("/account")
    found = re.search(r"/orgs/(org_[0-9A-Z]+)", page.text)
    if found:
        return found.group(1)
    page = browser.get("/orgs/new")
    res = browser.post(
        "/orgs/new",
        data={"name": "DigiNow", "name_en": "DigiNow", "city": "Tehran", "csrf": csrf_of(page)},
    )
    if res.status_code != 303:
        raise SystemExit(f"could not create the organization: {res.status_code}")
    return urlsplit(res.headers["location"]).path.rsplit("/", 1)[-1]


def set_plan(admin: httpx.Client, org_id: str, plan_id: str) -> None:
    page = admin.get("/admin/orgs")
    res = admin.post(f"/admin/orgs/{org_id}/plan", data={"plan_id": plan_id, "csrf": csrf_of(page)})
    if res.status_code != 303:
        raise SystemExit(f"could not set the plan: {res.status_code}")


def seed_jobs(api: httpx.Client) -> list[dict[str, Any]]:
    existing = {
        j["title"] for j in api.get("/v1/jobs", params={"limit": 100}).json().get("items", [])
    }
    created = []
    for spec in JOBS:
        if spec["title"] in existing:
            continue
        body = {
            k: v
            for k, v in spec.items()
            if k not in ("criteria", "description_fa") and v is not None
        }
        res = api.post("/v1/jobs", json=body)
        res.raise_for_status()
        job = res.json()
        res = api.patch(
            f"/v1/jobs/{job['id']}",
            json={"description_fa": spec["description_fa"], "criteria": spec["criteria"]},
            headers={"If-Match": f'"{job["version"]}"'},
        )
        res.raise_for_status()
        api.post(f"/v1/jobs/{job['id']}/criteria/confirm").raise_for_status()
        res = api.post(
            f"/v1/jobs/{job['id']}/publications", json={"channels": [{"channel": "careers"}]}
        )
        if res.status_code >= 400:
            print(f"  could not publish {spec['title']}: {res.text[:200]}", file=sys.stderr)
        created.append(job)
    return created


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a demo organization, jobs and careers site through the real Resana and Kadr APIs."
    )
    parser.add_argument("--platform", default="http://localhost:8080")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--careers", default="http://localhost:3100")
    parser.add_argument("--mailpit", default="http://localhost:18025")
    parser.add_argument("--password", default="Kadr-Demo-Pass-2026")
    parser.add_argument("--domain", default="demo.kadr.local")
    args = parser.parse_args()
    cfg = Config(args.platform, args.api, args.mailpit, args.password, args.domain)

    admin = sign_in(cfg, "admin@resana.local", "Resana Admin")
    owner = sign_in(cfg, f"negar@{cfg.domain}", "Negar Ahmadi")
    org_id = ensure_org(owner)
    set_plan(admin, org_id, "kadr-growth")
    token = access_token(owner)
    with httpx.Client(
        base_url=cfg.api,
        timeout=300,
        headers={"Authorization": f"Bearer {token}", "X-Resana-Org": org_id},
    ) as api:
        me = api.get("/v1/me")
        me.raise_for_status()
        created = seed_jobs(api)
        site = api.get("/v1/careers-site")
        site.raise_for_status()
        api.put(
            "/v1/careers-site", json=SITE, headers={"If-Match": site.headers.get("etag", "")}
        ).raise_for_status()
        api.post("/v1/careers-site/publish").raise_for_status()
        slug = api.get("/v1/careers-site").json()["slug"]
    print(f"organization  {org_id}")
    print(f"jobs created  {len(created)}")
    print(f"careers (en)  {args.careers}/c/{slug}")
    print(f"careers (fa)  {args.careers}/fa/c/{slug}")
    print(f"owner login   negar@{cfg.domain} / {cfg.password}")


if __name__ == "__main__":
    main()
