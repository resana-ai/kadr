import json
from datetime import UTC, datetime, timedelta

import pytest
from api_harness import AGENT_REDIRECT, CRITERIA, DESCRIPTION, Factory, Stack
from test_mcp import Mcp, _agent
from test_mcp_actions import confirm

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_agent_drafts_and_publishes_a_job(stack: Stack) -> None:
    client = await _agent(stack)
    created = await client.call(
        "create_job",
        title="Agent Drafted Analyst",
        remote_type="hybrid",
        employment_type="full_time",
        headcount=2,
        languages=["en"],
    )
    assert created["status"] == "draft"
    assert created["edit_url"].endswith(f"/jobs/{created['job_id']}/edit")
    early = await client.call(
        "publish_job", job_id=created["job_id"], channels=[{"channel": "careers"}]
    )
    assert early["error"]["type"].endswith("/validation-error")
    assert "missing_fields" in early["error"]

    sara = await stack.as_user("sara")
    job = (await sara.get(f"/v1/jobs/{created['job_id']}")).json()
    res = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={"description_en": DESCRIPTION, "criteria": CRITERIA, "city": "Tehran"},
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    await sara.post(f"/v1/jobs/{job['id']}/criteria/confirm")
    published = await client.call(
        "publish_job", job_id=job["id"], channels=[{"channel": "careers"}]
    )
    [posting] = published["publications"]
    assert posting["channel"] == "careers"
    assert posting["tracking_url"]
    again = await client.call("publish_job", job_id=job["id"], channels=[{"channel": "careers"}])
    assert again["publications"][0]["publication_id"] == posting["publication_id"]
    empty = await client.call("publish_job", job_id=job["id"], channels=[])
    assert "error" in empty

    found = await client.call("list_jobs", status="all", q="Agent Drafted")
    assert [j["job_id"] for j in found["items"]] == [job["id"]]
    assert found["items"][0]["headcount"] == 2
    await client.call("create_job", title="Agent Drafted Second")
    page = await client.call("list_jobs", status="all", limit=1)
    assert len(page["items"]) == 1
    assert page["next_cursor"] == "1"
    second = await client.call("list_jobs", status="all", limit=1, cursor=page["next_cursor"])
    assert second["items"][0]["job_id"] != page["items"][0]["job_id"]
    wrong = await client.call("list_jobs", status="everything")
    assert wrong["error"]["type"].endswith("/validation-error")
    missing = await client.call("list_jobs", status="all", department_id="dep_missing")
    assert missing["items"] == []


async def test_agent_sets_the_salary_and_the_criteria(stack: Stack) -> None:
    client = await _agent(stack)
    created = await client.call(
        "create_job",
        title="Agent Paid Support",
        city="Tehran",
        salary_min=250_000_000,
        salary_max=350_000_000,
    )
    sara = await stack.as_user("sara")
    job = (await sara.get(f"/v1/jobs/{created['job_id']}")).json()
    assert job["salary"]["min"] == {"amount": 250_000_000, "currency": "IRR"}
    assert job["salary"]["max"]["amount"] == 350_000_000
    changed = await client.call(
        "update_job",
        job_id=job["id"],
        salary_min=300_000_000,
        salary_max=360_000_000,
        must_have=["Two years of customer support"],
        nice_to_have=["Clear writing in Persian"],
    )
    assert changed["status"] == "draft"
    job = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert job["salary"]["min"]["amount"] == 300_000_000
    assert job["salary"]["period"] == "monthly"
    assert [(c["text"], c["kind"]) for c in job["criteria"]] == [
        ("Two years of customer support", "must"),
        ("Clear writing in Persian", "nice"),
    ]
    assert job["criteria_confirmed_at"] is None
    for partial in ({"must_have": ["New requirement"]}, {"nice_to_have": []}):
        blocked = await client.call("update_job", job_id=job["id"], **partial)
        assert blocked["error"]["type"].endswith("/validation-error")
    untouched = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert untouched["criteria"] == job["criteria"]
    assert untouched["version"] == job["version"]
    await client.call("update_job", job_id=job["id"], title="Agent Paid Support Desk")
    job = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert job["salary"]["max"]["amount"] == 360_000_000
    assert len(job["criteria"]) == 2
    wrong = await client.call(
        "update_job", job_id=job["id"], salary_min=360_000_000, salary_max=300_000_000
    )
    assert wrong["error"]["type"].endswith("/validation-error")


async def test_agent_says_the_salary_in_toman(stack: Stack) -> None:
    client = await _agent(stack)
    before = len((await client.call("list_jobs", status="all", limit=50))["items"])
    for low, high, said in (
        (25, 35, "25 toman a month is not possible; for 25 million toman send 25000000"),
        (250_000_000, 350_000_000, "if this was in rials, it is 25 million toman"),
        (35_000_000, 25_000_000, "is more than the highest"),
    ):
        refused = await client.call(
            "create_job",
            title="Toman Clerk",
            city="Tehran",
            salary_min_toman=low,
            salary_max_toman=high,
        )
        assert said in refused["error"]["detail"]
    after = len((await client.call("list_jobs", status="all", limit=50))["items"])
    assert after == before
    for conflict in ({"salary_min": 350_000_000}, {"salary_currency": "USD"}):
        rejected = await client.call(
            "create_job", title="Clerk", salary_min_toman=25_000_000, **conflict
        )
        assert rejected["error"]["type"].endswith("/validation-error")
    created = await client.call(
        "create_job",
        title="Toman Clerk",
        city="Tehran",
        salary_min_toman="۲۵۰۰۰۰۰۰",
        salary_max_toman=35_000_000,
    )
    assert created["salary_in_words"] == {
        "fa": "۲۵ تا ۳۵ میلیون تومان در ماه",
        "en": "25 to 35 million toman a month",
    }
    sara = await stack.as_user("sara")
    job = (await sara.get(f"/v1/jobs/{created['job_id']}")).json()
    assert job["salary"]["min"] == {"amount": 250_000_000, "currency": "IRR"}
    assert job["salary"]["max"] == {"amount": 350_000_000, "currency": "IRR"}
    assert job["salary_warning"] is None
    changed = await client.call("update_job", job_id=job["id"], salary_max_toman=40_000_000)
    assert changed["salary_in_words"]["fa"] == "۲۵ تا ۴۰ میلیون تومان در ماه"
    one_side = await client.call(
        "create_job", title="Toman Clerk Two", city="Tehran", salary_max_toman=30_000_000
    )
    assert one_side["salary_in_words"]["fa"] == "تا ۳۰ میلیون تومان در ماه"
    odd = await sara.post(
        "/v1/jobs",
        json={"title": "Odd Pay", "salary": {"min": {"amount": 250, "currency": "IRR"}}},
    )
    assert odd.status_code == 201
    assert odd.json()["salary_warning"] == "too_low"


async def test_agent_filters_candidates_and_schedules_interviews(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Agent Scheduling Role")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    ids = []
    for i, name in enumerate(["Agent Pick One", "Agent Pick Two", "Agent Pick Three"]):
        applied = await factory.apply(
            job["id"], name=name, phone=f"0912666880{i}", email=f"agentpick{i}@example.com"
        )
        ids.append(applied["application_id"])
    await stack.settle()
    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    client = await _agent(stack)
    await client.call("move_candidate", application_id=ids[0], to_stage_id=stages["interview"])

    everyone = await client.call("list_candidates", job_id=job["id"], limit=2)
    assert len(everyone["items"]) == 2
    rest = await client.call("list_candidates", job_id=job["id"], cursor=everyone["next_cursor"])
    assert len(rest["items"]) == 1
    assert rest["next_cursor"] is None
    by_category = await client.call("list_candidates", job_id=job["id"], stage_category="interview")
    assert [c["application_id"] for c in by_category["items"]] == [ids[0]]
    by_stage = await client.call("list_candidates", job_id=job["id"], stage_id=stages["interview"])
    assert by_stage["items"] == by_category["items"]
    reviewed = await client.call("list_candidates", job_id=job["id"], needs_review=False)
    banded = await client.call("list_candidates", job_id=job["id"], band="A")
    assert len(reviewed["items"]) + len(banded["items"]) <= 6

    start = datetime.now(UTC) + timedelta(days=3)
    interview = await client.call(
        "schedule_interview",
        application_id=ids[0],
        kind="technical",
        interviewer_ids=[stack.uid("maryam")],
        duration_min=45,
        window={"from": start.isoformat(), "to": (start + timedelta(days=4)).isoformat()},
        slots_count=2,
        meeting_url="https://meet.example.com/agent",
    )
    waiting = await client.call("get_application", application_id=ids[0], include=["scorecards"])
    assert not waiting["interviews"]
    await confirm(stack, interview, "schedule_interview")
    detail = await client.call(
        "get_application", application_id=ids[0], include=["scorecards", "timeline"]
    )
    assert detail["scorecards_summary"]["pending"] == 1
    assert detail["interviews"][0]["kind"] == "technical"
    assert detail["timeline"]
    assert "screening" not in detail
    unknown = await client.call("get_application", application_id="app_missing")
    assert "error" in unknown


async def test_agent_rejection_proposals_and_offer_drafts(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Agent Proposal Role")
    keep = await factory.apply(
        job["id"], name="Proposal Keep", phone="09126668810", email="proposal.keep@example.com"
    )
    drop = await factory.apply(
        job["id"], name="Proposal Drop", phone="09126668811", email="proposal.drop@example.com"
    )
    await stack.settle()
    client = await _agent(stack)
    sensitive = await client.call(
        "propose_rejection",
        application_id=drop["application_id"],
        reason_code="skills_mismatch",
        rationale="The candidate's age does not fit the team.",
    )
    assert sensitive["error"]["type"].endswith("/validation-error")
    proposal = await client.call(
        "propose_rejection",
        application_id=drop["application_id"],
        reason_code="skills_mismatch",
        rationale="No production Python experience is shown in the résumé.",
    )
    assert proposal["status"] == "queued_for_review"
    assert proposal["review_url"].endswith(f"/jobs/{job['id']}/review")

    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/applications/{drop['application_id']}/reject",
        json={"reason_code": "skills_mismatch", "notify": False},
    )
    assert res.status_code == 200, res.text
    closed = await client.call(
        "propose_rejection",
        application_id=drop["application_id"],
        reason_code="skills_mismatch",
        rationale="No production Python experience.",
    )
    assert closed["error"]["type"].endswith("/invalid-stage-transition")
    refused = await client.call(
        "reject_candidate", application_id=drop["application_id"], reason_code="skills_mismatch"
    )
    assert refused["error"]["type"].endswith("/invalid-stage-transition")

    stages = {
        s["category"]: s["id"]
        for s in reversed((await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    await sara.post(
        f"/v1/applications/{keep['application_id']}/move", json={"to_stage_id": stages["offer"]}
    )
    res = await sara.post(
        f"/v1/applications/{keep['application_id']}/offers",
        json={
            "salary": {"amount": 800_000_000, "currency": "IRR"},
            "start_date": (datetime.now(UTC) + timedelta(days=40)).date().isoformat(),
        },
    )
    assert res.status_code == 201, res.text
    offer = res.json()
    early = await client.call("send_offer", offer_id=offer["id"], channels=["email"])
    assert early["error"]["type"].endswith("/offer-not-approved")
    await sara.post(f"/v1/offers/{offer['id']}/submit")
    owner = await stack.as_user("negar")
    res = await owner.post(f"/v1/offers/{offer['id']}/approve", json={})
    assert res.status_code == 200, res.text
    expires = datetime.now(UTC) + timedelta(days=5)
    drafted = await client.call(
        "send_offer", offer_id=offer["id"], channels=["email"], expires_at=expires.isoformat()
    )
    assert drafted["status"] == "requires_human"
    draft = (await sara.get(f"/v1/action-drafts/{drafted['draft_id']}")).json()
    assert draft["kind"] == "send_offer"
    assert (await sara.get(f"/v1/offers/{offer['id']}")).json()["status"] == "approved"
    report = await client.call(
        "get_pipeline_report",
        job_id=job["id"],
        start=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
        end=(datetime.now(UTC) + timedelta(days=1)).isoformat(),
    )
    assert report["data_as_of"]


async def test_mcp_checks_scopes_membership_and_organization(stack: Stack) -> None:
    client = await stack.register_agent()
    narrow = await stack._authorize(
        stack.people["sara"], client, "openid kadr.jobs:read", redirect=AGENT_REDIRECT
    )
    reader = Mcp(stack, narrow)
    assert "items" in await reader.call("list_jobs", status="all")
    denied = await reader.call("create_job", title="Not allowed")
    assert denied["error"]["type"].endswith("/insufficient-scope")
    assert denied["error"]["required_scope"] == "kadr.jobs:write"

    stranger = Mcp(stack, await stack.token("parisa", actor="agent"), org=stack.org)
    outsider = await stranger.call("list_jobs")
    assert outsider["error"]["type"].endswith("/not-org-member")

    by_query = Mcp(stack, await stack.token("sara", actor="agent"))
    del by_query.headers["X-Resana-Org"]
    assert "items" in await by_query.call("list_jobs", status="all")


async def test_agent_looks_up_every_id_the_other_tools_need(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Agent Lookup Role")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    owner = await stack.as_user("negar")
    res = await owner.post("/v1/departments", json={"name": "Agent Lookup Department"})
    assert res.status_code == 201, res.text
    department = res.json()
    res = await owner.post("/v1/locations", json={"name": "Agent Lookup Office", "city": "Shiraz"})
    assert res.status_code == 201, res.text
    location = res.json()
    res = await owner.post(
        "/v1/job-templates",
        json={"name": "Agent Lookup Template", "title": "Lookup analyst", "criteria": CRITERIA},
    )
    assert res.status_code == 201, res.text
    template = res.json()
    applied = await factory.apply(
        job["id"], name="Lookup Person", phone="09126668830", email="lookup.person@example.com"
    )
    await stack.settle()

    client = await _agent(stack)
    seen = await client.call("get_job", job_id=job["id"])
    assert seen["title"] == "Agent Lookup Role"
    assert seen["status"] == "open"
    assert seen["description_en"]
    assert {c["kind"] for c in seen["criteria"]} <= {"must", "nice"}
    assert seen["criteria"]
    assert seen["criteria_confirmed"] is True
    categories = [s["category"] for s in seen["stages"]]
    assert categories[0] == "applied"
    assert {"interview", "offer", "hired"} <= set(categories)
    assert sum(s["applications"] for s in seen["stages"]) == 1
    assert {t["user_id"]: t["role_in_job"] for t in seen["team"]} == {
        stack.uid("sara"): "owner_recruiter",
        stack.uid("maryam"): "interviewer",
    }
    assert any(ch["channel"] == "careers" for ch in seen["channels"])
    assert "email" not in json.dumps(seen)
    assert "error" in await client.call("get_job", job_id="job_missing")

    structure = await client.call("get_org_structure")
    assert {"department_id": department["id"], "name": "Agent Lookup Department"}.items() <= next(
        d for d in structure["departments"] if d["department_id"] == department["id"]
    ).items()
    assert next(x for x in structure["locations"] if x["location_id"] == location["id"]) == {
        "location_id": location["id"],
        "name": "Agent Lookup Office",
        "city": "Shiraz",
    }
    templates = await client.call("list_job_templates")
    listed = next(t for t in templates["items"] if t["template_id"] == template["id"])
    assert listed["name"] == "Agent Lookup Template"
    assert listed["criteria"] == len(CRITERIA)
    from_template = await client.call(
        "create_job",
        title="From the template",
        template_id=template["id"],
        department_id=department["id"],
        location_id=location["id"],
    )
    assert from_template["status"] == "draft"
    drafted = await client.call("get_job", job_id=from_template["job_id"])
    assert drafted["department"] == "Agent Lookup Department"
    assert drafted["location"] == "Agent Lookup Office"

    members = await client.call("list_members")
    roles = {m["user_id"]: m["role"] for m in members["items"]}
    assert roles[stack.uid("negar")] == "owner"
    assert roles[stack.uid("maryam")] == "interviewer"
    assert "email" not in json.dumps(members)
    only = await client.call("list_members", role="interviewer")
    assert only["items"]
    assert {m["role"] for m in only["items"]} == {"interviewer"}

    reasons = await client.call("list_rejection_reasons")
    assert "skills_mismatch" in {r["code"] for r in reasons["items"]}
    assert all(isinstance(r["candidate_facing"], bool) for r in reasons["items"])

    queue = await client.call("list_review_queue", job_id=job["id"])
    assert {q["job_id"] for q in queue["items"]} <= {job["id"]}
    assert {q["application_id"] for q in queue["items"]} <= {applied["application_id"]}
    serialized = json.dumps(queue, ensure_ascii=False)
    assert "lookup.person@example.com" not in serialized
    assert "09126668830" not in serialized
    assert "error" in await client.call("list_review_queue", sort="random")
    assert "error" in await client.call("list_review_queue", job_id="job_missing")

    tasks = await client.call("list_my_tasks")
    assert set(tasks) == {
        "reviews_waiting",
        "scorecards_pending",
        "upcoming_interviews",
        "upcoming_interviews_total",
        "approvals_waiting",
        "drafts_waiting",
        "stale_applications",
        "human_review_requests",
    }
    assert tasks["reviews_waiting"] >= len(queue["items"])

    start = datetime.now(UTC) + timedelta(days=3)
    slots = await client.call(
        "find_interview_slots",
        interviewer_ids=[stack.uid("maryam")],
        duration_min=45,
        start=start.isoformat(),
        end=(start + timedelta(days=5)).isoformat(),
        count=3,
    )
    assert 1 <= len(slots["items"]) <= 3
    for slot in slots["items"]:
        begins, ends = (datetime.fromisoformat(slot[k]) for k in ("start", "end"))
        assert ends - begins == timedelta(minutes=45)
        assert begins >= start
    assert "error" in await client.call("find_interview_slots", interviewer_ids=[])
    assert "error" in await client.call(
        "find_interview_slots", interviewer_ids=[stack.uid("maryam")], duration_min=5
    )


async def test_agent_runs_interviews_offers_and_reads_the_reports(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Agent Offer Desk Role")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    applied = await factory.apply(
        job["id"], name="Offer Desk Person", phone="09126668840", email="offer.desk@example.com"
    )
    app_id = applied["application_id"]
    await stack.settle()
    client = await _agent(stack)
    stages = {
        s["category"]: s["stage_id"]
        for s in (await client.call("get_job", job_id=job["id"]))["stages"][::-1]
    }
    await client.call("move_candidate", application_id=app_id, to_stage_id=stages["interview"])
    start = datetime.now(UTC) + timedelta(days=3)
    interview = await client.call(
        "schedule_interview",
        application_id=app_id,
        kind="technical",
        interviewer_ids=[stack.uid("maryam")],
        duration_min=60,
        window={"from": start.isoformat(), "to": (start + timedelta(days=5)).isoformat()},
    )
    assert (await client.call("list_interviews", job_id=job["id"]))["items"] == []
    await confirm(stack, interview, "schedule_interview")
    listed = await client.call("list_interviews", job_id=job["id"])
    [row] = listed["items"]
    interview = {"interview_id": row["interview_id"]}
    assert row["status"] == "proposed"
    assert row["display_name"] == "Offer Desk Person"
    assert row["interviewers"] == [
        {"user_id": stack.uid("maryam"), "name": row["interviewers"][0]["name"]}
    ]
    assert row["scorecards"] == {"submitted": 0, "expected": 1}
    assert "offer.desk@example.com" not in json.dumps(listed)
    assert (await client.call("list_interviews", job_id=job["id"], status="scheduled"))[
        "items"
    ] == []
    interviewer = await _agent(stack, user="maryam")
    own = (await interviewer.call("list_interviews", mine=True))["items"]
    assert interview["interview_id"] in {i["interview_id"] for i in own}
    assert all(stack.uid("maryam") in {p["user_id"] for p in i["interviewers"]} for i in own)

    cancelled = await client.call(
        "cancel_interview", interview_id=interview["interview_id"], reason="The panel changed"
    )
    assert (await client.call("list_interviews", job_id=job["id"]))["items"][0][
        "status"
    ] == "proposed"
    await confirm(stack, cancelled, "cancel_interview")
    [closed] = (await client.call("list_interviews", job_id=job["id"], status="cancelled"))["items"]
    assert closed["interview_id"] == interview["interview_id"]
    again = await client.call("cancel_interview", interview_id=interview["interview_id"])
    assert again["error"]["type"].endswith("/conflict")
    assert "error" in await client.call("cancel_interview", interview_id="int_missing")
    assert "error" in await interviewer.call(
        "cancel_interview", interview_id=interview["interview_id"]
    )

    debrief = await client.call("get_debrief", application_id=app_id)
    assert debrief["display_name"] == "Offer Desk Person"
    assert debrief["scorecards"] == []
    assert debrief["summary"]["available"] is False
    assert "notes" not in debrief

    early = await client.call(
        "draft_offer",
        application_id=app_id,
        amount=800_000_000,
        start_date="2027-01-10",
        probation_months=3,
    )
    assert early["error"]["type"].endswith("/invalid-stage-transition")
    await client.call("move_candidate", application_id=app_id, to_stage_id=stages["offer"])
    for wrong in (
        {"start_date": "10 January"},
        {"start_date": "2027-02-30"},
        {"start_date": "2027-01-10", "currency": "EUR"},
        {"start_date": "2027-01-10", "employment_type": "gig"},
        {"start_date": "2027-01-10", "probation_months": 9},
    ):
        refused = await client.call(
            "draft_offer",
            application_id=app_id,
            **{"amount": 800_000_000, "probation_months": 3, **wrong},
        )
        assert refused["error"]["type"].endswith("/validation-error"), wrong
    drafted = await client.call(
        "draft_offer",
        application_id=app_id,
        salary_toman=80_000_000,
        start_date="2027-01-10",
        probation_months=3,
        benefits="Lunch and insurance",
    )
    assert drafted["status"] == "draft"
    assert drafted["salary_in_words"]["fa"] == "۸۰ میلیون تومان در ماه"
    assert drafted["review_url"].endswith(f"/offers/{drafted['offer_id']}")
    twice = await client.call(
        "draft_offer",
        application_id=app_id,
        salary_toman=80_000_000,
        start_date="2027-01-10",
        probation_months=3,
    )
    assert twice["error"]["type"].endswith("/conflict")

    offers = await client.call("list_offers", job_id=job["id"])
    [offer] = offers["items"]
    assert offer["offer_id"] == drafted["offer_id"]
    assert offer["status"] == "draft"
    assert offer["ready_to_send"] is False
    assert offer["display_name"] == "Offer Desk Person"
    assert (offer["salary"] is None) is offer["amount_hidden"]
    if not offer["amount_hidden"]:
        assert offer["salary"] == {"amount": 800_000_000, "currency": "IRR"}
    hidden = await interviewer.call("list_offers", job_id=job["id"])
    assert all(o["amount_hidden"] and o["salary"] is None for o in hidden.get("items", []))
    assert "error" in await client.call("list_offers", status="lost")
    assert (await client.call("list_offers", status="sent", job_id=job["id"]))["items"] == []

    submitted = await client.call("submit_offer", offer_id=drafted["offer_id"])
    assert submitted["status"] == "pending_approval"
    assert submitted["approvers"] >= 1
    assert (await client.call("submit_offer", offer_id=drafted["offer_id"]))["error"][
        "type"
    ].endswith("/conflict")
    owner = await stack.as_user("negar")
    res = await owner.post(f"/v1/offers/{drafted['offer_id']}/approve", json={})
    assert res.status_code == 200, res.text
    [ready] = (await client.call("list_offers", status="approved", job_id=job["id"]))["items"]
    assert ready["ready_to_send"] is True
    assert ready["approval"] == "approved"
    handed = await client.call(
        "send_offer", offer_id=drafted["offer_id"], channels=["email", "sms"]
    )
    assert handed["status"] == "requires_human"

    overview = await client.call("get_jobs_overview")
    mine = next(j for j in overview["items"] if j["job_id"] == job["id"])
    assert mine["applications"] == 1
    assert mine["offers"] == 1
    assert mine["hires"] == 0
    assert overview["data_as_of"]
    sources = await client.call("get_source_report", job_id=job["id"])
    assert sum(row["applies"] for row in sources["sources"]) == 1
    activity = await client.call(
        "get_team_activity",
        job_id=job["id"],
        start=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
        end=(datetime.now(UTC) + timedelta(days=30)).isoformat(),
    )
    assert activity["scorecards_submitted"] == 0
    outcome = await client.call("get_offer_report", job_id=job["id"])
    assert outcome["sent"] == 0
    assert outcome["acceptance_rate"] is None
    assert "800000000" not in json.dumps(outcome)
    for tool in ("get_jobs_overview", "get_source_report", "get_team_activity", "get_offer_report"):
        assert (await interviewer.call(tool))["error"]["type"].endswith("/forbidden"), tool


async def test_agent_pauses_closes_copies_and_transfers(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Agent Controls Role")
    other = await factory.open_job(title="Agent Controls Second Role")
    applied = await factory.apply(
        job["id"], name="Controls Person", phone="09126668850", email="controls@example.com"
    )
    app_id = applied["application_id"]
    await stack.settle()
    client = await _agent(stack)

    copy = await client.call("duplicate_job", job_id=job["id"])
    assert copy["status"] == "draft"
    assert copy["job_id"] != job["id"]
    assert copy["title"].startswith("Agent Controls Role")
    assert copy["edit_url"].endswith(f"/jobs/{copy['job_id']}/edit")
    twin = await client.call("get_job", job_id=copy["job_id"])
    assert len(twin["criteria"]) == len(
        (await client.call("get_job", job_id=job["id"]))["criteria"]
    )
    assert sum(s["applications"] for s in twin["stages"]) == 0

    same = await client.call("transfer_application", application_id=app_id, to_job_id=job["id"])
    assert same["error"]["type"].endswith("/conflict")
    moved = await client.call(
        "transfer_application", application_id=app_id, to_job_id=other["id"], rescreen=False
    )
    assert moved["job"] == {"id": other["id"], "title": "Agent Controls Second Role"}
    assert moved["stage"]["category"] == "applied"
    assert moved["screening_status"] == "skipped"
    there = await client.call("list_candidates", job_id=other["id"])
    assert [c["application_id"] for c in there["items"]] == [app_id]
    assert (await client.call("list_candidates", job_id=job["id"]))["items"] == []
    missing = await client.call(
        "transfer_application", application_id=app_id, to_job_id="job_missing"
    )
    assert "error" in missing

    paused = await client.call("pause_job", job_id=job["id"])
    assert paused["status"] == "paused"
    assert (await client.call("pause_job", job_id=job["id"]))["error"]["type"].endswith("/conflict")
    resumed = await client.call("resume_job", job_id=job["id"])
    assert resumed["status"] == "open"
    assert resumed["version"] > paused["version"]
    assert "error" in await client.call("close_job", job_id=other["id"], reason="bored")
    closed = await client.call("close_job", job_id=other["id"], reason="cancelled")
    assert closed["status"] == "closed"
    assert closed["open_applications"] == 1
    assert closed["suggest_result_message"] is True
    assert (await client.call("get_job", job_id=other["id"]))["closed_reason"] == "cancelled"
    assert (await client.call("resume_job", job_id=other["id"]))["error"]["type"].endswith(
        "/conflict"
    )
    sara = await stack.as_user("sara")
    assert (await sara.get(f"/v1/applications/{app_id}")).json()["status"] == "active"

    viewer = await _agent(stack, user="amir")
    for tool, arguments in (
        ("pause_job", {"job_id": job["id"]}),
        ("close_job", {"job_id": job["id"], "reason": "cancelled"}),
        ("duplicate_job", {"job_id": job["id"]}),
        ("transfer_application", {"application_id": app_id, "to_job_id": job["id"]}),
    ):
        assert "error" in await viewer.call(tool, **arguments), tool
    assert (await client.call("get_job", job_id=job["id"]))["status"] == "open"


async def test_an_assistant_is_offered_toman_only(stack: Stack) -> None:
    client = await _agent(stack)
    tools = {t["name"]: t["inputSchema"] for t in (await client.rpc("tools/list"))["tools"]}
    for name in (
        "create_job",
        "update_job",
        "draft_offer",
        "update_offer",
        "check_offer_pay",
        "update_job_ad",
    ):
        money = {
            field
            for field in tools[name]["properties"]
            if field.startswith(("salary", "amount", "cost", "pay_"))
        }
        assert money, name
        assert all(field.endswith(("_toman", "_period")) for field in money), (name, money)
