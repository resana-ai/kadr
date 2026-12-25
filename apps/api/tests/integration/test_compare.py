import json

import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

VERDICTS = {"met", "partial", "not_met", "unknown"}


async def test_candidates_are_compared_side_by_side_on_the_jobs_criteria(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Compare Desk Role")
    other = await factory.open_job(title="Compare Other Role")
    first = await factory.apply(
        job["id"], name="Compare First", phone="09126669001", email="compare.first@example.com"
    )
    second = await factory.apply(
        job["id"], name="Compare Second", phone="09126669002", email="compare.second@example.com"
    )
    third = await factory.apply(
        job["id"], name="Compare Third", phone="09126669003", email="compare.third@example.com"
    )
    elsewhere = await factory.apply(
        other["id"], name="Compare Elsewhere", phone="09126669004", email="compare.else@example.com"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    a, b, c = (x["application_id"] for x in (first, second, third))
    url = f"/v1/jobs/{job['id']}/compare"

    res = await sara.get(url, params={"ids": f"{b},{a},{b}"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["job"] == {"id": job["id"], "title": "Compare Desk Role", "title_en": None}
    assert data["max"] == 4
    assert [x["id"] for x in data["criteria"]] == [x["id"] for x in job["criteria"]]
    assert data["totals"]["must"] + data["totals"]["nice"] == len(job["criteria"])
    assert [x["application_id"] for x in data["candidates"]] == [b, a]
    for column in data["candidates"]:
        assert set(column["verdicts"]) == {x["id"] for x in job["criteria"]}
        assert {v["verdict"] for v in column["verdicts"].values()} <= VERDICTS
        assert 0 <= column["met"]["must"] <= data["totals"]["must"]
        assert 0 <= column["met"]["nice"] <= data["totals"]["nice"]
        assert column["stage"]["category"] == "applied"
        assert set(column["stage"]) == {"id", "name", "name_en", "category"}
        assert column["status"] == "active"
        assert column["days_in_pipeline"] == 0
        assert column["panel"]["interviews"] == 0
        assert set(column["panel"]["recommendations"]) == {"strong_yes", "yes", "no", "strong_no"}
    names = {x["display_name"] for x in data["candidates"]}
    anonymous = {x["anonymous"] for x in data["candidates"]}
    assert anonymous in ({True}, {False})
    assert (names == {"Compare First", "Compare Second"}) is (anonymous == {False})
    serialized = json.dumps(data, ensure_ascii=False)
    for secret in ("compare.first@example.com", "09126669001", "+989126669001"):
        assert secret not in serialized

    three = await sara.get(url, params={"ids": f"{a},{b},{c}"})
    assert len(three.json()["candidates"]) == 3
    for wrong in (a, "", f"{a},{a}", f"{a},{b},{c},{a},{b},app_x,app_y,app_z,app_w"):
        refused = await sara.get(url, params={"ids": wrong})
        assert refused.status_code == 422, (wrong, refused.text)
    assert (await sara.get(url)).status_code == 422
    mixed = await sara.get(url, params={"ids": f"{a},{elsewhere['application_id']}"})
    assert mixed.status_code == 422
    assert "belong to this job" in mixed.text
    assert (await sara.get(url, params={"ids": f"{a},app_missing"})).status_code == 404
    missing = await sara.get("/v1/jobs/job_missing/compare", params={"ids": f"{a},{b}"})
    assert missing.status_code == 404

    viewer = await stack.as_user("amir")
    assert (await viewer.get(url, params={"ids": f"{a},{b}"})).status_code in (403, 404)
