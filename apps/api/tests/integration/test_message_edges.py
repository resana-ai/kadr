import pytest
from api_harness import Factory, Stack

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_previews_drafts_and_missing_messages(stack: Stack, factory: Factory) -> None:
    from kadr_platform.providers.llm import LlmRouter

    job = await factory.open_job(title="Customer Success Lead")
    applied = await factory.apply(
        job["id"], name="Shirin Moradi", phone="09127773331", email="shirin.m@example.com"
    )
    await stack.settle()
    app_id = applied["application_id"]
    sara = await stack.as_user("sara")

    sample = await sara.post(
        "/v1/messages/preview",
        json={"subject": "Hello {{candidate.first_name}}", "body": "Role: {{job.title}}"},
    )
    assert sample.status_code == 200, sample.text
    assert sample.json() == {
        "channel": "email",
        "subject": "Hello Sara",
        "body": "Role: Senior Go Engineer",
    }
    sms = await sara.post(
        "/v1/messages/preview",
        json={
            "channel": "sms",
            "body": "{{candidate.first_name}}, pick a time: {{portal.url}}",
            "application_id": app_id,
        },
    )
    assert sms.status_code == 200, sms.text
    assert sms.json()["body"].startswith("Shirin, pick a time:")
    assert sms.json()["sms"]["parts"] >= 1
    assert sms.json()["sms"]["estimated_cost"]["currency"] == "IRR"
    res = await sara.post(
        "/v1/messages/preview", json={"channel": "sms", "body": "Pay: {{offer.salary}}"}
    )
    assert res.status_code == 422
    res = await sara.post(
        "/v1/messages/preview", json={"body": "Hi", "application_id": "app_missing"}
    )
    assert res.status_code == 404
    res = await sara.post("/v1/messages/preview", json={"template_id": "mt_missing"})
    assert res.status_code == 404

    res = await sara.post(
        f"/v1/applications/{app_id}/messages",
        json={"kind": "custom", "template_id": "mt_missing", "channels": ["email"]},
    )
    assert res.status_code == 404
    assert (await sara.delete("/v1/messages/msg_missing")).status_code == 404

    live = stack.platform_app.state.rt
    working = live.llm
    live.llm = LlmRouter(live.http, [])
    try:
        rejection = await sara.post(
            f"/v1/applications/{app_id}/messages/draft", json={"kind": "reject", "tone": "formal"}
        )
        followup = await sara.post(
            f"/v1/applications/{app_id}/messages/draft",
            json={"kind": "followup", "notes": "Ask about notice period", "locale": "fa"},
        )
    finally:
        live.llm = working
    assert rejection.status_code == 200, rejection.text
    assert rejection.json()["available"] is False
    assert rejection.json()["kind"] == "reject"
    assert rejection.json()["body"]
    assert followup.status_code == 200, followup.text
    assert followup.json()["available"] is False
    assert followup.json()["locale"] == "fa"
