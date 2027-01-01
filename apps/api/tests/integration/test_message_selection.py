import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_a_single_channel_request_cannot_be_rerouted_or_duplicated(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Product Designer")
    sara = await stack.as_user("sara")
    posted = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Sarah Dean", "email": "sarah-selected@example.test"},
    )
    assert posted.status_code == 201, posted.text
    path = f"/v1/applications/{posted.json()['application_id']}/messages"
    for channels in (["sms"], []):
        response = await sara.post(path, json={"body": "Update this week", "channels": channels})
        assert response.status_code == 422
    assert (await sara.post(path, json={"body": "  ", "channels": ["email"]})).status_code == 422
    assert all(
        item["body"] != "Update this week" for item in (await sara.get(path)).json()["items"]
    )
    sent = await sara.post(path, json={"body": "Next week", "channels": ["sms", "email", "email"]})
    assert sent.status_code == 201, sent.text
    assert [item["channel"] for item in sent.json()["items"]] == ["email"]
    history = (await sara.get(path)).json()["items"]
    assert [item["channel"] for item in history if item["body"] == "Next week"] == ["email"]


async def test_email_only_message_cannot_be_sent_by_sms(stack: Stack, factory: Factory) -> None:
    job = await factory.open_job(title="Customer Experience")
    sms = await factory.apply(job["id"], name="Nina Hill", phone="09125618934")
    await stack.settle()
    sara = await stack.as_user("sara")
    route = f"/v1/applications/{sms['application_id']}/messages"
    message = "Your team is ready for the next step."
    response = await sara.post(route, json={"body": message, "channels": ["email"]})
    assert response.status_code == 422
    assert all(item["body"] != message for item in (await sara.get(route)).json()["items"])


async def test_bulk_message_counts_only_work_actually_queued(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job(title="Technical Writer")
    one = await factory.apply(job["id"], name="Sima Hill", phone="09125618935")
    two = await factory.apply(
        job["id"], name="Saba Taha", phone="09125618936", email="saba-bulk@example.test"
    )
    await stack.settle()
    sara = await stack.as_user("sara")
    first, second = one["application_id"], two["application_id"]
    body = {
        "action": "message",
        "application_ids": [first, second],
        "params": {"channels": ["email"], "body": "One week to go"},
    }
    path = "/v1/applications/bulk"
    result = await sara.post(path, json=body)
    assert result.status_code == 200, result.text
    assert result.json()["succeeded"] == 1
    assert result.json()["failed"] == 1
    assert [entry["ok"] for entry in result.json()["results"]] == [False, True]
    missing = await sara.post(path, json={**body, "params": {"kind": "custom"}})
    assert missing.status_code == 200
    assert missing.json()["succeeded"] == 0
    duplicate = await sara.post(path, json={**body, "application_ids": [second, second]})
    assert duplicate.status_code == 422
    unknown: tuple[object, ...] = ([], None, "email", ["mail"], [[]])
    for channels in unknown:
        invalid = await sara.post(path, json={**body, "params": {"channels": channels}})
        assert invalid.status_code == 422
    for app, expected in ((first, []), (second, ["email"])):
        messages = (await sara.get(f"/v1/applications/{app}/messages")).json()["items"]
        actual = [m["channel"] for m in messages if m["body"] == "One week to go"]
        assert actual == expected
