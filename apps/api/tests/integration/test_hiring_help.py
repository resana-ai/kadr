import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from api_harness import Factory, Stack, make_resume
from sqlalchemy import text

from kadr_api.db import system_session
from kadr_api.services import pay

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def sql(stack: Stack, statement: str, **params: Any) -> list[dict[str, Any]]:
    async with system_session(stack.app.state.sessionmaker) as session:
        result: Any = await session.execute(text(statement), params)
        return [dict(r._mapping) for r in result] if result.returns_rows else []


async def former(
    stack: Stack, factory: Factory, name: str, email: str, phone: str, **extra: Any
) -> str:
    job = await factory.open_job(title=f"Former Role {name.split()[1]}")
    applied = await factory.apply(job["id"], name=name, email=email, phone=phone, **extra)
    await stack.settle()
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/reject",
        json={"reason_code": "skills_mismatch", "send": "now"},
    )
    assert res.status_code == 200, res.text
    return str(applied["application_id"])


async def test_earlier_applicants_are_found_quoted_and_invited_by_a_person(
    stack: Stack, factory: Factory
) -> None:
    pool = {"ai_notice_seen": True, "talent_pool": True}
    await former(
        stack, factory, "Pool Yasna", "pool.yasna@example.com", "09125550101", consents=pool
    )
    await former(
        stack,
        factory,
        "Pool Cook",
        "pool.cook@example.com",
        "09125550102",
        consents=pool,
        resume=make_resume("Pool Cook", None, None, ("grilling", "baking")),
    )
    await former(stack, factory, "Silent Navid", "silent.navid@example.com", "09125550103")
    job = await factory.open_job(title="Payments Backend Developer")
    sara = await stack.as_user("sara")
    path = f"/v1/jobs/{job['id']}/earlier-applicants"
    found = await sara.post(f"{path}/find")
    assert found.status_code == 200, found.text
    names = {i["name"]: i for i in found.json()["items"]}
    assert "Pool Yasna" in names
    assert "Silent Navid" not in names
    yasna = names["Pool Yasna"]
    quotes = [r["quote"] for r in yasna["reasons"] if r["quote"]]
    assert any("PostgreSQL" in q for q in quotes)
    assert all("Yasna" not in q for q in quotes)
    assert yasna["matched"] == len(quotes)
    if "Pool Cook" in names:
        assert names["Pool Cook"]["matched"] < yasna["matched"]
    assert yasna["earlier_job"] == "Former Role Yasna"

    draft = (await sara.get(f"{path}/{yasna['id']}/draft")).json()
    assert "Payments Backend Developer" in draft["subject"]
    assert "/jobs/" in draft["body"]
    maryam = await stack.as_user("maryam")
    assert (await maryam.get(path)).status_code == 403
    agent = await stack.as_user("sara", actor="agent")
    body = {"subject": draft["subject"], "body": draft["body"]}
    refused = await agent.post(f"{path}/{yasna['id']}/invite", json=body)
    assert refused.status_code == 403, refused.text
    res = await sara.post(f"{path}/{yasna['id']}/invite", json=body)
    assert res.status_code == 200, res.text
    assert (await sara.post(f"{path}/{yasna['id']}/invite", json=body)).status_code == 409
    mails = await factory.inbox("pool.yasna@example.com")
    assert any("Payments Backend Developer" in (m["subject"] or "") for m in mails)

    await sql(
        stack,
        "update kadr_api.candidates set talent_pool_until = now() - interval '1 day' where id = :i",
        i=yasna["candidate_id"],
    )
    assert "Pool Yasna" not in {i["name"] for i in (await sara.get(path)).json()["items"]}


async def test_open_jobs_are_checked_in_the_background_unless_switched_off(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Checked Overnight")
    owner = await stack.as_user("negar")
    path = f"/v1/jobs/{job['id']}/earlier-applicants"
    await owner.patch("/v1/settings", json={"earlier_applicants": False})
    await stack.run_job("earlier_applicants")
    assert (await owner.get(path)).json()["checked_at"] is None
    await owner.patch("/v1/settings", json={"earlier_applicants": True})
    for _ in range(80):
        await stack.run_job("earlier_applicants")
        if (await owner.get(path)).json()["checked_at"]:
            break
    assert (await owner.get(path)).json()["checked_at"]


async def test_interviewer_load_limits_and_the_choice_to_go_over(
    stack: Stack, factory: Factory
) -> None:
    owner, sara = await stack.as_user("negar"), await stack.as_user("sara")
    job = await factory.open_job(title="Panel Role")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("reza"), "role_in_job": "interviewer"},
            ]
        },
    )
    applied = await factory.apply(
        job["id"], name="Panel Person", phone="09125550110", email="panel@example.com"
    )
    await stack.settle()
    app_id = applied["application_id"]
    start = datetime.now(UTC) + timedelta(days=1)
    view = await sara.get(
        f"/v1/applications/{app_id}/interviewers", params={"from": start.isoformat()}
    )
    assert view.status_code == 200, view.text
    people = {p["user_id"]: p for p in view.json()["items"]}
    reza = people[stack.uid("reza")]
    assert reza["on_team"] is True
    assert stack.uid("amir") not in people
    refused = await owner.patch("/v1/settings", json={"interviewer_weekly_limit": 99})
    assert refused.status_code == 422
    limit = reza["interviews"] + reza["waiting"] + 1
    await owner.patch("/v1/settings", json={"interviewer_weekly_limit": limit})
    body = {
        "application_id": app_id,
        "kind": "technical",
        "interviewer_ids": [stack.uid("reza")],
        "window_from": start.isoformat(),
        "window_to": (start + timedelta(days=10)).isoformat(),
    }
    try:
        first = await sara.post("/v1/interviews", json=body)
        assert first.status_code == 201, first.text
        full = await sara.post("/v1/interviews", json=body)
        assert (full.status_code, full.json()["code"]) == (409, "KADR_INTERVIEWER_LIMIT")
        after = (
            await sara.get(
                f"/v1/applications/{app_id}/interviewers", params={"from": start.isoformat()}
            )
        ).json()
        reza = next(p for p in after["items"] if p["user_id"] == stack.uid("reza"))
        assert reza["blocked"] == "at_limit"
        assert stack.uid("reza") not in after["suggested"]
        chosen = await sara.post("/v1/interviews", json={**body, "over_limit": True})
        assert chosen.status_code == 201, chosen.text
    finally:
        await owner.patch("/v1/settings", json={"interviewer_weekly_limit": 0})


async def test_the_company_video_address_is_used_and_checked(
    stack: Stack, factory: Factory
) -> None:
    owner, sara = await stack.as_user("negar"), await stack.as_user("sara")
    for bad in ("http://meet.example.com", "https://meet.example.com/?a=1", "javascript:alert(1)"):
        res = await owner.patch("/v1/settings", json={"video_meeting_base": bad})
        assert res.status_code == 422, bad
    res = await owner.patch(
        "/v1/settings", json={"video_meeting_base": "https://meet.diginow.example/"}
    )
    assert res.json()["video_meeting_base"] == "https://meet.diginow.example"
    job = await factory.open_job(title="Video Role")
    applied = await factory.apply(
        job["id"], name="Video Person", phone="09125550120", email="video@example.com"
    )
    start = datetime.now(UTC) + timedelta(days=1)
    body = {
        "application_id": applied["application_id"],
        "kind": "technical",
        "interviewer_ids": [stack.uid("maryam")],
        "window_from": start.isoformat(),
        "window_to": (start + timedelta(days=10)).isoformat(),
    }
    try:
        made = (await sara.post("/v1/interviews", json=body)).json()
        assert made["meeting_url"].startswith("https://meet.diginow.example/")
        await owner.patch("/v1/settings", json={"auto_video_links": False})
        plain = (await sara.post("/v1/interviews", json=body)).json()
        assert not plain["meeting_url"]
    finally:
        await owner.patch(
            "/v1/settings", json={"video_meeting_base": None, "auto_video_links": True}
        )


async def test_the_pay_check_compares_real_ranges_and_respects_who_may_see_pay(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Pay Check Role")
    applied = await factory.apply(
        job["id"], name="Money Person", phone="09125550130", email="pay@example.com"
    )
    path = f"/v1/applications/{applied['application_id']}/pay-check"
    alone = (await sara.get(path, params={"amount": 1_000_000_000})).json()
    assert alone["market"]["status"] == "not_connected"
    assert alone["company"] == {"count": 0, "median": None, "enough": False}
    assert alone["job"]["relation"] == "above"

    asked: list[httpx.URL] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url)
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "role": {"title_fa": "توسعه‌دهنده", "title_en": "Developer"},
                "p50_range": {"min": 700_000_000, "max": 950_000_000, "currency": "IRR"},
                "n_bucket": "25-49",
                "url": "https://shafaf.example/salaries/developer",
            },
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        pay,
        "http_client",
        lambda: client(transport=httpx.MockTransport(answer)),
    )
    monkeypatch.setattr(stack.app.state.settings, "shafaf_api_url", "https://shafaf.example")
    out = (await sara.get(path, params={"amount": 800_000_000})).json()
    assert out["market"]["status"] == "ok"
    assert out["market"]["relation"] == "inside"
    assert dict(asked[0].params) == {"role": "Pay Check Role", "pay": "net"}
    maryam = await stack.as_user("maryam")
    assert (await maryam.get(path, params={"amount": 800_000_000})).status_code == 403
    owner = await stack.as_user("negar")
    await owner.patch("/v1/settings", json={"pay_statistics": False})
    try:
        off = (await sara.get(path, params={"amount": 800_000_000})).json()
        assert off["market"]["status"] == "off"
        assert len(asked) == 1
    finally:
        await owner.patch("/v1/settings", json={"pay_statistics": True})


async def test_an_applicant_from_resana_hears_about_interviews_and_offers(
    stack: Stack, factory: Factory
) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="News Role")
    applied = await factory.apply(
        job["id"], name="News Person", phone="09125550140", email="news@example.com"
    )
    app_id = applied["application_id"]
    await sql(
        stack,
        "update kadr_api.applications set resana_application_id = 'mapp_news' where id = :i",
        i=app_id,
    )
    await sql(
        stack,
        "update kadr_api.candidates set resana_user_id = :u where id = "
        "(select candidate_id from kadr_api.applications where id = :i)",
        i=app_id,
        u=stack.uid("parisa"),
    )
    start = datetime.now(UTC) + timedelta(days=2)
    made = await sara.post(
        "/v1/interviews",
        json={
            "application_id": app_id,
            "kind": "technical",
            "interviewer_ids": [stack.uid("reza")],
            "window_from": start.isoformat(),
            "window_to": (start + timedelta(days=10)).isoformat(),
        },
    )
    assert made.status_code == 201, made.text
    token = await factory.portal_token("news@example.com")
    slots = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()["slots"]
    booked = await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{slots[0]['id']}/book"
    )
    assert booked.status_code == 200, booked.text
    interview_id = made.json()["id"]
    again = await factory.visitor().post(
        f"/v1/public/applications/{token}/interviews/{interview_id}/reschedule"
    )
    assert again.status_code == 200, again.text
    later = (await factory.visitor().get(f"/v1/public/applications/{token}/slots")).json()["slots"]
    rebooked = await factory.visitor().post(
        f"/v1/public/applications/{token}/slots/{later[-1]['id']}/book"
    )
    assert rebooked.status_code == 200, rebooked.text
    cancelled = await sara.post(f"/v1/interviews/{interview_id}/cancel")
    assert cancelled.is_success, cancelled.text
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    moved = await sara.post(
        f"/v1/applications/{app_id}/move",
        json={"to_stage_id": next(s["id"] for s in stages if s["category"] == "offer")},
    )
    assert moved.status_code == 200, moved.text
    offer = (
        await sara.post(
            f"/v1/applications/{app_id}/offers",
            json={"salary": {"amount": 800_000_000, "currency": "IRR"}, "start_date": "2027-03-01"},
        )
    ).json()
    await sara.post(f"/v1/offers/{offer['id']}/submit")
    owner = await stack.as_user("negar")
    assert (await owner.post(f"/v1/offers/{offer['id']}/approve", json={})).status_code == 200
    assert (await sara.post(f"/v1/offers/{offer['id']}/send", json={})).status_code == 200
    rows = await sql(
        stack,
        "select convert_from(payload, 'UTF8') as body from kadr_api.outbox "
        "where topic = 'kadr-int.notifications' order by id",
    )
    events = [json.loads(r["body"])["data"] for r in rows]
    news = [e for e in events if e["user_ids"] == [stack.uid("parisa")]]
    assert [n["kind"] for n in news] == [
        "applicant_interview",
        "applicant_interview_pending",
        "applicant_interview_moved",
        "applicant_interview_cancelled",
        "applicant_offer",
    ]
    assert "News Role" in news[0]["title"]["en"]
    assert {event["interview"]["id"] for event in news[:4]} == {interview_id}
    versions = [event["interview"]["version"] for event in news[:4]]
    assert versions == sorted(set(versions))
    for booked in (news[0], news[2]):
        sections = booked["link"].split("/p/")[1].count("/")
        assert sections == 0
    assert news[1]["link"].endswith("/schedule")
    assert news[3]["link"] is None
    assert "interview" not in news[4]
    assert news[4]["link"].endswith("/offer")
    staff = [
        e
        for e in events
        if e["kind"].startswith("interview_") and e.get("interview", {}).get("id") == interview_id
    ]
    assert [e["kind"] for e in staff[-4:]] == [
        "interview_scheduled",
        "interview_rescheduled",
        "interview_scheduled",
        "interview_cancelled",
    ]
    assert set(staff[-4]["user_ids"]) == {stack.uid("sara"), stack.uid("reza")}
    assert all(e["user_ids"] == staff[-4]["user_ids"] for e in staff[-3:])
    assert staff[-1]["link"] is None
