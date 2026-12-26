import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from api_harness import Stack
from sqlalchemy import select

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _service(stack: Stack, client_id: str, scope: str = "platform") -> httpx.AsyncClient:
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        res = await http.post(
            "/oauth/token",
            data={"grant_type": "client_credentials", "scope": scope},
            auth=(client_id, f"{client_id}-dev-secret"),
        )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return httpx.AsyncClient(
        base_url=stack.platform_url, headers={"Authorization": f"Bearer {token}"}, timeout=60
    )


async def _register(http: httpx.AsyncClient, product: str, manifest: dict[str, Any]) -> None:
    res = await http.put(f"/platform/v1/products/{product}", json=manifest)
    assert res.status_code == 200, res.text


async def _sso_round_trip(
    stack: Stack, idp: Any, claims: dict[str, Any], next_url: str = "/account"
) -> tuple[httpx.AsyncClient, httpx.Response]:
    idp.next_claims = claims
    browser = stack.browser()
    start = await browser.get("/sso/start", params={"next": next_url})
    assert start.status_code == 303, start.text
    authorize = start.headers["location"]
    assert authorize.startswith(f"{idp.base_url}/auth")
    query = parse_qs(urlsplit(authorize).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["client_id"] == ["resana-core"]
    async with httpx.AsyncClient() as outside:
        bounce = await outside.get(authorize)
    assert bounce.status_code == 302
    callback = urlsplit(bounce.headers["location"])
    done = await browser.get(f"{callback.path}?{callback.query}")
    return browser, done


async def test_sso_signs_people_in_links_them_and_syncs_their_organizations(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_common.ids import stable_id
    from kadr_platform.models import Membership, Org, User

    idp = platform_env["__idp"]
    alias = f"sso-{stack.run_id}"
    idp_org = str(uuid.uuid4())
    first_email = f"founder.{stack.run_id}@sso.example"
    browser, done = await _sso_round_trip(
        stack,
        idp,
        {
            "sub": "kc-founder",
            "email": first_email,
            "email_verified": True,
            "name": "Nasrin Founder",
            "locale": "fa",
            "organization": {alias: {"id": idp_org}},
        },
    )
    assert done.status_code == 303, done.text
    assert done.headers["location"] == "/account"
    account = await browser.get("/account")
    assert account.status_code == 200
    assert "Nasrin Founder" in account.text

    async with stack.prt.sessionmaker() as session:
        founder = await session.scalar(select(User).where(User.email == first_email))
        assert founder is not None
        assert founder.sso_subject == "kc-founder"
        assert founder.email_verified_at is not None
        org = await session.scalar(select(Org).where(Org.slug == alias))
        assert org is not None
        assert org.id == stable_id("org", idp_org)
        role = await session.scalar(
            select(Membership.role).where(
                Membership.org_id == org.id, Membership.user_id == founder.id
            )
        )
        assert role == "owner"

    _, again = await _sso_round_trip(
        stack,
        idp,
        {
            "sub": "kc-founder",
            "email": first_email,
            "email_verified": True,
            "organization": [alias],
        },
    )
    assert again.status_code == 303
    teammate_email = f"teammate.{stack.run_id}@sso.example"
    _, joined = await _sso_round_trip(
        stack,
        idp,
        {
            "sub": "kc-teammate",
            "email": teammate_email,
            "email_verified": True,
            "given_name": "Kaveh",
            "family_name": "Teammate",
            "organization": [alias],
        },
    )
    assert joined.status_code == 303
    async with stack.prt.sessionmaker() as session:
        users = (
            await session.scalars(
                select(User).where(User.sso_subject.in_(["kc-founder", "kc-teammate"]))
            )
        ).all()
        assert len(users) == 2
        teammate = next(u for u in users if u.sso_subject == "kc-teammate")
        assert teammate.name == "Kaveh Teammate"
        role = await session.scalar(
            select(Membership.role).where(
                Membership.org_id == stable_id("org", idp_org), Membership.user_id == teammate.id
            )
        )
        assert role == "viewer"

    csrf = await stack.page(browser, "/account")
    out = await browser.post("/signout", data={"csrf": csrf})
    assert out.status_code == 303
    assert out.headers["location"].startswith(f"{idp.base_url}/logout")
    logout = parse_qs(urlsplit(out.headers["location"]).query)
    assert logout["id_token_hint"][0].count(".") == 2
    back = urlsplit(logout["post_logout_redirect_uri"][0])
    finish = await browser.get(f"{back.path}?{back.query}")
    assert finish.status_code == 303
    assert finish.headers["location"].endswith("/signin?local=1")


async def test_sso_refuses_unverified_emails_and_forged_state(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    idp = platform_env["__idp"]
    _, refused = await _sso_round_trip(
        stack,
        idp,
        {"sub": "kc-unverified", "email": f"x.{stack.run_id}@sso.example", "email_verified": False},
    )
    assert refused.status_code == 400
    browser = stack.browser()
    forged = await browser.get("/sso/callback", params={"code": "nope", "state": "forged"})
    assert forged.status_code == 400
    page = await browser.get("/signin")
    assert "/sso/start" in page.text


async def test_gateway_reads_hires_and_hands_off_through_the_owning_product(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    fori = await _service(stack, "fori")
    await _register(
        fori,
        "fori",
        {
            "name_en": "Fori",
            "name_fa": "فوری",
            "dsr": False,
            "scopes": ["fori.handoffs:read", "fori.handoffs:write"],
            "gateway": {
                "base_url": platform_env["__product_url"],
                "hires": "/internal/v1/hires/{ref}",
                "handoffs": "/internal/v1/handoffs",
            },
            "actions": {"send_offer": "critical", "list_slots": "read"},
        },
    )
    product.hires["cand_ecosystem_1"] = {
        "name": "رضا قاسمی",
        "mobile": "+989126667788",
        "position_title": "انباردار",
        "start_date": "2026-11-21",
    }
    pazira = await _service(stack, "pazira")
    pazira.headers["X-Resana-Org"] = stack.org
    found = await pazira.get("/platform/v1/products/fori/hires/cand_ecosystem_1")
    assert found.status_code == 200, found.text
    assert found.json()["position_title"] == "انباردار"
    call = product.seen[-1]
    assert call["org"] == stack.org
    assert call["sub"] == "resana-core"
    assert "fori" in call["aud"]
    missing = await pazira.get("/platform/v1/products/fori/hires/cand_missing")
    assert missing.status_code == 404
    unknown = await pazira.get("/platform/v1/products/nowhere/hires/x")
    assert unknown.status_code == 404
    handoff = await pazira.post(
        "/platform/v1/products/fori/handoffs",
        json={"user_id": "usr_x", "file_id": "file_x", "purpose": "contract_review"},
    )
    assert handoff.status_code == 201, handoff.text
    assert handoff.json()["redirect_url"].startswith("http://fori.localhost/")
    assert product.seen[-1]["handoff"]["from_product"] == "pazira"


async def test_policies_and_approvals_keep_a_person_in_the_loop(stack: Stack) -> None:
    pazira = await _service(stack, "pazira")
    await _register(
        pazira,
        "pazira",
        {
            "name_en": "Pazira",
            "scopes": ["pazira.new_hires:read", "pazira.new_hires:write"],
            "actions": {
                "send_contract_for_signature": "outward",
                "complete_probation_review": "critical",
                "get_onboarding_status": "read",
            },
        },
    )
    pazira.headers["X-Resana-Org"] = stack.org

    async def decision(**body: Any) -> str:
        res = await pazira.post("/platform/v1/policies/check", json=body)
        assert res.status_code == 200, res.text
        return str(res.json()["decision"])

    assert (
        await decision(
            agent="assistant",
            subject="user:x",
            action="pazira.send_contract_for_signature",
            org_id=stack.org,
        )
        == "approval"
    )
    assert await decision(agent="assistant", action="complete_probation_review") == "deny"
    assert await decision(agent="assistant", action="get_onboarding_status") == "allow"
    assert (
        await decision(
            agent="niroo", action="publish_ad", **{"class": "outward"}, profile="autonomous"
        )
        == "allow"
    )
    assert await decision(agent="x", action="unknown_action") == "approval"

    body = {
        "agent": "assistant",
        "subject": f"user:{stack.uid('negar')}",
        "action": "send_contract_for_signature",
        "payload": {"contract_id": "ctr_1"},
        "org_id": stack.org,
    }
    created = await pazira.post(
        "/platform/v1/approvals", json=body, headers={"Idempotency-Key": "apv-1"}
    )
    assert created.status_code == 201, created.text
    approval_id = created.json()["id"]
    replay = await pazira.post(
        "/platform/v1/approvals", json=body, headers={"Idempotency-Key": "apv-1"}
    )
    assert replay.json()["id"] == approval_id

    owner = await stack.as_platform_user("negar")
    mine = await owner.get("/platform/v1/approvals", params={"status": "pending"})
    assert approval_id in {a["id"] for a in mine.json()["items"]}
    outsider = await stack.as_platform_user("amir")
    assert (
        await outsider.post(
            f"/platform/v1/approvals/{approval_id}/decision", json={"decision": "approve"}
        )
    ).status_code == 403
    decided = await owner.post(
        f"/platform/v1/approvals/{approval_id}/decision", json={"decision": "approve"}
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "approved"
    await stack.pump()
    events = [
        e for e in stack.core_events("core.approval") if e.data.get("approval_id") == approval_id
    ]
    assert {e.type for e in events} == {"core.approval.requested", "core.approval.decided"}

    critical = await pazira.post(
        "/platform/v1/approvals",
        json={**body, "action": "complete_probation_review"},
        headers={"Idempotency-Key": "apv-2"},
    )
    critical_id = critical.json()["id"]
    assert critical.json()["class"] == "critical"
    by_service = await pazira.post(
        f"/platform/v1/approvals/{critical_id}/decision", json={"decision": "approve"}
    )
    assert by_service.status_code == 403


async def test_template_product_request_shapes_are_understood(stack: Stack) -> None:
    pazira = await _service(stack, "pazira")
    negar, kian = stack.uid("negar"), stack.uid("kian")
    org_object = f"org:{stack.org}"

    async def check(user: str, relation: str) -> bool:
        res = await pazira.post(
            "/platform/v1/authz/check",
            json={"subject": f"user:{user}", "relation": relation, "object": org_object},
        )
        assert res.status_code == 200, res.text
        return bool(res.json()["allowed"])

    assert await check(kian, "member") is True
    assert await check(kian, "admin") is False
    assert await check(negar, "owner") is True
    assert await check(negar, "pazira_sensitive_reader") is False
    wrote = await pazira.post(
        "/platform/v1/authz/relations",
        json={
            "subject": f"user:{negar}",
            "relation": "pazira_sensitive_reader",
            "object": org_object,
        },
    )
    assert wrote.status_code == 204, wrote.text
    assert await check(negar, "pazira_sensitive_reader") is True
    assert await check(kian, "pazira_sensitive_reader") is False

    otp = await pazira.post(
        "/platform/v1/otp",
        json={"destination": "+989121234567", "purpose": "sign", "binding": "hash-1"},
    )
    assert otp.status_code in (201, 503), otp.text
    if otp.status_code == 201:
        assert otp.json()["id"]
        assert otp.json()["destination_masked"].endswith("4567")

    note = await pazira.post(
        "/platform/v1/notifications",
        json={
            "recipient": {"user_id": negar, "locale": "fa"},
            "template": "pazira.draft_created",
            "data": {
                "message": "یک پیش‌نویس تازه از کادر",
                "link": "http://pazira.localhost/drafts",
            },
            "channels": ["in_app"],
            "org_id": stack.org,
        },
    )
    assert note.status_code == 202, note.text
    assert note.json()["accepted"] == 1
    assert note.json()["id"].startswith("ntf_")

    pack = await pazira.get(
        "/platform/v1/reference/labor-law/packs", params={"as_of": "2026-11-06"}
    )
    assert pack.status_code == 200
    assert pack.json()["year"] == 1405
    assert pack.json()["values"]["max_probation_months"] == 3

    jalali = await pazira.get("/platform/v1/reference/holidays", params={"year": 1405})
    assert jalali.status_code == 200, jalali.text
    assert jalali.json()["calendar"] == "jalali"
    days = jalali.json()["items"]
    assert days[0]["date"] == "2026-03-21"
    assert days[0]["jalali"].startswith("1405")
    assert {d["jalali"][:4] for d in days} == {"1405"}
    assert "2027-02-11" in {d["date"] for d in days}
    assert all(d["title"] == d["title_fa"] and d["title_en"] for d in days)
    gregorian = await pazira.get("/platform/v1/reference/holidays", params={"year": 2026})
    assert gregorian.status_code == 200
    assert gregorian.json()["calendar"] == "gregorian"
    assert {d["date"][:4] for d in gregorian.json()["items"]} == {"2026"}
    assert {d["date"] for d in gregorian.json()["items"]} > {
        d["date"] for d in days if d["date"] < "2027"
    }
    for year in (1299, 1700, 2101):
        refused = await pazira.get("/platform/v1/reference/holidays", params={"year": year})
        assert refused.status_code == 422, year

    upload = await pazira.post(
        "/platform/v1/files/direct",
        files={"file": ("contract.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
        data={"purpose": "signed_contract", "org_id": stack.org},
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["file_id"].startswith("file_")
    planned = await pazira.post(
        "/platform/v1/files",
        json={
            "filename": "id.jpg",
            "content_type": "image/jpeg",
            "size": 1200,
            "purpose": "id",
            "org_id": stack.org,
        },
    )
    assert planned.status_code == 201, planned.text
    assert planned.json()["upload_url"]

    grant = await pazira.post(
        "/platform/v1/grants",
        json={
            "subject": f"user:{negar}",
            "audience": "separ",
            "purpose": "contract_review",
            "data": ["contract"],
        },
    )
    assert grant.status_code == 201, grant.text
    revoked = await pazira.delete(f"/platform/v1/grants/{grant.json()['id']}")
    assert revoked.status_code == 204

    rendered = await pazira.post(
        "/platform/v1/documents/render",
        json={
            "template": "pazira.welcome_letter",
            "data": {"title": "خوش آمدید", "name": "نیلوفر"},
            "format": "pdf",
        },
        headers={"X-Resana-Org": stack.org},
    )
    assert rendered.status_code == 200, rendered.text
    assert rendered.json()["file_id"].startswith("file_")


async def test_cross_product_scopes_come_only_from_the_allow_list(stack: Stack) -> None:
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        res = await http.post(
            "/oauth/token",
            data={
                "grant_type": "client_credentials",
                "scope": "platform kadr.transfers:write kadr.jobs:write",
            },
            auth=("ahanroba-api", "ahanroba-api-dev-secret"),
        )
    assert res.status_code == 200, res.text
    granted = res.json()["scope"].split()
    assert "kadr.transfers:write" in granted
    assert "kadr.jobs:write" not in granted
    claims = jwt.decode(res.json()["access_token"], options={"verify_signature": False})
    assert "kadr" in claims["aud"]
    assert "ahanroba" in claims["aud"]


async def test_vectors_are_searchable_per_product_and_organization(stack: Stack) -> None:
    pazira = await _service(stack, "pazira")
    pazira.headers["X-Resana-Org"] = stack.org
    handbook = {
        "parking": (
            "Parking and commuting",
            "Every new hire gets a parking spot in the basement of the Vanak office. "
            "Ask the front desk for a parking card on your first day.\n\n"
            "پارکینگ در زیرزمین ساختمان ونک است و کارت پارکینگ را از پذیرش بگیرید.",
        ),
        "laptops": (
            "Laptops and accounts",
            "IT prepares a laptop with your email account before your first day. "
            "Bring your national ID card to sign the equipment form.",
        ),
    }
    for doc_id, (title, text) in handbook.items():
        res = await pazira.put(
            f"/platform/v1/vectors/handbook/documents/{doc_id}",
            json={"title": title, "text": text, "metadata": {"locale": "en"}},
        )
        assert res.status_code == 200, res.text
        assert res.json()["chunks"] >= 1
    found = await pazira.post(
        "/platform/v1/vectors/handbook/search", json={"query": "parking card basement", "limit": 2}
    )
    assert found.status_code == 200, found.text
    hits = found.json()["hits"]
    assert hits[0]["doc_id"] == "parking"
    assert hits[0]["title"] == "Parking and commuting"
    persian = await pazira.post(
        "/platform/v1/vectors/handbook/search", json={"query": "کارت پارکینگ", "limit": 1}
    )
    assert persian.json()["hits"][0]["doc_id"] == "parking"

    elsewhere = await _service(stack, "pazira")
    elsewhere.headers["X-Resana-Org"] = stack.other_org
    other = await elsewhere.post(
        "/platform/v1/vectors/handbook/search", json={"query": "parking card basement"}
    )
    assert other.status_code in (200, 403), other.text
    assert other.status_code == 403 or other.json()["hits"] == []
    fori = await _service(stack, "fori")
    fori.headers["X-Resana-Org"] = stack.org
    foreign = await fori.post("/platform/v1/vectors/handbook/search", json={"query": "parking"})
    assert foreign.json()["hits"] == []

    gone = await pazira.delete("/platform/v1/vectors/handbook/documents/parking")
    assert gone.status_code == 204
    after = await pazira.post(
        "/platform/v1/vectors/handbook/search", json={"query": "parking card basement"}
    )
    assert all(hit["doc_id"] != "parking" for hit in after.json()["hits"])
    bad = await pazira.post("/platform/v1/vectors/Bad Name/search", json={"query": "x"})
    assert bad.status_code == 422
