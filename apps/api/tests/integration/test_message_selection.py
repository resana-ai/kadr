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


@pytest.mark.parametrize("bulk", [False, True])
async def test_custom_send_never_borrows_an_unselected_message(
    stack: Stack, factory: Factory, bulk: bool
) -> None:
    job = await factory.open_job(title="Production Coordinator")
    sara = await stack.as_user("sara")
    address = "group" if bulk else "direct"
    applied = await sara.post(
        f"/v1/jobs/{job['id']}/applications",
        json={"name": "Dana Blair", "email": f"dana-{address}@example.test"},
    )
    assert applied.status_code == 201, applied.text
    app_id = applied.json()["application_id"]
    await stack.settle()
    saved = await sara.post(
        "/v1/message-templates",
        json={
            "kind": "custom",
            "name": f"Interview reminder ({address})",
            "channel": "email",
            "subject": "Interview reminder",
            "body": "Your interview starts at 10.",
        },
    )
    assert saved.status_code == 201, saved.text
    route = f"/v1/applications/{app_id}/messages"
    before = (await sara.get(route)).json()["items"]
    params = {"kind": "custom", "channels": ["email"]}
    if bulk:
        path = "/v1/applications/bulk"
        batch = {"action": "message", "application_ids": [app_id]}
        invalid_inputs: list[dict[str, object]] = [
            {},
            {"body": ["No"]},
            {"body": {"txt": "Hi"}},
            {"template_id": []},
        ]
        for invalid in invalid_inputs:
            empty = await sara.post(path, json={**batch, "params": {**params, **invalid}})
            assert empty.status_code == 200, empty.text
            assert empty.json()["succeeded"] == 0
            assert empty.json()["failed"] == 1
    else:
        empty = await sara.post(route, json=params)
        assert empty.status_code == 422
    assert (await sara.get(route)).json()["items"] == before
    text = "We will have an update on Monday."
    for extra in ({"body": text}, {"template_id": saved.json()["id"]}):
        payload = {**params, **extra}
        if bulk:
            reply = await sara.post(path, json={**batch, "params": payload})
            assert reply.status_code == 200, reply.text
            assert reply.json()["succeeded"] == 1
        else:
            reply = await sara.post(route, json=payload)
            assert reply.status_code == 201, reply.text
    history = (await sara.get(route)).json()["items"]
    original = {m["id"] for m in before}
    messages = {m["body"]: m["subject"] for m in history if m["id"] not in original}
    assert len(history) == len(before) + 2
    assert messages == {text: None, saved.json()["body"]: saved.json()["subject"]}
