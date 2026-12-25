from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Factory, Stack

from kadr_common.platform import AiResult, PlatformError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def ai_answers(monkeypatch: pytest.MonkeyPatch, stack: Stack, output: Any) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    async def ai(prompt_id: str, payload: dict[str, Any], **_: Any) -> AiResult:
        seen.append({"prompt": prompt_id, **payload})
        if isinstance(output, Exception):
            raise output
        value = output(payload) if callable(output) else output
        return AiResult.model_validate(
            {"output": value, "prompt_version": f"{prompt_id}@1", "model_version": "test/free"}
        )

    monkeypatch.setattr(stack.app.state.platform, "ai", ai)
    return seen


async def job_stages(api: Any, job_id: str) -> dict[str, str]:
    rows = (await api.get(f"/v1/jobs/{job_id}/pipeline")).json()["stages"]
    return {s["name_en"]: s["id"] for s in rows}


async def set_tags(api: Any, application_id: str, tags: list[str]) -> None:
    path = f"/v1/applications/{application_id}"
    version = (await api.get(path)).json()["version"]
    res = await api.patch(path, json={"tags": tags}, headers={"If-Match": f'"{version}"'})
    assert res.status_code == 200, res.text


async def test_waiting_in_a_stage_runs_once_and_respects_conditions(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Waiting Room Role")
    sara = await stack.as_user("sara")
    stages = await job_stages(sara, job["id"])
    people = [
        await factory.apply(job["id"], name=n, phone=p, email=e)
        for n, p, e in (
            ("Waiting Mina", "09127780101", "waiting.mina@example.com"),
            ("Waiting Omid", "09127780102", "waiting.omid@example.com"),
        )
    ]
    await stack.settle()
    mina, omid = (p["application_id"] for p in people)
    await set_tags(sara, omid, ["on hold"])
    body = {
        "name": "Stuck in Screening",
        "trigger": "time_in_stage",
        "stage_id": stages["Screening"],
        "after_hours": 48,
        "conditions": [{"field": "tag", "op": "is_not", "value": "on hold"}],
        "actions": [
            {"type": "add_tag", "tag": "waiting long"},
            {"type": "ask_review"},
            {
                "type": "send_message",
                "body": "Hi {{candidate.first_name}}, we are still reading for {{job.title}}.",
                "subject": "Still reading",
            },
        ],
    }
    res = await sara.post("/v1/automation-rules", json=body)
    assert res.status_code == 201, res.text
    rule = res.json()
    assert rule["job_id"] == job["id"]
    for app_id in (mina, omid):
        moved = await sara.post(
            f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["Screening"]}
        )
        assert moved.status_code == 200, moved.text
    now = datetime.now(UTC)
    assert await stack.run_job("automations", now + timedelta(hours=24)) == 0
    assert await stack.run_job("automations", now + timedelta(hours=49)) == 1
    assert await stack.run_job("automations", now + timedelta(hours=50)) == 0
    detail = (await sara.get(f"/v1/applications/{mina}")).json()
    assert "waiting long" in detail["tags"]
    assert detail["needs_review"] is True
    untouched = (await sara.get(f"/v1/applications/{omid}")).json()
    assert untouched["tags"] == ["on hold"]
    sent = (await sara.get(f"/v1/applications/{mina}/messages")).json()["items"]
    assert any("still reading for Waiting Room Role" in m["body"] for m in sent)
    runs = (await sara.get("/v1/automation-runs", params={"job_id": job["id"]})).json()["items"]
    assert [r["application_id"] for r in runs] == [mina]
    assert runs[0]["rule_name"] == "Stuck in Screening"
    assert runs[0]["checks"][0]["ok"] is True
    listed = (await sara.get("/v1/automation-rules", params={"job_id": job["id"]})).json()["items"]
    assert next(r for r in listed if r["id"] == rule["id"])["runs"] == 1


async def test_company_rule_covers_every_job_and_waits_for_approval(
    stack: Stack, factory: Factory
) -> None:
    admin = await stack.as_user("leila")
    sara = await stack.as_user("sara")
    options = (await admin.get("/v1/automation-rules/options")).json()
    phone = next(s for s in options["stages"] if s["name_en"] == "Phone screen")
    body = {
        "name": "Invite after the first yes",
        "trigger": "stage_entered",
        "stage_id": phone["id"],
        "approval": True,
        "actions": [{"type": "invite_to_schedule"}, {"type": "notify_team", "to": "team"}],
    }
    assert (await sara.post("/v1/automation-rules", json=body)).status_code == 403
    res = await admin.post("/v1/automation-rules", json=body)
    assert res.status_code == 201, res.text
    rule = res.json()
    assert rule["job_id"] is None
    job = await factory.open_job(title="Covered By The Company Rule")
    stages = await job_stages(sara, job["id"])
    applied = await factory.apply(
        job["id"], name="Approval Nima", phone="09127780111", email="approval.nima@example.com"
    )
    await stack.settle()
    moved = (
        await sara.post(
            f"/v1/applications/{applied['application_id']}/move",
            json={"to_stage_id": stages["Phone screen"]},
        )
    ).json()
    assert len(moved["held_actions"]) == 1
    draft_id = moved["held_actions"][0]["draft_id"]
    undone = await sara.post(f"/v1/applications/{applied['application_id']}/undo")
    assert undone.status_code == 200, undone.text
    draft = (await sara.get(f"/v1/action-drafts/{draft_id}")).json()
    assert draft["status"] == "discarded"
    runs = (await sara.get("/v1/automation-runs", params={"job_id": job["id"]})).json()["items"]
    assert runs[0]["status"] == "undone"
    assert (await sara.delete(f"/v1/automation-rules/{rule['id']}")).status_code == 403
    assert (await admin.delete(f"/v1/automation-rules/{rule['id']}")).status_code == 204


async def test_a_rule_is_tried_on_the_past_without_touching_anyone(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Tried On The Past")
    sara = await stack.as_user("sara")
    stages = await job_stages(sara, job["id"])
    ids = [
        (await factory.apply(job["id"], name=f"Past {n}", phone=p, email=f"past.{i}@example.com"))[
            "application_id"
        ]
        for i, (n, p) in enumerate(
            [("Arash", "09127780121"), ("Bita", "09127780122"), ("Cyrus", "09127780123")]
        )
    ]
    await stack.settle()
    for app_id in ids[:2]:
        await sara.post(
            f"/v1/applications/{app_id}/move", json={"to_stage_id": stages["Phone screen"]}
        )
    await set_tags(sara, ids[0], ["priority"])
    before = (await sara.get(f"/v1/applications/{ids[0]}/messages")).json()["items"]
    res = await sara.post(
        "/v1/automation-rules/try",
        json={
            "rule": {
                "trigger": "stage_entered",
                "stage_id": stages["Phone screen"],
                "conditions": [{"field": "tag", "op": "is", "value": "priority"}],
                "actions": [{"type": "send_message", "template_kind": "invite"}],
            },
            "days": 30,
        },
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert (out["examined"], out["matched"], out["messages"]) == (2, 1, 1)
    assert out["blocked_by"] == {"tag": 1}
    assert out["sample"][0]["application_id"] == ids[0]
    assert out["preview"][0]["body"]
    assert "••••" in out["preview"][0]["body"]
    after = (await sara.get(f"/v1/applications/{ids[0]}/messages")).json()["items"]
    assert len(after) == len(before)
    arrivals = (
        await sara.post(
            "/v1/automation-rules/try",
            json={
                "rule": {
                    "trigger": "application_received",
                    "job_id": job["id"],
                    "actions": [{"type": "ask_review"}],
                }
            },
        )
    ).json()
    assert arrivals["matched"] == 3


async def test_a_rule_is_written_from_a_sentence_and_stays_off(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = await factory.open_job(title="Written From A Sentence")
    sara = await stack.as_user("sara")
    stages = await job_stages(sara, job["id"])

    def answer(payload: dict[str, Any]) -> dict[str, Any]:
        ref = next(s["ref"] for s in payload["stages"] if s["name_en"] == "Screening")
        blank = dict.fromkeys(
            ("template", "channels", "subject", "body", "to", "note", "tag", "stage")
        )
        return {
            "name": "Remind after three days",
            "trigger": "time_in_stage",
            "stage": ref,
            "after_hours": 72,
            "match": "all",
            "conditions": [{"field": "reviewed", "op": "is", "value": "false"}],
            "actions": [
                {**blank, "type": "notify_team", "to": "owner", "note": "Please read this one"},
                {**blank, "type": "send_message", "template": "reviewing"},
            ],
            "left_out": ["Rejecting is decided by a person."],
        }

    seen = ai_answers(monkeypatch, stack, answer)
    body = {
        "sentence": "After three days in Screening remind the owner, tell the candidate, then reject",
        "job_id": job["id"],
    }
    res = await sara.post("/v1/automation-rules/write", json=body)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["available"] is True
    assert out["rule"]["stage_id"] == stages["Screening"]
    assert out["rule"]["conditions"][0]["value"] is False
    assert out["rule"]["enabled"] is False
    assert out["rule"]["approval"] is True
    assert out["left_out"] == ["Rejecting is decided by a person."]
    assert seen[0]["prompt"] == "prompts/kadr/automation_writer"
    listed = (await sara.get("/v1/automation-rules", params={"job_id": job["id"]})).json()["items"]
    assert all(r["job_id"] != job["id"] for r in listed)

    refused = await sara.post(
        "/v1/automation-rules/write",
        json={"sentence": "فقط آقایان زیر ۳۰ سال را به مصاحبه ببر", "job_id": job["id"]},
    )
    assert refused.status_code == 422
    ai_answers(monkeypatch, stack, PlatformError(503, "off"))
    off = (await sara.post("/v1/automation-rules/write", json=body)).json()
    assert off == {"available": False, "rule": None, "problems": [], "left_out": []}


async def test_other_teams_cannot_read_or_change_a_jobs_rules(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Private Rules")
    sara = await stack.as_user("sara")
    rule = await sara.post(
        "/v1/automation-rules",
        json={
            "job_id": job["id"],
            "trigger": "application_received",
            "actions": [{"type": "add_tag", "tag": "new"}],
        },
    )
    assert rule.status_code == 201, rule.text
    for key in ("ali", "amir"):
        other = await stack.as_user(key)
        res = await other.delete(f"/v1/automation-rules/{rule.json()['id']}")
        assert res.status_code == 403, key
    maryam = await stack.as_user("maryam")
    assert (await maryam.get("/v1/automation-runs")).status_code == 403
    agent = await stack.as_user("sara", actor="agent")
    made = await agent.post(
        "/v1/automation-rules",
        json={
            "job_id": job["id"],
            "trigger": "application_received",
            "actions": [{"type": "add_tag", "tag": "agent"}],
        },
    )
    assert made.status_code == 201, made.text
    assert made.json()["enabled"] is False


async def test_duplicated_jobs_bring_their_rules(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Original With Rules")
    sara = await stack.as_user("sara")
    stages = await job_stages(sara, job["id"])
    await sara.post(
        "/v1/automation-rules",
        json={
            "stage_id": stages["Screening"],
            "actions": [{"type": "move_to_stage", "stage_id": stages["Phone screen"]}],
            "conditions": [{"field": "source", "op": "is", "value": "referral"}],
        },
    )
    copy = (await sara.post(f"/v1/jobs/{job['id']}/duplicate")).json()
    fresh = await job_stages(sara, copy["id"])
    rules = (await sara.get("/v1/automation-rules", params={"job_id": copy["id"]})).json()["items"]
    mine = next(r for r in rules if r["job_id"] == copy["id"])
    assert mine["stage_id"] == fresh["Screening"]
    assert mine["actions"][0]["stage_id"] == fresh["Phone screen"]


async def test_fields_are_read_from_the_resume_with_a_quote(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = await factory.open_job(title="Own Fields Role")
    sara = await stack.as_user("sara")
    made = {}
    for body in (
        {"label": "مدرک", "label_en": "Python years", "kind": "number", "from_resume": True},
        {"label": "ابزار", "label_en": "Main tool", "kind": "text", "from_resume": True},
        {"label": "توافق حقوق", "label_en": "Agreed pay", "kind": "number"},
    ):
        res = await sara.post("/v1/custom-fields", json={**body, "job_id": job["id"]})
        assert res.status_code == 201, res.text
        made[body["label_en"]] = res.json()
    bad = await sara.post("/v1/custom-fields", json={"label": "سن متقاضی", "job_id": job["id"]})
    assert bad.status_code == 422
    applied = await factory.apply(
        job["id"], name="Quoted Kian", phone="09127780131", email="quoted.kian@example.com"
    )
    await stack.settle()

    def answer(payload: dict[str, Any]) -> dict[str, Any]:
        line = next(x for x in payload["lines"] if "Python" in x["text"])
        refs = {f["label"]: f["ref"] for f in payload["fields"]}
        assert "Agreed pay" not in refs
        return {
            "fields": [
                {"ref": refs["Python years"], "value": "987", "line": line["n"]},
                {"ref": refs["Main tool"], "value": "Python", "line": line["n"]},
            ]
        }

    ai_answers(monkeypatch, stack, answer)
    app_id = applied["application_id"]
    res = await sara.post(f"/v1/applications/{app_id}/fields/read")
    assert res.status_code == 200, res.text
    assert (res.json()["asked"], res.json()["found"]) == (2, 1)
    by_key = {i["field"]["label_en"]: i for i in res.json()["items"]}
    assert by_key["Python years"]["status"] == "not_found"
    assert by_key["Main tool"]["status"] == "proposed"
    assert "Python" in by_key["Main tool"]["quote"]
    waiting = (await sara.get("/v1/custom-fields/proposed", params={"job_id": job["id"]})).json()
    assert [w["value"] for w in waiting["items"]] == ["Python"]
    tool = made["Main tool"]["id"]
    kept = await sara.put(f"/v1/applications/{app_id}/fields/{tool}", json={"value": "Python"})
    assert kept.status_code == 200, kept.text
    item = next(i for i in kept.json()["items"] if i["field"]["id"] == tool)
    assert (item["status"], item["source"]) == ("confirmed", "resume")
    pay = made["Agreed pay"]["id"]
    wrong = await sara.put(f"/v1/applications/{app_id}/fields/{pay}", json={"value": "a lot"})
    assert wrong.status_code == 422
    await sara.put(f"/v1/applications/{app_id}/fields/{pay}", json={"value": "85"})
    report = await sara.post(
        "/v1/report-builder/run",
        json={
            "measures": ["average_field", "applications"],
            "field": f"custom.{made['Agreed pay']['key']}",
            "group_by": f"custom.{made['Main tool']['key']}",
            "job_ids": [job["id"]],
        },
    )
    assert report.status_code == 200, report.text
    row = report.json()["rows"][0]
    assert (row["key"], row["values"]["average_field"]) == ("Python", 85.0)
    maryam = await stack.as_user("maryam")
    assert (await maryam.get(f"/v1/applications/{app_id}/fields")).status_code == 403


async def test_reports_count_group_split_save_and_export(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Counted Role")
    sara = await stack.as_user("sara")
    stages = await job_stages(sara, job["id"])
    ids = [
        (
            await factory.apply(
                job["id"], name=f"Counted {i}", phone=f"0912778014{i}", email=f"c{i}@example.com"
            )
        )["application_id"]
        for i in range(3)
    ]
    await stack.settle()
    await sara.post(f"/v1/applications/{ids[0]}/move", json={"to_stage_id": stages["Phone screen"]})
    spec = {
        "measures": ["applications", "interviewed", "interview_rate"],
        "group_by": "stage",
        "job_ids": [job["id"]],
    }
    res = await sara.post("/v1/report-builder/run", json=spec)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["totals"] == {"applications": 3, "interviewed": 1, "interview_rate": 0.3333}
    assert sum(r["values"]["applications"] for r in out["rows"]) == 3
    split = (
        await sara.post(
            "/v1/report-builder/run",
            json={
                "measures": ["applications"],
                "group_by": "job",
                "split_by": "source",
                "job_ids": [job["id"]],
            },
        )
    ).json()
    assert split["rows"][0]["split"] == {"careers": 3}
    assert split["rows"][0]["label"]["en"] == "Counted Role"
    csv_file = await sara.post("/v1/report-builder/csv", json=spec)
    assert csv_file.status_code == 200
    assert "interviewed" in csv_file.text
    saved = await sara.post("/v1/saved-reports", json={"name": "Stages now", "spec": spec})
    assert saved.status_code == 201, saved.text
    leila = await stack.as_user("leila")
    seen = (await leila.get("/v1/saved-reports")).json()["items"]
    assert saved.json()["id"] not in [r["id"] for r in seen]
    await sara.put(
        f"/v1/saved-reports/{saved.json()['id']}",
        json={"name": "Stages now", "spec": spec, "shared": True},
    )
    seen = (await leila.get("/v1/saved-reports")).json()["items"]
    assert saved.json()["id"] in [r["id"] for r in seen]
    assert (await leila.delete(f"/v1/saved-reports/{saved.json()['id']}")).status_code == 403
    maryam = await stack.as_user("maryam")
    assert (await maryam.post("/v1/report-builder/run", json=spec)).status_code == 403
