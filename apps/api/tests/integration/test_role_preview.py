import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_promote_and_demote_across_two_jobs(stack: Stack, factory: Factory) -> None:
    first = await factory.open_job(user="sara", title="Same team")
    other = await factory.open_job(user="negar", title="Other team")
    path = f"/v1/members/{stack.uid('sara')}/job-access"
    owner = await stack.as_user("negar")
    recruiter = await stack.as_user("sara")
    assert (await recruiter.get(path, params={"role": "admin"})).status_code == 403
    assert (
        await owner.get("/v1/members/usr_unknown/job-access", params={"role": "admin"})
    ).status_code == 404
    result = await owner.get(path, params={"role": "admin"})
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["current"] == "recruiter"
    rows = {row["job_id"]: row for row in body["jobs"]}
    full = {"candidates": "all", "team": True, "export": True}
    none = {"candidates": "none", "team": False, "export": False}
    assert rows[first["id"]]["before"] == full
    assert rows[first["id"]]["after"] == full
    assert rows[other["id"]]["before"] == none
    assert rows[other["id"]]["after"] == full
    assert (await recruiter.get(f"/v1/jobs/{other['id']}")).status_code == 403
    assert (await recruiter.get(f"/v1/jobs/{first['id']}")).status_code == 200
    assert "@" not in result.text
    down = (await owner.get(path, params={"role": "viewer"})).json()
    assert next(row for row in down["jobs"] if row["job_id"] == first["id"])["after"] == {
        "candidates": "all",
        "team": False,
        "export": False,
    }
