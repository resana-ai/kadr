import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

SHEET = (
    "﻿Full name,Mobile,Mail,Town,Step,Applied\n"
    "Navid Shams,09127773361,navid.s@example.com,Tabriz,{stage},2026-09-01T09:00:00+03:30\n"
    "Only Name,,,Tehran,,\n"
    "Leyla Bahrami,09127773362,,Rasht,,not-a-date\n"
    "Elham Navaei,,elham.n@example.com,Karaj,,\n"
)
COLUMNS = {
    "Full name": "name",
    "Mobile": "phone",
    "Mail": "email",
    "Town": "city",
    "Step": "stage",
    "Applied": "applied_at",
}


async def test_csv_imports_preview_then_create_applications(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Logistics Coordinator")
    sara = await stack.as_user("sara")
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    screen = next(s for s in stages if s["category"] == "screen")
    sheet = SHEET.format(stage=screen["name"])

    preview = await sara.post(
        "/v1/imports", json={"job_id": job["id"], "kind": "csv", "csv_text": sheet, "preview": True}
    )
    assert preview.status_code == 201, preview.text
    body = preview.json()
    assert body["columns"] == list(COLUMNS)
    assert body["total"] == 4
    assert body["rows"][0]["Full name"] == "Navid Shams"

    res = await sara.post(
        "/v1/imports",
        json={"job_id": job["id"], "kind": "csv", "csv_text": sheet, "column_map": COLUMNS},
    )
    assert res.status_code == 201, res.text
    batch = res.json()
    assert batch["status"] == "completed"
    assert (batch["total"], batch["succeeded"], batch["failed"]) == (4, 2, 2)
    assert sorted(e["row"] for e in batch["errors"]) == [3, 4]
    assert [e["code"] for e in batch["errors"]] == ["missing_identity", "invalid_date"]
    assert "not-a-date" not in res.text
    assert batch["issue_count"] == 2
    assert (await sara.get(f"/v1/imports/{batch['id']}")).json()["succeeded"] == 2
    assert batch["id"] in {b["id"] for b in (await sara.get("/v1/imports")).json()["items"]}

    route = f"/v1/jobs/{job['id']}/applications"
    assert screen["anonymous"]
    hidden = await sara.get(route, params={"q": "Navid"})
    assert hidden.status_code == 200
    assert hidden.json()["items"] == []
    rows = (await sara.get(route, params={"stage_id": screen["id"]})).json()["items"]
    assert len(rows) == 1
    assert "Navid" not in str(rows)
    reveal = await sara.post(
        f"/v1/applications/{rows[0]['id']}/reveal-identity",
        json={"reason": "Resolve the reviewed CSV contact before interview scheduling"},
    )
    assert reveal.status_code == 200
    found = (await sara.get(route, params={"q": "Navid"})).json()["items"]
    assert len(found) == 1
    navid = (await sara.get(f"/v1/applications/{found[0]['id']}")).json()
    assert navid["stage"]["id"] == screen["id"]
    assert navid["source"]["type"] == "import"
    assert navid["applied_at"].startswith("2026-09-01")
    elham = (await sara.get(f"/v1/jobs/{job['id']}/applications", params={"q": "Elham"})).json()[
        "items"
    ]
    assert len(elham) == 1

    res = await sara.post(
        "/v1/imports", json={"job_id": job["id"], "kind": "csv", "csv_text": "", "preview": True}
    )
    assert res.json() == {"columns": [], "rows": [], "total": 0}
    res = await sara.post("/v1/imports", json={"job_id": job["id"], "kind": "zip"})
    assert res.status_code == 422
    assert (await sara.get("/v1/imports/imp_missing")).status_code == 404
    res = await sara.post(
        "/v1/uploads",
        json={
            "name": "huge.pdf",
            "content_type": "application/pdf",
            "size": 20 * 1024 * 1024,
            "purpose": "resume",
        },
    )
    assert res.status_code == 415
    viewer = await stack.as_user("amir")
    res = await viewer.post(
        "/v1/imports", json={"job_id": job["id"], "kind": "csv", "csv_text": sheet}
    )
    assert res.status_code in (403, 404)


async def test_import_history_requires_permission_and_the_jobs_team(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(user="leila", title="Private salary review")
    admin = await stack.as_user("leila")
    created = await admin.post(
        "/v1/imports",
        json={"kind": "csv", "job_id": job["id"], "csv_text": "name,email\nIncomplete,\n"},
    )
    assert created.status_code == 201
    batch = created.json()
    assert batch["failed"] == 1
    path = f"/v1/imports/{batch['id']}"
    assert (await admin.get(path)).json()["errors"]
    owner = await stack.as_user("negar")
    assert batch["id"] in {b["id"] for b in (await owner.get("/v1/imports")).json()["items"]}
    assert (await owner.get(path)).status_code == 200

    recruiter = await stack.as_user("sara")
    assert (await recruiter.get(f"/v1/jobs/{job['id']}")).status_code in (403, 404)
    history = await recruiter.get("/v1/imports")
    assert history.status_code == 200
    assert batch["id"] not in history.text
    assert job["id"] not in history.text
    assert (await recruiter.get(path)).status_code == 404
    for user in ("ali", "maryam", "amir"):
        member = await stack.as_user(user)
        assert (await member.get("/v1/imports")).status_code == 403
        assert (await member.get(path)).status_code == 403


async def test_agent_with_candidate_read_scope_cannot_import(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job()
    agent = await stack.as_user("sara", actor="agent")
    assert (await agent.get("/v1/imports")).status_code == 200
    ticket = await agent.post(
        "/v1/uploads", json={"name": "batch.zip", "content_type": "application/zip", "size": 50}
    )
    attempt = await agent.post(
        "/v1/imports",
        json={"kind": "csv", "job_id": job["id"], "csv_text": "name,email\nIncomplete,\n"},
    )
    assert ticket.status_code == attempt.status_code == 403
    assert job["id"] not in (await agent.get("/v1/imports")).text


@pytest.mark.parametrize(
    ("sheet", "columns"),
    [
        ("name,email,email\nA,one@example.org,two@example.org\n", {}),
        ("name,email\nA,one@example.org,two@example.org\n", {}),
        ('name,email\n"Unclosed,one@example.org\n', {}),
        ("name,email\nA,one@example.org\n", {"name": "name", "email": "name"}),
        ("name,email\nA,one@example.org\n", {"missing": "phone"}),
    ],
)
async def test_bad_spreadsheet_shape_cannot_shift_contact_details(
    stack: Stack, factory: Factory, sheet: str, columns: dict[str, str]
) -> None:
    job = await factory.open_job(title="Spreadsheet validation")
    reviewer = await stack.as_user("sara")
    for preview in (True, False):
        body = {
            "kind": "csv",
            "job_id": job["id"],
            "csv_text": sheet,
            "column_map": columns,
            "preview": preview,
        }
        reply = await reviewer.post("/v1/imports", json=body)
        assert reply.status_code == 422
        assert "one@example.org" not in reply.text
    assert job["id"] not in (await reviewer.get("/v1/imports")).text


async def test_archive_upload_uses_the_declared_byte_ceiling(stack: Stack) -> None:
    owner = await stack.as_user("sara")
    meta = (await owner.get("/v1/me")).json()["plan"]
    assert meta["zip_intake_limit"] == 2000
    assert meta["zip_max_bytes"] == 15 * 1024 * 1024
    assert meta["limits"]["zip_files"] >= 300
    upload = {"name": "cv.zip", "content_type": "application/zip", "size": meta["zip_max_bytes"]}
    assert (await owner.post("/v1/uploads", json=upload)).status_code == 201
    upload["size"] = meta["zip_max_bytes"] + 1
    assert (await owner.post("/v1/uploads", json=upload)).status_code == 413
    viewer = await stack.as_user("amir")
    assert (await viewer.post("/v1/uploads", json=upload)).status_code == 403
