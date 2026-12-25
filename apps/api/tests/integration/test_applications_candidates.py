import httpx
import pytest
from api_harness import AI, Factory, Stack, make_resume

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_recruiters_add_tag_follow_and_annotate(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Procurement Officer")
    sara = await stack.as_user("sara")
    leila = await stack.as_user("leila")
    res = await sara.post(f"/v1/jobs/{job['id']}/applications", json={"name": "No Contact"})
    assert res.status_code == 422
    res = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={
            "name": "Hamid Zand",
            "email": "hamid.zand@example.com",
            "phone": "09127771100",
            "city": "Tabriz",
            "headline": "Buyer at a food distributor",
            "note": "Met at the supply chain meetup",
            "source": "referral",
            "referrer_user_id": stack.uid("ali"),
        },
    )
    assert res.status_code == 201, res.text
    created = res.json()
    app_id = created["application_id"]
    assert created["duplicate"] is False
    again = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Hamid Zand", "email": "Hamid.Zand@example.com"},
    )
    assert again.status_code == 409
    assert again.json()["existing_application_id"] == app_id
    await stack.settle()

    version = (await sara.get(f"/v1/applications/{app_id}")).headers["etag"]
    res = await sara.patch(
        f"/v1/applications/{app_id}",
        json={"tags": ["procurement", "tabriz"], "owner_id": stack.uid("sara")},
        headers={"If-Match": version},
    )
    assert res.status_code == 200, res.text
    assert sorted(res.json()["tags"]) == ["procurement", "tabriz"]
    tagged = (await sara.get("/v1/applications", params={"tag": "tabriz"})).json()["items"]
    assert [a["id"] for a in tagged] == [app_id]
    by_source = (
        await sara.get("/v1/applications", params={"source": "referral", "q": "Hamid"})
    ).json()["items"]
    assert any(a["id"] == app_id for a in by_source)
    assert (await sara.get("/v1/applications", params={"status": "hired", "q": "Hamid"})).json()[
        "items"
    ] == []
    res = await sara.post("/v1/tags", json={"name": "procurement", "color": "copper"})
    assert res.status_code == 201
    assert any(t["name"] == "procurement" for t in (await sara.get("/v1/tags")).json()["items"])

    ali = await stack.as_user("ali")
    assert (await ali.post(f"/v1/applications/{app_id}/follow")).status_code == 403
    assert (await leila.post(f"/v1/applications/{app_id}/follow")).status_code == 204
    detail = (await leila.get(f"/v1/applications/{app_id}")).json()
    assert detail["following"] is True
    assert (await leila.delete(f"/v1/applications/{app_id}/follow")).status_code == 204
    assert (await leila.get(f"/v1/applications/{app_id}")).json()["following"] is False

    notes = (await sara.get(f"/v1/applications/{app_id}/notes")).json()["items"]
    first = next(n for n in notes if "supply chain" in n["body"])
    res = await leila.patch(f"/v1/notes/{first['id']}", json={"body": "Rewritten by someone else"})
    assert res.status_code == 403
    res = await sara.patch(f"/v1/notes/{first['id']}", json={"body": "Met at the Tabriz meetup"})
    assert res.status_code == 200, res.text
    assert res.json()["body"] == "Met at the Tabriz meetup"
    assert res.json()["edited"] is True
    assert (await sara.delete(f"/v1/notes/{first['id']}")).status_code == 204
    remaining = (await sara.get(f"/v1/applications/{app_id}/notes")).json()["items"]
    assert all(n["id"] != first["id"] for n in remaining)

    kinds = {
        a["kind"] for a in (await sara.get(f"/v1/applications/{app_id}/activity")).json()["items"]
    }
    assert "application.created" in kinds

    res = await sara.post(f"/v1/applications/{app_id}/screening/rerun")
    assert res.status_code == 200, res.text
    assert res.json()["screening_status"] == "pending"
    await stack.settle()
    after = (await sara.get(f"/v1/applications/{app_id}")).json()
    assert after["screening_status"] in (("done", "insufficient") if AI else ("pending_ai",))


async def test_human_review_reopens_a_rejection(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Quality Assurance Analyst")
    sara = await stack.as_user("sara")
    await sara.put(
        f"/v1/jobs/{job['id']}/team",
        json={
            "members": [
                {"user_id": stack.uid("sara"), "role_in_job": "owner_recruiter"},
                {"user_id": stack.uid("ali"), "role_in_job": "hiring_manager"},
            ]
        },
    )
    applied = await factory.apply(
        job["id"], name="Elham Safavi", phone="09127771122", email="elham.safavi@example.com"
    )
    await stack.settle()
    app_id = applied["application_id"]
    res = await sara.post(
        f"/v1/applications/{app_id}/reject",
        json={"reason_code": "skills_mismatch", "send": "now"},
    )
    assert res.status_code == 200, res.text
    await factory.flush_messages()
    token = await factory.portal_token("elham.safavi@example.com")
    status = (await factory.visitor().get(f"/v1/public/applications/{token}")).json()
    assert status["status"] in ("result", "rejected", "closed")

    res = await factory.visitor().post(
        f"/v1/public/applications/{token}/human-review",
        json={"reason": "I have the certification you listed and would like a second look"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "assigned"
    again = await factory.visitor().post(
        f"/v1/public/applications/{token}/human-review", json={"reason": "Asking twice"}
    )
    assert again.json()["status"] == "assigned"

    requests = (await sara.get("/v1/review-requests", params={"status": "assigned"})).json()
    request = next(r for r in requests["items"] if r["application_id"] == app_id)
    assert request["previous_decider_id"] == stack.uid("sara")
    assert request["reviewer_id"] == stack.uid("ali")
    res = await sara.post(
        f"/v1/review-requests/{request['id']}/assign", json={"reviewer_id": stack.uid("sara")}
    )
    assert res.status_code == 422
    res = await sara.post(
        f"/v1/review-requests/{request['id']}/assign", json={"reviewer_id": stack.uid("leila")}
    )
    assert res.status_code == 200, res.text
    assert res.json()["reviewer_id"] == stack.uid("leila")
    res = await sara.post(
        f"/v1/review-requests/{request['id']}/resolve",
        json={"outcome": "reopened", "resolution": "Too short"},
    )
    assert res.status_code == 422
    res = await sara.post(
        f"/v1/review-requests/{request['id']}/resolve",
        json={"outcome": "reopened", "resolution": "The certification matches the must-have."},
    )
    assert res.status_code == 403
    admin = await stack.as_user("leila")
    before = len(stack.sink.to("elham.safavi@example.com"))
    res = await admin.post(
        f"/v1/review-requests/{request['id']}/resolve",
        json={"outcome": "reopened", "resolution": "The certification matches the must-have."},
    )
    assert res.status_code == 200, res.text
    assert res.json()["outcome"] == "reopened"
    reopened = (await sara.get(f"/v1/applications/{app_id}")).json()
    assert reopened["status"] == "active"
    await factory.flush_messages()
    result = stack.sink.to("elham.safavi@example.com")[before:]
    assert any("back under consideration" in m.text for m in result)
    assert (
        await admin.post(
            "/v1/review-requests/rr_missing/resolve",
            json={"outcome": "upheld", "resolution": "Nothing to resolve here"},
        )
    ).status_code == 404


async def test_hire_transfer_and_reopen(stack: Stack, factory: Factory) -> None:
    first = await factory.open_job(title="Warehouse Supervisor")
    second = await factory.open_job(title="Inventory Planner")
    sara = await stack.as_user("sara")
    one = await factory.apply(
        first["id"], name="Kaveh Daneshvar", phone="09127771133", email="kaveh.d@example.com"
    )
    two = await factory.apply(
        first["id"], name="Nasrin Pakzad", phone="09127771144", email="nasrin.p@example.com"
    )
    await stack.settle()

    res = await sara.post(
        f"/v1/applications/{two['application_id']}/transfer",
        json={"to_job_id": "job_missing"},
    )
    assert res.status_code == 404
    res = await sara.post(
        f"/v1/applications/{two['application_id']}/transfer", json={"to_job_id": second["id"]}
    )
    assert res.status_code == 200, res.text
    moved = res.json()
    assert moved["job_id"] == second["id"]
    assert moved["stage"]["category"] == "applied"
    assert moved["screening_status"] == "skipped"
    clash = await factory.apply(
        first["id"], name="Nasrin Pakzad", phone="09127771144", email="nasrin.p@example.com"
    )
    await stack.settle()
    move = f"/v1/applications/{clash['application_id']}/transfer"
    res = await sara.post(move, json={"to_job_id": second["id"]})
    assert res.status_code == 409
    assert res.json()["existing_application_id"] == two["application_id"]
    assert res.json()["same_contact"] is True
    people = [
        (await sara.get(f"/v1/applications/{x['application_id']}")).json()["candidate"]["id"]
        for x in (two, clash)
    ]
    assert people[0] != people[1]
    res = await sara.post(
        f"/v1/candidates/{people[0]}/merge", json={"other_candidate_id": people[1]}
    )
    assert res.status_code == 200, res.text
    res = await sara.post(move, json={"to_job_id": second["id"]})
    assert res.status_code == 409
    assert res.json()["existing_application_id"] == two["application_id"]
    assert "same_contact" not in res.json()

    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(
        f"/v1/applications/{one['application_id']}/hire", json={"start_date": "2026-12-01"}
    )
    assert res.status_code == 403
    res = await sara.post(
        f"/v1/applications/{one['application_id']}/hire", json={"start_date": "next week"}
    )
    assert res.status_code == 422
    res = await sara.post(
        f"/v1/applications/{one['application_id']}/hire",
        json={"start_date": "2026-12-01", "note": "Signed on paper"},
    )
    assert res.status_code == 200, res.text
    hired = res.json()
    assert hired["status"] == "hired"
    assert hired["stage"]["category"] == "hired"
    res = await sara.post(
        f"/v1/applications/{one['application_id']}/hire", json={"start_date": "2026-12-01"}
    )
    assert res.status_code == 409
    await stack.settle()
    assert any(
        e.type == "kadr.candidate.hired" and e.data["application_id"] == one["application_id"]
        for e in stack.events("kadr.candidate")
    )

    res = await sara.post(f"/v1/applications/{two['application_id']}/reopen", json={})
    assert res.status_code == 409
    await sara.post(
        f"/v1/applications/{two['application_id']}/reject",
        json={"reason_code": "skills_mismatch", "send": "now"},
    )
    await factory.flush_messages()
    res = await sara.post(f"/v1/applications/{two['application_id']}/reopen", json={})
    assert res.status_code == 422
    res = await sara.post(
        f"/v1/applications/{two['application_id']}/reopen",
        json={"message_body": "We would like to talk with you about the planner role after all."},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "active"
    assert res.json()["stage"]["category"] == "screen"
    mail = await factory.inbox("nasrin.p@example.com")
    assert any("talk with you about the planner role" in m["body"] for m in mail)


async def test_candidate_profiles_files_duplicates_and_privacy(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Payroll Specialist")
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    a = await factory.apply(
        job["id"], name="Mitra Ghaffari", phone="09127771155", email="mitra.g@example.com"
    )
    other = await factory.open_job(title="Benefits Coordinator")
    b = await factory.apply(
        other["id"], name="Mitra Ghafari", phone="09127771166", email="m.ghafari@example.com"
    )
    await stack.settle()
    ca = (await sara.get(f"/v1/applications/{a['application_id']}")).json()["candidate"]["id"]
    cb = (await sara.get(f"/v1/applications/{b['application_id']}")).json()["candidate"]["id"]

    found = (await sara.post("/v1/candidates/lookup", json={"phone": "0912 777 1155"})).json()
    assert found["candidate_id"] == ca
    assert found["applications"] == [{"job_id": job["id"], "stage_category": "applied"}]
    missing = (await sara.post("/v1/candidates/lookup", json={"email": "no@example.com"})).json()
    assert missing == {"candidate_id": None, "applications": []}

    res = await sara.patch(f"/v1/candidates/{ca}", json={"add_email": "not-mail"})
    assert res.status_code == 422
    res = await sara.patch(
        f"/v1/candidates/{ca}",
        json={
            "headline": "Payroll lead at a retail chain",
            "city": "Karaj",
            "links": ["https://example.com/mitra"],
            "add_email": "m.ghafari@example.com",
            "profile": {"years_experience": 6},
        },
    )
    assert res.status_code == 200, res.text
    profile = res.json()
    assert profile["headline"] == "Payroll lead at a retail chain"
    assert profile["field_sources"]["city"]["source"] == "manual"
    detail = (await sara.get(f"/v1/candidates/{ca}")).json()
    assert detail["profile"]["years_experience"] == 6
    assert len(detail["applications"]) == 1

    open_pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(d for d in open_pairs if {d["a"]["id"], d["b"]["id"]} == {ca, cb})
    assert "same_email" in pair["signals"]
    agent = await stack.as_user("sara", actor="agent")
    res = await agent.post(
        f"/v1/candidates/{ca}/merge",
        json={"other_candidate_id": cb},
    )
    assert res.status_code == 403
    res = await sara.post(
        f"/v1/candidates/{ca}/merge",
        json={"other_candidate_id": cb},
    )
    assert res.status_code == 200, res.text
    merged = res.json()
    assert merged["kept"] == ca
    kept = (await sara.get(f"/v1/candidates/{ca}")).json()
    assert {x["job_id"] for x in kept["applications"]} == {job["id"], other["id"]}
    res = await sara.post(f"/v1/candidates/{ca}/unmerge")
    assert res.status_code == 200, res.text
    assert res.json()["restored"] == cb
    split = (await sara.get(f"/v1/candidates/{cb}")).json()
    assert [x["job_id"] for x in split["applications"]] == [other["id"]]
    res = await sara.post(f"/v1/duplicates/{pair['id']}/dismiss")
    assert res.status_code == 200
    assert res.json()["status"] == "dismissed"
    still = (await sara.get("/v1/duplicates")).json()["items"]
    assert all(d["id"] != pair["id"] for d in still)

    resume = make_resume("Mitra Ghaffari", "mitra.g@example.com", "09127771155")
    res = await sara.post(
        f"/v1/candidates/{ca}/files",
        json={
            "name": "mitra-2026.docx",
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": len(resume),
            "application_id": a["application_id"],
        },
    )
    assert res.status_code == 201, res.text
    ticket = res.json()
    async with httpx.AsyncClient(timeout=60) as http:
        put = await http.put(
            ticket["upload_url"],
            content=resume,
            headers={
                "Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            },
        )
    assert put.status_code == 204
    res = await sara.post(f"/v1/candidates/{ca}/reparse")
    assert res.status_code == 200, res.text
    assert res.json()["file_id"] == ticket["file_id"]
    await stack.settle()
    files = (await sara.get(f"/v1/candidates/{ca}")).json()["files"]
    newest = next(f for f in files if f["id"] == ticket["file_id"])
    assert newest["parse_status"] == "parsed"

    assert (await sara.post(f"/v1/candidates/{ca}/data-export")).status_code == 403
    export = (await admin.post(f"/v1/candidates/{ca}/data-export")).json()
    assert export["candidate"]["name"] == "Mitra Ghaffari"
    assert any(x["job_id"] == job["id"] for x in export["applications"])
    assert (await sara.delete(f"/v1/candidates/{cb}")).status_code == 403
    res = await admin.delete(f"/v1/candidates/{cb}")
    assert res.status_code == 200, res.text
    assert res.json()["deleted"] == cb
    assert (await sara.get(f"/v1/candidates/{cb}")).status_code == 404
    await stack.settle()
    assert any(
        e.type == "kadr.candidate.deleted" and e.data["candidate_id"] == cb
        for e in stack.events("kadr.candidate")
    )
