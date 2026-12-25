from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import pytest
from api_harness import CRITERIA, DESCRIPTION, Factory, Stack
from every_tool import Addresses, NoValueError, Repeats, arguments, choices, example, refused
from pydantic import TypeAdapter
from test_interviews_offers_messages import interview_with
from test_mcp import Mcp, _agent

from kadr_api.db import tenant_session
from kadr_api.mcp.actions import api_routes, body_type, shape
from kadr_api.mcp.catalog import ACTIONS
from kadr_api.mcp.server import TOOL_CLASSES
from kadr_api.models import EarlierApplicant
from kadr_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

NOT_CALLED = {
    "assign_review_request": "needs a rejected candidate's own request from the portal; the route "
    "is called in test_applications_candidates",
    "resolve_review_request": "the same request; the route is called in test_applications_candidates",
    "reassign_approval": "needs an offer that waits for an approver; the route is called in "
    "test_offer_approval_steps",
}
STAGES = [
    {"name": "New", "category": "applied"},
    {"name": "Hired", "category": "hired"},
    {"name": "Not this time", "category": "rejected"},
]


async def made(answer: Any) -> dict[str, Any]:
    assert answer.status_code in (200, 201, 202), answer.text
    return dict(answer.json())


async def prepared(stack: Stack, factory: Factory) -> dict[str, Any]:
    sara = await stack.as_user("sara")
    owner = await stack.as_user("negar")
    job = await factory.open_job(title="Every Tool Role")
    other = await factory.open_job(title="Every Tool Second Role")
    closing = await factory.open_job(title="Every Tool Closing Role")
    draft = await made(
        await sara.post(
            "/v1/jobs", json={"title": "Every Tool Draft", "description_en": DESCRIPTION}
        )
    )
    people = [
        await factory.apply(
            job["id"],
            name=name,
            phone=f"0935888{number:04}",
            email=f"every.{number}@example.com",
        )
        for number, name in enumerate(("Nika Rad", "Omid Safa", "Laleh Tavana"), start=1)
    ]
    await stack.settle()
    first, second, third = (p["application_id"] for p in people)
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("maryam"), "role_in_job": "interviewer"},
            ]
        },
    )
    application = await made(await sara.get(f"/v1/applications/{first}"))
    stages = (await made(await sara.get(f"/v1/jobs/{job['id']}/pipeline")))["stages"]
    by_kind = {s["category"]: s["id"] for s in stages}
    ads = (await made(await sara.get(f"/v1/jobs/{job['id']}/publications")))["items"]
    note = await made(
        await sara.post(f"/v1/applications/{first}/notes", json={"body": "Looks careful"})
    )
    for kind in ("interview", "offer"):
        moved = await sara.post(
            f"/v1/applications/{second}/move", json={"to_stage_id": by_kind[kind]}
        )
        assert moved.status_code == 200, moved.text
    offer = await made(
        await sara.post(
            f"/v1/applications/{second}/offers",
            json={
                "salary": {"amount": 700_000_000, "currency": "IRR"},
                "start_date": (datetime.now(UTC) + timedelta(days=30)).date().isoformat(),
            },
        )
    )
    earlier = await _earlier(stack, job["id"], application["candidate"]["id"], first)
    free = await made(
        await sara.get(
            "/v1/availability",
            params={
                "interviewer_ids": stack.uid("maryam"),
                "duration_min": 45,
                "count": 2,
                "from": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            },
        )
    )
    slots = [{"start": f["start"], "end": f["end"]} for f in free["items"]]
    interview = await interview_with(sara, first, [stack.uid("maryam")], slots)
    message = await made(
        await sara.post(
            f"/v1/applications/{first}/messages",
            json={
                "channels": ["email"],
                "subject": "Your application",
                "body": "We read your application and write to you soon.",
                "scheduled_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            },
        )
    )
    field = await made(
        await owner.post("/v1/custom-fields", json={"label": "Notice period", "from_resume": True})
    )
    pipeline = await made(
        await owner.post("/v1/pipelines", json={"name": "Every tool", "stages": STAGES})
    )
    department = await made(await owner.post("/v1/departments", json={"name": "Every tool"}))
    location = await made(
        await owner.post("/v1/locations", json={"name": "Every tool office", "city": "Karaj"})
    )
    site = await sara.get("/v1/careers-site")
    assert site.status_code == 200, site.text
    return {
        "job_id": job["id"],
        "to_job_id": other["id"],
        "draft_job_id": draft["id"],
        "closing_job_id": closing["id"],
        "application_id": first,
        "offer_application_id": second,
        "third_application_id": third,
        "candidate_id": application["candidate"]["id"],
        "stage_id": by_kind["screening"] if "screening" in by_kind else stages[1]["id"],
        "publication_id": ads[0]["id"],
        "note_id": note["id"],
        "row_id": earlier,
        "department_id": department["id"],
        "location_id": location["id"],
        "pipeline_id": pipeline["id"],
        "to_stage_id": by_kind["interview"],
        "offer_id": offer["id"],
        "item_id": offer["id"],
        "other_candidate_id": application["candidate"]["id"],
        "interview_id": interview["id"],
        "interviewer_ids": [stack.uid("maryam")],
        "user_id": stack.uid("maryam"),
        "message_id": message["items"][0]["id"],
        "field_id": field["id"],
        "title": "Every Tool Made Role",
        "criteria": CRITERIA,
    }


async def _earlier(stack: Stack, job_id: str, candidate_id: str, app_id: str) -> str:
    row = EarlierApplicant(
        id=new_id("ear"),
        tenant_id=stack.org,
        job_id=job_id,
        candidate_id=candidate_id,
        application_id=app_id,
    )
    async with tenant_session(stack.app.state.sessionmaker, stack.org) as session:
        session.add(row)
    return row.id


def body_of(tool: str, choice: str, world: dict[str, Any]) -> Any:
    action = ACTIONS[tool]
    key = action.route[choice] if isinstance(action.route, dict) else action.route
    model = body_type(api_routes()[shape(key)])
    if model is None:
        return None
    schema = TypeAdapter(model).json_schema()
    return example(schema, schema, "values", world)


def given_values(world: dict[str, Any]) -> dict[str, dict[str, Any]]:
    job, app = world["job_id"], world["application_id"]
    rule = {
        "name": "Thank the new applicant",
        "trigger": "stage_entered",
        "job_id": job,
        "stage_id": world["stage_id"],
        "actions": [{"type": "add_tag", "tag": "thanked"}],
    }
    soon = datetime.now(UTC) + timedelta(days=4)
    return {
        "create_job": {"salary_min_toman": 25_000_000, "salary_max_toman": 35_000_000},
        "update_job": {"job_id": world["draft_job_id"], "city": "Tehran"},
        "publish_job": {"channels": [{"channel": "careers"}]},
        "move_candidate": {"application_id": world["third_application_id"]},
        "propose_rejection": {"reason_code": "skills", "rationale": "The must-have is missing"},
        "reject_candidate": {"reason_code": "skills"},
        "schedule_interview": {
            "application_id": world["third_application_id"],
            "kind": "video",
            "duration_min": 60,
            "meeting_url": "https://meet.example.com/every",
        },
        "draft_offer": {
            "application_id": world["third_application_id"],
            "salary_toman": 70_000_000,
            "start_date": soon.date().isoformat(),
            "probation_months": 3,
        },
        "import_candidate": {
            "profile": {"name": "Parisa Navid", "headline": "Developer"},
            "source": {"provider": "github", "url": "https://github.com/parisa-navid"},
        },
        "import_applicants": {
            "provider": "jobinja",
            "applicants": [{"name": "Kian Farhadi", "email": "kian.farhadi@example.com"}],
        },
        "try_automation": rule,
        "create_automation": rule,
        "update_automation": {"rule_id": "rule_every_tool", **rule},
        "run_report": {"measures": ["applications"]},
        "save_report": {"name": "Every tool report", "spec": {"measures": ["applications"]}},
        "compare_candidates": {"ids": f"{app},{world['third_application_id']}"},
        "search_applications": {"q": "Nika"},
        "search_candidates": {"q": "Nika"},
        "check_offer_pay": {"amount_toman": 70_000_000},
        "preview_message": {"body": "Hello", "application_id": app},
        "update_job_ad": {"variant_text": "We are looking for a careful person."},
        "mark_job_ad_posted": {"url": "https://jobinja.ir/jobs/every-tool"},
        "update_application": {"tags": ["python"]},
        "update_many_applications": {
            "action": "tag",
            "application_ids": [app],
            "params": {"tag": "python"},
        },
        "decide_screening": {"decision": "accept"},
        "update_interview": {"meeting_url": "https://meet.example.com/other"},
        "send_message": {"subject": "Hello", "body": "We will write to you this week."},
        "save_message_template": {
            "kind": "followup",
            "channel": "email",
            "body": "We will write to you this week.",
        },
        "close_job": {"job_id": world["closing_job_id"], "reason": "cancelled"},
        "export_applications": {"kind": "applications_csv"},
        "invite_teammate": {"role": "viewer"},
        "save_custom_field": {"label": "Driving licence"},
        "save_interview_kit": {"stage_id": world["to_stage_id"]},
        "save_job_template": {"name": "Every tool template"},
        "save_offer_template": {
            "name": "Every tool letter",
            "body_html": "<p>We offer you this role in our team.</p>",
        },
        "set_application_form": {
            "fields": [{"key": "name", "required": True}, {"key": "phone", "required": True}]
        },
        "update_offer": {"salary_toman": 72_000_000},
        "write_automation": {"sentence": "Tag everyone who reaches the interview stage"},
        "set_application_field": {"value": "One month"},
        "hide_next_step": {"key": f"screening:{job}"},
        "update_careers_site": {"benefits": []},
        "publish_careers_site restore": {"version": "1"},
        "create_referral_link": {"referrer_user_id": world["user_id"]},
        "add_referral": {"referrer_user_id": world["user_id"], "email": "referred@example.com"},
        "save_view": {"name": "Every tool view", "scope": "applications"},
        "set_my_preferences": {"theme": "dark"},
        "record_hire": {"start_date": soon.date().isoformat()},
        "submit_scorecard": {
            "attributes": [{"name": "Debugging", "score": 4}],
            "recommendation": "yes",
        },
        "set_hiring_team": {
            "members": [{"user_id": world["user_id"], "role_in_job": "interviewer"}]
        },
        "update_candidate": {"city": "Tehran"},
        "change_settings hiring": {"values": {"locale": "fa"}},
        "change_settings retention": {
            "values": {"rejected_months": 12, "pool_months": 24, "hired_export_days": 90}
        },
        "change_settings rejection_reasons": {
            "values": [
                {
                    "code": "skills",
                    "label_fa": "مهارت",
                    "label_en": "Skills",
                    "candidate_facing": False,
                    "active": True,
                }
            ]
        },
        "change_settings add_department": {"values": {"name": "Operations", "active": True}},
        "change_settings add_location": {
            "values": {
                "name": "Qom office",
                "city": "Qom",
                "timezone": "Asia/Tehran",
                "active": True,
            }
        },
        "change_settings department": {
            "item_id": world["department_id"],
            "values": {"name": "Support", "active": True},
        },
        "change_settings location": {
            "item_id": world["location_id"],
            "values": {
                "name": "Karaj office",
                "city": "Karaj",
                "timezone": "Asia/Tehran",
                "active": True,
            },
        },
        "change_settings add_pipeline": {"values": {"name": "Short", "stages": STAGES}},
        "change_settings pipeline": {
            "item_id": world["pipeline_id"],
            "values": {"name": "Short", "stages": STAGES},
        },
        "find_interview_slots": {"count": 2},
    }


async def test_every_tool_reaches_its_route_with_valid_values(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    repeats = Repeats(monkeypatch)
    addresses = Addresses(monkeypatch)
    world = await prepared(stack, factory)
    client: Mcp = await _agent(stack, "negar")
    tools = (await client.rpc("tools/list"))["tools"]
    table = given_values(world)
    failed: dict[str, str] = {}
    called: set[str] = set()
    for tool in tools:
        name = tool["name"]
        if name in NOT_CALLED:
            continue
        choice, options = choices(tool)
        for option in options:
            label = f"{name} {option}".strip()
            given = {**table.get(name, {}), **table.get(label, {})}
            if choice:
                given[choice] = option
            try:
                if name in ACTIONS and "values" in tool["inputSchema"]["properties"]:
                    given.setdefault("values", body_of(name, option, world))
                filled = arguments(tool, world, given)
                client.headers.pop("Idempotency-Key", None)
                if wrong := await addresses(
                    ACTIONS.get(name), option, filled, partial(client.call, name)
                ):
                    failed[f"{label} address"] = wrong
                client.headers["Idempotency-Key"] = f"every:{label}"
                answer = await client.call(name, **filled)
            except NoValueError as exc:
                failed[label] = f"no value for {exc}"
                continue
            called.add(name)
            if said := refused(answer):
                failed[label] = said
            elif TOOL_CLASSES[name] != "read" and (
                wrong := await repeats(partial(client.call, name, **filled), answer)
            ):
                failed[label] = wrong
    assert failed == {}
    assert called | set(NOT_CALLED) == {t["name"] for t in tools}
