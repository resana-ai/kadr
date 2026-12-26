import zlib
from collections.abc import AsyncIterator
from typing import Any

import pytest
from api_harness import Factory, Stack, User

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

INSIDE, OUTSIDE = 800_000_000, 1_200_000_000


@pytest.fixture
async def negar(stack: Stack) -> AsyncIterator[User]:
    owner = await stack.as_user("negar")
    yield owner
    res = await owner.patch(
        "/v1/settings", json={"offer_approval_steps": [], "offer_approver_ids": []}
    )
    assert res.status_code == 200, res.text


async def join(stack: Stack, key: str, name: str) -> str:
    person = await stack.invite(stack.people["negar"], stack.org, key, name, "hiring_manager")
    res = await (await stack.as_user("negar")).get("/v1/members", params={"refresh": True})
    assert person.id in {m["user_id"] for m in res.json()["items"]}
    return str(person.id)


async def leave(stack: Stack, user_id: str) -> None:
    owner = await stack.as_account("negar")
    res = await owner.delete(f"/platform/v1/orgs/{stack.org}/members/{user_id}")
    assert res.status_code in (200, 204), res.text


async def set_steps(owner: User, *steps: dict[str, Any]) -> None:
    res = await owner.patch("/v1/settings", json={"offer_approval_steps": list(steps)})
    assert res.status_code == 200, res.text


async def new_offer(stack: Stack, factory: Factory, email: str, amount: int) -> str:
    job = await factory.open_job(title=f"Accountant {email.split('@')[0]}")
    applied = await factory.apply(
        job["id"],
        name="Mina Azadi",
        phone=f"0935{zlib.crc32(email.encode()) % 10_000_000:07}",
        email=email,
    )
    sara = await stack.as_user("sara")
    await stack.settle()
    stages = (await sara.get(f"/v1/jobs/{job['id']}/pipeline")).json()["stages"]
    moved = await sara.post(
        f"/v1/applications/{applied['application_id']}/move",
        json={"to_stage_id": next(s["id"] for s in stages if s["category"] == "offer")},
    )
    assert moved.status_code == 200, moved.text
    res = await sara.post(
        f"/v1/applications/{applied['application_id']}/offers",
        json={
            "salary": {"amount": amount, "currency": "IRR"},
            "start_date": "2027-03-01",
            "benefits": "Supplementary insurance",
        },
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


async def kinds(sara: User, offer: dict[str, Any]) -> list[dict[str, Any]]:
    res = await sara.get(f"/v1/applications/{offer['application_id']}/activity")
    assert res.status_code == 200, res.text
    return [i for i in res.json()["items"] if str(i.get("kind", "")).startswith("offer.")]


async def test_a_needed_step_whose_approver_left_goes_to_the_default_approver(
    stack: Stack, factory: Factory, negar: User
) -> None:
    nima = await join(stack, "nima", "Nima Farhadi")
    await set_steps(
        negar,
        {"name": "Hiring manager", "approver_ids": [stack.uid("ali")]},
        {"name": "Finance", "approver_ids": [nima], "when": "outside_range"},
    )
    await leave(stack, nima)
    check = (await negar.get("/v1/settings/approvers")).json()
    assert [s["no_active_approver"] for s in check["steps"]] == [False, True]
    assert [p["user_id"] for p in check["steps"][1]["covered_by"]] == [stack.uid("negar")]

    sara, ali = await stack.as_user("sara"), await stack.as_user("ali")
    offer_id = await new_offer(stack, factory, "gone-step@example.com", OUTSIDE)
    res = await sara.post(f"/v1/offers/{offer_id}/submit")
    assert res.status_code == 200, res.text
    steps = res.json()["approval"]["steps"]
    assert [s["name"] for s in steps] == ["Hiring manager", "Finance"]
    assert [p["user_id"] for p in steps[1]["people"]] == [stack.uid("negar")]
    assert [p["user_id"] for p in steps[1]["left_out"]] == [nima]
    assert steps[1]["covered"] is True

    res = await ali.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "pending_approval"
    assert (await sara.post(f"/v1/offers/{offer_id}/send", json={})).status_code == 409
    left = [k for k in await kinds(sara, res.json()) if k["kind"] == "offer.approver_left_out"]
    assert len(left) == 1
    res = await negar.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.json()["status"] == "approved", res.text


async def test_an_offer_inside_the_range_skips_the_step_for_offers_outside_it(
    stack: Stack, factory: Factory, negar: User
) -> None:
    await set_steps(
        negar,
        {"name": "Hiring manager", "approver_ids": [stack.uid("ali")]},
        {"name": "Finance", "approver_ids": [stack.uid("leila")], "when": "outside_range"},
    )
    offer_id = await new_offer(stack, factory, "inside@example.com", INSIDE)
    sara, ali = await stack.as_user("sara"), await stack.as_user("ali")
    res = await sara.post(f"/v1/offers/{offer_id}/submit")
    assert [s["name"] for s in res.json()["approval"]["steps"]] == ["Hiring manager"]
    res = await ali.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.json()["status"] == "approved", res.text


async def test_everyone_must_agree_and_the_one_who_left_is_shown(
    stack: Stack, factory: Factory, negar: User
) -> None:
    sima = await join(stack, "sima", "Sima Kaveh")
    await set_steps(
        negar,
        {
            "name": "Finance",
            "approver_ids": [stack.uid("ali"), stack.uid("leila"), sima],
            "everyone": True,
        },
    )
    await leave(stack, sima)
    offer_id = await new_offer(stack, factory, "everyone@example.com", INSIDE)
    sara, ali = await stack.as_user("sara"), await stack.as_user("ali")
    step = (await sara.post(f"/v1/offers/{offer_id}/submit")).json()["approval"]["steps"][0]
    assert step["rule"] == "all"
    assert [p["user_id"] for p in step["left_out"]] == [sima]
    assert {p["user_id"] for p in step["people"]} == {stack.uid("ali"), stack.uid("leila")}
    res = await ali.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.json()["status"] == "pending_approval"
    assert (await ali.post(f"/v1/offers/{offer_id}/approve", json={})).status_code == 409
    leila = await stack.as_user("leila")
    res = await leila.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.json()["status"] == "approved", res.text


async def test_an_approver_who_leaves_between_two_steps_is_replaced_by_the_default(
    stack: Stack, factory: Factory, negar: User
) -> None:
    omid = await join(stack, "omid", "Omid Parsa")
    await set_steps(
        negar,
        {"name": "Hiring manager", "approver_ids": [stack.uid("ali")]},
        {"name": "Finance", "approver_ids": [omid]},
    )
    offer_id = await new_offer(stack, factory, "between@example.com", INSIDE)
    sara, ali = await stack.as_user("sara"), await stack.as_user("ali")
    planned = (await sara.post(f"/v1/offers/{offer_id}/submit")).json()["approval"]["steps"]
    assert [p["user_id"] for p in planned[1]["people"]] == [omid]
    await leave(stack, omid)
    res = await ali.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.status_code == 200, res.text
    approval = res.json()["approval"]
    assert res.json()["status"] == "pending_approval"
    assert approval["approver_ids"] == [stack.uid("negar")]
    assert [p["user_id"] for p in approval["steps"][1]["left_out"]] == [omid]
    assert approval["steps"][0]["status"] == "approved"


async def test_an_admin_replaces_an_approver_who_left_while_a_step_waits(
    stack: Stack, factory: Factory, negar: User
) -> None:
    taha = await join(stack, "taha", "Taha Moini")
    await set_steps(negar, {"name": "Finance", "approver_ids": [taha]})
    offer_id = await new_offer(stack, factory, "waiting@example.com", INSIDE)
    sara, ali = await stack.as_user("sara"), await stack.as_user("ali")
    approval = (await sara.post(f"/v1/offers/{offer_id}/submit")).json()["approval"]
    path = f"/v1/approvals/{approval['id']}/reassign"
    change = {
        "from_user_id": taha,
        "to_user_id": stack.uid("ali"),
        "reason": "Taha left the company",
    }
    assert (await negar.post(path, json=change)).status_code == 409
    await leave(stack, taha)
    await negar.get("/v1/members", params={"refresh": True})
    inbox = (await negar.get("/v1/approvals")).json()["stuck"]
    assert [i["subject_id"] for i in inbox if i["id"] == approval["id"]] == [offer_id]
    assert (await sara.get("/v1/approvals")).json()["stuck"] == []
    assert (await sara.post(path, json=change)).status_code == 403
    assert (await negar.post(path, json={**change, "to_user_id": "usr_missing"})).status_code == 422

    res = await negar.post(path, json=change)
    assert res.status_code == 200, res.text
    assert res.json()["stuck"] is False
    assert res.json()["reassigned"][0]["by"] == stack.uid("negar")
    shown = (await sara.get(f"/v1/offers/{offer_id}")).json()
    assert [k["kind"] for k in await kinds(sara, shown)].count("offer.approver_changed") == 1
    res = await ali.post(f"/v1/offers/{offer_id}/approve", json={})
    assert res.json()["status"] == "approved", res.text


async def test_settings_refuse_steps_that_cannot_work(stack: Stack, negar: User) -> None:
    ali = stack.uid("ali")
    for steps in (
        [{"name": "Finance", "approver_ids": []}],
        [{"name": "Finance", "approver_ids": ["usr_stranger"]}],
        [{"name": "Finance", "approver_ids": [ali], "when": "above_amount"}],
        [{"name": str(i), "approver_ids": [ali]} for i in range(6)],
    ):
        res = await negar.patch("/v1/settings", json={"offer_approval_steps": steps})
        assert res.status_code == 422, res.text
    sara = await stack.as_user("sara")
    assert (await sara.get("/v1/settings/approvers")).status_code == 403
