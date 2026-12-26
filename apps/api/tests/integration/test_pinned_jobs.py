import pytest
from api_harness import Stack

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_private_jobs_and_shared_safe_fields(stack: Stack) -> None:
    owner = await stack.as_user("sara")
    colleague = await stack.as_user("ali")
    sensitive = {"q": "Private search", "cursor": "next", "selected": ["app_1"]}
    response = await owner.post(
        "/v1/saved-views",
        json={
            "scope": "jobs",
            "name": "Engineering",
            "shared": True,
            "filters": {**sensitive, "status": "draft"},
        },
    )
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["filters"] == {"status": "draft", "q": "Private search"}
    assert item["shared"] is False
    again = await stack.as_user("sara")
    mine = (await again.get("/v1/saved-views?scope=jobs")).json()["items"]
    assert mine == [item]
    others = await colleague.get("/v1/saved-views?scope=jobs")
    assert others.json()["items"] == []
    assert (await colleague.delete("/v1/saved-views/" + item["id"])).status_code == 404
    pipeline = await owner.post(
        "/v1/saved-views",
        json={
            "scope": "job_pipeline",
            "name": "My team",
            "shared": True,
            "filters": {**sensitive, "bands": ["A", "private text"], "review_only": True},
        },
    )
    shared = (await colleague.get("/v1/saved-views?scope=job_pipeline")).json()["items"]
    found = next(v for v in shared if v["id"] == pipeline.json()["id"])
    assert found["filters"] == {"bands": ["A"], "view": "board", "review_only": True}
    assert (await owner.delete("/v1/saved-views/" + item["id"])).status_code == 204
