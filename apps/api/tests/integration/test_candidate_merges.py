import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def candidate_of(stack: Stack, application_id: str) -> str:
    sara = await stack.as_user("sara")
    return str((await sara.get(f"/v1/applications/{application_id}")).json()["candidate"]["id"])


async def test_merging_people_who_applied_to_the_same_job(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    job = await factory.open_job(title="Merge Same Job Role")
    first = await factory.apply(
        job["id"], name="Kian Rostami", phone="09126661001", email="kian.r@example.com"
    )
    second = await factory.apply(
        job["id"], name="Kian Rostamy", phone="09126661002", email="kian.rostamy@example.com"
    )
    await stack.settle()
    keep = await candidate_of(stack, first["application_id"])
    fold = await candidate_of(stack, second["application_id"])
    assert keep != fold

    res = await sara.patch(f"/v1/candidates/{keep}", json={"add_phone": "123"})
    assert res.status_code == 422
    res = await sara.patch(
        f"/v1/candidates/{keep}", json={"add_phone": "0912 666 1002", "city": "Tabriz"}
    )
    assert res.status_code == 200, res.text
    pairs = (await sara.get("/v1/duplicates")).json()["items"]
    pair = next(p for p in pairs if {p["a"]["id"], p["b"]["id"]} == {keep, fold})
    assert "same_phone" in pair["signals"]

    assert (
        await sara.post(f"/v1/candidates/{keep}/merge", json={"other_candidate_id": keep})
    ).status_code == 409
    res = await sara.post(f"/v1/candidates/{keep}/merge", json={"other_candidate_id": fold})
    assert res.status_code == 200, res.text
    merged = (await sara.get(f"/v1/candidates/{keep}")).json()
    assert [a["job_id"] for a in merged["applications"]] == [job["id"]]
    hidden = await sara.get(f"/v1/applications/{second['application_id']}")
    assert hidden.status_code == 404
    kept_app = (await sara.get(f"/v1/applications/{first['application_id']}")).json()
    assert kept_app["extra_sources"]
    follow = await sara.get(f"/v1/candidates/{fold}")
    assert follow.status_code == 200
    assert follow.json()["id"] == keep

    res = await sara.post(f"/v1/candidates/{keep}/unmerge")
    assert res.status_code == 200, res.text
    assert res.json()["restored"] == fold
    restored = (await sara.get(f"/v1/applications/{second['application_id']}")).json()
    assert restored["status"] == "active"
    assert restored["job_id"] == job["id"]
    again = (await sara.get(f"/v1/applications/{first['application_id']}")).json()
    assert again["extra_sources"] == []
    assert (await sara.post(f"/v1/candidates/{keep}/unmerge")).status_code == 404
    assert (await sara.post("/v1/duplicates/dup_missing/dismiss")).status_code == 404


async def test_candidate_search_filters_and_deletion(stack: Stack, factory: Factory) -> None:
    sara = await stack.as_user("sara")
    admin = await stack.as_user("leila")
    job = await factory.open_job(title="Candidate Search Role")
    applied = await factory.apply(
        job["id"], name="Search Person", phone="09126661010", email="search.person@example.com"
    )
    await stack.settle()
    cid = await candidate_of(stack, applied["application_id"])
    await sara.patch(f"/v1/candidates/{cid}", json={"tags": ["silver-medal"], "city": "Qom"})

    async def ids(**params: str) -> set[str]:
        res = await sara.get("/v1/candidates", params=params)
        assert res.status_code == 200, res.text
        return {c["id"] for c in res.json()["items"]}

    assert cid in await ids(q="Search Person")
    assert cid in await ids(q="search.person@example.com")
    assert cid in await ids(q="0912 666 1010")
    assert cid in await ids(tag="silver-medal")
    assert cid in await ids(city="Qom")
    assert cid not in await ids(q="Nobody Here At All")

    assert (await sara.post(f"/v1/candidates/{cid}/data-export")).status_code == 403
    export = await admin.post(f"/v1/candidates/{cid}/data-export")
    assert export.status_code == 200, export.text
    assert export.json()["candidate"]["id"] == cid
    assert (await sara.delete(f"/v1/candidates/{cid}")).status_code == 403
    res = await admin.delete(f"/v1/candidates/{cid}")
    assert res.status_code in (200, 204), res.text
    assert (await sara.get(f"/v1/candidates/{cid}")).status_code == 404
    assert (await sara.get(f"/v1/applications/{applied['application_id']}")).status_code == 404
