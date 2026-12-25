import asyncio
import base64
import hashlib
import importlib
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

FORI = Path(os.getenv("FORI_ROOT", str(Path(__file__).resolve().parents[2] / "fori-temp")))
sys.path.insert(0, str(FORI / "apps" / "api" / "tests"))

Core = importlib.import_module("realcore").Core


def loopback(name, default):
    url = os.environ.get(name, default)
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path:
        raise ValueError(f"{name} must be a loopback HTTP origin")
    return url


core = Core(
    loopback("TEST_CORE", "http://localhost:8899"),
    loopback("TEST_MAILPIT", "http://127.0.0.1:8026"),
    "",
    8803,
)
owner = core.sign_up("owner", "مریم رضایی")
org = core.create_org("test", owner, "تیم آزمایشی")
for p in ("kadr", "niroo", "fori"):
    core.set_installed(org, owner, installed=True, product=p)
print("signup + org + install", core.installed(org, owner))


def token(client, secret, uri, scope):
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    params = {
        "response_type": "code",
        "client_id": client,
        "redirect_uri": uri,
        "scope": scope,
        "state": secrets.token_urlsafe(8),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    answer = owner.browser.get("/oauth/authorize", params=params)
    if answer.status_code not in (302, 303):
        raise RuntimeError(f"{client} could not obtain authorization ({answer.status_code})")
    query = parse_qs(urlsplit(answer.headers["location"]).query)
    if "code" not in query or query.get("state") != [params["state"]]:
        raise RuntimeError(f"{client} received an invalid authorization response")
    issued = owner.browser.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "redirect_uri": uri,
            "client_id": client,
            "client_secret": secret,
            "code_verifier": verifier,
        },
    )
    issued.raise_for_status()
    scopes = issued.json()["scope"].split()
    print(client, "granted", len(scopes), "scopes")
    return issued.json()["access_token"]


def call(
    port, token, tenant, path, payload=None, *, method=None, match=None, key=None, expected=None
):
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Resana-Org": tenant,
        "Idempotency-Key": key or secrets.token_urlsafe(16),
    }
    if match:
        headers["If-Match"] = match
    r = httpx.request(
        method or ("GET" if payload is None else "POST"),
        f"http://localhost:{port}/v1/" + path,
        headers=headers,
        json=payload,
        timeout=40,
    )
    print(port, path, r.status_code)
    if expected is not None and r.status_code == expected:
        return r.json()
    r.raise_for_status()
    if expected is not None:
        raise RuntimeError(f"expected {expected}, got {r.status_code}")
    return r.json()


ka = token(
    "kadr-web",
    "kadr-web-dev-secret",
    "http://localhost:3000/api/auth/callback",
    "openid profile offline_access kadr.jobs:read kadr.jobs:write kadr.applications:write kadr.applications:read kadr.publications:write",
)
call(8801, ka, org, "me")
job = call(
    8801,
    ka,
    org,
    "jobs",
    {
        "title": "مهندس نرم‌افزار",
        "description_en": "Deliver and maintain backend web services for a growing team in Tehran. Work with Python and PostgreSQL.",
        "city": "Tehran",
    },
)
if not job:
    raise RuntimeError("Missing Kadr job")
call(
    8801,
    ka,
    org,
    "jobs/" + job["id"] + "/applications",
    {"name": "آرش حسینی", "email": "arash@example.org"},
)
applicants = call(8801, ka, org, "jobs/" + job["id"] + "/applications")
if len(applicants["items"]) != 1:
    raise RuntimeError("Kadr did not persist the application")
ni = token(
    "niroo-web",
    "dev-web-secret",
    "http://localhost:8080/auth/callback",
    "openid profile phone offline_access niroo.hires:read niroo.hires:write",
)
call(8802, ni, org, "me")
biz = call(8802, ni, org, "business", {"name": "کافه آبی", "city": "تهران"})
if not biz:
    raise RuntimeError("Missing Niroo business")
call(8802, ni, biz["id"], "hires")
started = call(
    8802,
    ni,
    biz["id"],
    "hires",
    {"text": "یه باریستای باتجربه برای شیفت عصر می‌خوام، شیراز، خیابان زند"},
)
if os.getenv("TEST_NIROO_PROJECT"):
    from concurrent.futures import ThreadPoolExecutor

    path = f"hires/{started['hire_id']}/export-to-kadr"
    review = call(8802, ni, biz["id"], path)
    if review["org_id"] != org or review["hire_id"] != started["hire_id"]:
        raise RuntimeError("Incorrect hiring project or target organization")
    if set(review) != {
        "hire_id",
        "org_id",
        "version",
        "title",
        "city",
        "employment_type",
        "headcount",
    }:
        raise RuntimeError("Unexpected review fields")
    body = {"review": review, "confirm": True}
    call(8802, ni, biz["id"], path, {**body, "confirm": False}, expected=422)
    call(8802, ni, biz["id"], path, {**body, "applicants": []}, expected=422)
    stale = {**review, "version": review["version"] + 1}
    call(8802, ni, biz["id"], path, {**body, "review": stale}, expected=412)
    forged = {**review, "title": "Another role"}
    call(8802, ni, biz["id"], path, {**body, "review": forged}, expected=412)
    call(8801, ka, org, "project-imports/niroo", {}, expected=403)

    def submit(_):
        return call(8802, ni, biz["id"], path, body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(submit, range(2)))
    if sorted(receipt["duplicate"] for receipt in receipts) != [False, True]:
        raise RuntimeError("Concurrent export did not return exactly one new draft")
    if receipts[0]["job_id"] != receipts[1]["job_id"]:
        raise RuntimeError("Duplicate job created")
    target = "jobs/" + receipts[0]["job_id"]
    draft = call(8801, ka, org, target)
    if draft["status"] != "draft" or draft["owner_id"] != owner.sub:
        raise RuntimeError("Project was not saved as a private draft for its owner")
    if draft["description_fa"] or draft["description_en"]:
        raise RuntimeError("Unexpected content sent to Kadr")
    for field in ("title", "city", "headcount", "employment_type"):
        if draft[field] != review[field]:
            raise RuntimeError("Unexpected change to " + field)
    if call(8801, ka, org, target + "/applications")["items"]:
        raise RuntimeError("Project-only export created an application")
    if os.getenv("TEST_NIROO_PROJECT") == "only":
        edited = call(
            8801,
            ka,
            org,
            target,
            {"title": "Senior Barista"},
            method="PATCH",
            match=f'"{draft["version"]}"',
        )
        core.set_installed(org, owner, installed=False, product="niroo")
        call(8802, ni, biz["id"], path, body, expected=403)
        core.set_installed(org, owner, installed=True, product="niroo")
        if submit(None)["job_id"] != draft["id"]:
            raise RuntimeError("Reinstall lost the original draft")
        if call(8801, ka, org, target)["title"] != edited["title"]:
            raise RuntimeError("Replaying the export overwrote the edited job")
    print("Niroo project to private Kadr draft passed, including concurrent replay")
    if os.getenv("TEST_NIROO_PROJECT") == "only":
        raise SystemExit(0)

fo = core.token(
    owner,
    "openid profile fori.branches:read fori.branches:write fori.profile:read fori.requisitions:write fori.applications:read fori.applications:write",
)
call(8803, fo, org, "me")
call(8803, fo, org, "branches")
branch = call(
    8803,
    fo,
    org,
    "branches",
    {
        "code": "TJR-01",
        "name": "تجریش",
        "city": "تهران",
        "district": "تجریش",
        "address_text": "تجریش، خیابان اصلی، پلاک ۱",
        "geo": {"lat": 35.71, "lng": 51.33},
    },
)
cross = owner.browser.post(
    "/oauth/token",
    data={
        "grant_type": "client_credentials",
        "client_id": "fori-api",
        "client_secret": os.getenv("TEST_FORI_SECRET", "fori-api-dev-secret"),
        "audience": "kadr",
        "scope": "kadr.transfers:write",
    },
)
print("fori->kadr transfer", cross.status_code)
cross.raise_for_status()
call(8801, cross.json()["access_token"], org, "transfers/jobs")


async def seed_application(tenant_id, req_id, branch_id, *, consent):
    from fori_api.db import create_sessionmaker, tenant_session
    from fori_api.ids import new_id
    from fori_api.models import Applicant, Application
    from fori_api.services.common import cipher, phone_keys
    from fori_api.settings import get_settings

    url = str(get_settings().database_url)
    if urlsplit(url).hostname not in {"localhost", "127.0.0.1"}:
        raise RuntimeError("Seed only a disposable loopback database")
    engine, sessions = create_sessionmaker(url)
    phone = "+98912000000" + str(int(consent))
    hashed, lookup = phone_keys(tenant_id, phone)
    async with tenant_session(sessions, tenant_id) as session:
        person = Applicant(
            id=new_id("apc"),
            tenant_id=tenant_id,
            phone_hash=hashed,
            phone_lookup=lookup,
            phone_enc=cipher().encrypt(tenant_id, phone),
            name="سارا صادقی",
            legal_age_band="adult",
            pool_opt_in=consent,
        )
        session.add(person)
        await session.flush()
        app = Application(
            id=new_id("app"),
            tenant_id=tenant_id,
            applicant_id=person.id,
            requisition_id=req_id,
            branch_prefs=[branch_id],
            status="interviewed",
        )
        session.add(app)
    await engine.dispose()
    return app.id


if os.getenv("TEST_KADR_TRANSFER") == "1":
    base = "jobs/" + job["id"]
    call(
        8801,
        ka,
        org,
        base,
        {
            "criteria": [
                {"text": "Python development experience"},
                {"text": "PostgreSQL production experience"},
                {"text": "Team communication skills", "kind": "nice"},
            ]
        },
        method="PATCH",
        match=f'"{job["version"]}"',
    )
    call(8801, ka, org, base + "/criteria/confirm", {})
    call(8801, ka, org, base + "/publications", {"channels": [{"channel": "careers"}]})
    req = call(
        8803,
        fo,
        org,
        "requisitions",
        {
            "title": "صندوقدار",
            "employment_type": "part_time",
            "pay": {"min": 150000000, "max": 180000000, "period": "monthly", "insurance": True},
            "shifts": [
                {
                    "key": "morning",
                    "name": "صبح",
                    "weekdays": [0, 1, 2, 3, 4],
                    "start": "07:00",
                    "end": "15:00",
                }
            ],
            "allocations": [{"branch_id": branch["id"], "headcount": 1}],
        },
    )
    subject = asyncio.run(seed_application(org, req["id"], branch["id"], consent=True))
    no_consent = asyncio.run(seed_application(org, req["id"], branch["id"], consent=False))
    payload = {"job_id": job["id"]}
    call(8803, fo, org, f"applications/{no_consent}/kadr-transfer", payload, expected=403)
    jobs = call(8803, fo, org, f"applications/{subject}/kadr-jobs")
    if not any(destination["id"] == job["id"] for destination in jobs):
        raise RuntimeError("Kadr job missing from Fori destination picker")
    spoof = {
        **payload,
        "candidate": {"name": "Test", "email": "synthetic@example.org"},
        "source": {"product": "ahanroba", "ref": subject},
    }
    call(8801, cross.json()["access_token"], org, "transfers", spoof, expected=403)
    spoof["source"]["product"] = "fori"
    call(8801, cross.json()["access_token"], org, "transfers", spoof, expected=403)
    endpoint = f"applications/{subject}/kadr-transfer"
    transfer_key = secrets.token_urlsafe(24)
    receipt = call(8803, fo, org, endpoint, payload, key=transfer_key)
    replay = call(8803, fo, org, endpoint, payload, key=transfer_key)
    if replay != receipt or not receipt.get("consent_grant_id"):
        raise RuntimeError("Transfer replay or consent record failed")
    call(8803, fo, org, endpoint, payload, expected=409)
    records = call(8801, ka, org, base + "/applications")["items"]
    if len(records) != 2 or not any(row["id"] == receipt["kadr_application_id"] for row in records):
        raise RuntimeError("Kadr did not persist exactly one transferred application")
    print("Fori to Kadr consent, source, destination, receipt and retry passed")

print("Three-product Core smoke passed")
