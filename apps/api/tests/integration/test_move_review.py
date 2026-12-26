import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_review_then_move_only_eligible_and_unchanged(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job()
    other = await factory.open_job(title="Other role")
    user = await stack.as_user("sara")
    ids = []
    for n in range(4):
        applied = await factory.apply(
            (job if n < 3 else other)["id"],
            name=f"Panel candidate {n}",
            phone=f"0912777991{n}",
            email=f"panel{n}@example.com",
        )
        ids.append(applied["application_id"])
    stages = {
        s["category"]: s["id"]
        for s in reversed((await user.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"])
    }
    target = stages["screen"]
    assert (
        await user.post(f"/v1/applications/{ids[1]}/move", json={"to_stage_id": target})
    ).status_code == 200
    body = {"job_id": job["id"], "application_ids": ids, "to_stage_id": target}
    url = "/v1/applications/bulk/preview"

    async def states() -> dict[str, str]:
        listing = await user.get(f"/v1/jobs/{job['id']}/applications")
        return {row["id"]: row["stage_id"] for row in listing.json()["items"]}

    before = await states()
    preview = await user.post(url, json=body)
    assert preview.status_code == 200, preview.text
    results = preview.json()["results"]
    assert [r["ok"] for r in results] == [True, False, True, False]
    assert results[1]["error"] == "already-in-stage"
    assert results[3] == {"application_id": ids[3], "ok": False, "error": "unavailable"}
    assert (
        await user.post(url, json={**body, "application_ids": [ids[0], ids[0]]})
    ).status_code == 422
    assert (await user.post(url, json={**body, "to_stage_id": stages["hired"]})).status_code == 422
    assert await states() == before

    changed = await user.post(
        f"/v1/applications/{ids[2]}/move", json={"to_stage_id": stages["interview"]}
    )
    assert changed.status_code == 200
    versions = {r["application_id"]: r["version"] for r in results if r["ok"]}
    confirm = {
        "action": "move",
        "application_ids": list(versions),
        "params": {"to_stage_id": target, "job_id": job["id"], "expected_versions": versions},
        "confirm_count": len(versions),
    }
    wrong = await user.post("/v1/applications/bulk", json={**confirm, "confirm_count": 1})
    assert wrong.status_code == 422
    moved = await user.post("/v1/applications/bulk", json=confirm)
    assert moved.status_code == 200, moved.text
    result = moved.json()
    assert result["succeeded"] == result["failed"] == 1
    assert result["results"][1]["error"] == "application-changed"
    assert (await user.post("/v1/applications/bulk", json=confirm)).json()["succeeded"] == 0
    assert await states() == {ids[0]: target, ids[1]: target, ids[2]: stages["interview"]}
    log = await user.get("/v1/bulk-operations/" + result["id"])
    assert log.json()["results"] == result["results"]
