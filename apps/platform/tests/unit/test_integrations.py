import hashlib
import hmac
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from kadr_platform.integrations import base, hub
from kadr_platform.integrations.providers import bots, google, meta

pytestmark = pytest.mark.anyio

SECRET_URL = "https://api.telegram.org/bot123:SECRET/sendMessage"


class Log:
    def __init__(self) -> None:
        self.lines: list[tuple[str, dict[str, Any]]] = []

    def info(self, event: str, **fields: Any) -> None:
        self.lines.append((event, fields))


def _runtime(handler: Any, provider: TracerProvider | None = None) -> tuple[Any, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    if provider is not None:
        HTTPXClientInstrumentor().instrument_client(client, tracer_provider=provider)
    return SimpleNamespace(http=client), client


def _link(provider: Any, **secrets: Any) -> base.Link:
    return base.Link(
        rt=SimpleNamespace(settings=SimpleNamespace(integration_urls={})),
        provider=provider,
        connection_id="conn_1",
        org_id="org_1",
        config={},
        secrets=dict(secrets),
    )


async def test_a_call_leaves_no_address_in_a_trace_or_a_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    answers = [httpx.Response(503), httpx.Response(200, json={"ok": True}), httpx.Response(200)]
    rt, client = _runtime(lambda request: answers.pop(0), provider)
    log = Log()
    monkeypatch.setattr(base, "tracer", provider.get_tracer("test"))
    monkeypatch.setattr(base, "log", log)
    monkeypatch.setattr(base, "BACKOFF", [0.0, 0.0])
    try:
        response = await base.send(rt, "telegram", "POST", SECRET_URL, json={"text": "hello"})
        assert response.status_code == 200
        spans = exporter.get_finished_spans()
        assert [span.name for span in spans] == ["integration.request", "integration.request"]
        assert dict(spans[0].attributes or {}) == {
            "integration.provider": "telegram",
            "http.request.method": "POST",
            "server.address": "api.telegram.org",
            "http.response.status_code": 503,
        }
        told = json.dumps(
            [dict(span.attributes or {}) for span in spans] + [line[1] for line in log.lines]
        )
        assert "SECRET" not in told
        assert "hello" not in told
        assert log.lines == [
            ("integration.retry", {"provider": "telegram", "attempt": 1, "code": "unavailable"})
        ]

        exporter.clear()
        await client.get("https://example.org/public")
        assert [span.name for span in exporter.get_finished_spans()] == ["GET"]
    finally:
        await client.aclose()


async def test_the_sender_gives_up_the_way_each_answer_asks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(base, "BACKOFF", [0.0, 0.0])
    seen: list[str] = []

    def answer(status: int, **kwargs: Any) -> Any:
        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.method)
            return httpx.Response(status, **kwargs)

        return handler

    cases = [
        (answer(401, json={"message": "bad token"}), "unauthorized", True, 1),
        (answer(403, json={"error": {"message": "no"}}), "forbidden", True, 1),
        (answer(404, text="nothing"), "not_found", True, 1),
        (answer(400, json={"error_description": "wrong"}), "rejected", True, 1),
        (answer(500), "unavailable", False, 3),
        (answer(429, headers={"Retry-After": "2"}), "rate_limited", False, 3),
        (answer(429, headers={"Retry-After": "600"}), "rate_limited", False, 1),
    ]
    waits: list[float] = []

    async def rest(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(base, "asyncio", SimpleNamespace(sleep=rest))
    for handler, code, permanent, attempts in cases:
        seen.clear()
        rt, client = _runtime(handler)
        with pytest.raises(base.ProviderError) as caught:
            await base.send(rt, "acme", "GET", "https://api.acme.example/x")
        await client.aclose()
        assert (caught.value.code, caught.value.permanent, len(seen)) == (
            code,
            permanent,
            attempts,
        )
    assert caught.value.retry_after == 600
    assert waits == [0.0, 0.0, 2.0, 2.0]

    def unreachable(request: httpx.Request) -> httpx.Response:
        seen.append("x")
        raise httpx.ConnectError("no route to api.acme.example with token=abc")

    seen.clear()
    rt, client = _runtime(unreachable)
    with pytest.raises(base.ProviderError) as caught:
        await base.send(rt, "acme", "GET", "https://api.acme.example/x")
    await client.aclose()
    assert caught.value.code == "unreachable"
    assert len(seen) == 3
    assert "token=abc" not in str(caught.value)


def test_messenger_updates_become_small_events() -> None:
    link = _link(bots.TELEGRAM.provider, webhook_secret="s3cret")
    assert bots.verify(link, {"x-telegram-bot-api-secret-token": "s3cret"}, b"{}") is True
    assert bots.verify(link, {"x-telegram-bot-api-secret-token": "other"}, b"{}") is False
    assert bots.verify(link, {}, b"{}") is False
    assert bots.verify(_link(bots.BALE.provider), {}, b"{}") is True
    sender = {"id": 7, "first_name": "Ali", "last_name": "Mohammadi"}
    start = {"message": {"message_id": 3, "chat": {"id": 7}, "from": sender, "text": "/start"}}
    assert bots.events(link, start) == [
        {
            "kind": "start",
            "payload": "",
            "chat_id": "7",
            "message_id": "3",
            "from_id": "7",
            "from_name": "Ali Mohammadi",
        }
    ]
    words = {"message": {"message_id": 4, "chat": {"id": 7}, "from": {"id": 7}, "text": "سلام"}}
    assert bots.events(link, words)[0] == {
        "kind": "message",
        "text": "سلام",
        "chat_id": "7",
        "message_id": "4",
        "from_id": "7",
        "from_name": "",
    }
    assert bots.events(link, {"edited_message": {}}) == []
    assert bots.events(link, ["not", "an", "update"]) == []
    with pytest.raises(base.ProviderError):
        bots._keyboard([{"text": "Apply", "data": ""}])
    assert bots._keyboard([{"no": "text"}, "junk"]) is None
    rubika = {
        "update": {
            "type": "NewMessage",
            "chat_id": "b0",
            "new_message": {"message_id": "m1", "sender_id": "u0", "text": "hello"},
        }
    }
    assert bots.rubika_events(_link(bots.RUBIKA.provider), rubika)[0]["kind"] == "message"
    assert bots.rubika_events(_link(bots.RUBIKA.provider), {"update": {"type": "Removed"}}) == []


def test_meta_signatures_captions_and_tracked_links() -> None:
    link = _link(meta.WHATSAPP.provider, app_secret="shh", verify_token="tok")
    body = b'{"entry": []}'
    good = "sha256=" + hmac.new(b"shh", body, hashlib.sha256).hexdigest()
    assert meta.signed(link, {"x-hub-signature-256": good}, body) is True
    assert meta.signed(link, {"x-hub-signature-256": good}, body + b" ") is False
    assert meta.signed(link, {"x-hub-signature-256": good.removeprefix("sha256=")}, body) is False
    assert meta.signed(_link(meta.WHATSAPP.provider), {"x-hub-signature-256": good}, body) is False
    asked = {"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "42"}
    assert meta.challenge(link, asked) == "42"
    assert meta.challenge(link, {**asked, "hub.verify_token": "no"}) is None
    assert meta.challenge(link, {**asked, "hub.mode": "unsubscribe"}) is None
    button = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "contacts": [{"wa_id": "98912", "profile": {"name": "Sara"}}],
                            "messages": [
                                {"from": "98912", "id": "w1", "button": {"payload": "yes:int_1"}}
                            ],
                        }
                    }
                ]
            }
        ]
    }
    assert meta.whatsapp_events(link, button) == [
        {
            "kind": "tap",
            "chat_id": "98912",
            "from_id": "98912",
            "from_name": "Sara",
            "payload": "yes:int_1",
            "message_id": "w1",
        }
    ]
    assert meta.whatsapp_events(link, "junk") == []

    assert meta.hashtags(["Back end", "back_end", "طراحی محصول", "", "c++"]) == [
        "#Back_end",
        "#طراحی_محصول",
        "#c",
    ]
    persian = meta.caption_for(
        {"title": "طراح محصول", "company": "دیجی‌نو", "locale": "fa", "salary": "توافقی"}
    )
    assert persian.splitlines()[0] == "دیجی‌نو استخدام می‌کند: طراح محصول"
    assert "برای ارسال درخواست" in persian
    long = meta.caption_for({"title": "T", "summary": "x" * 5000, "tags": ["jobs"]})
    assert len(long) <= meta.CAPTION_LIMIT
    assert long.endswith("#jobs")
    with pytest.raises(base.ProviderError):
        meta.caption_for({"company": "No title"})
    with pytest.raises(base.ProviderError):
        meta.tracked("jobs.example/x", source="instagram", medium="bio", campaign="")
    assert meta.tracked("https://a.example/j?x=1", source="s", medium="m", campaign="") == (
        "https://a.example/j?x=1&utm_source=s&utm_medium=m"
    )


def test_the_catalogue_is_whole_and_tools_have_one_shape() -> None:
    seen: set[str] = set()
    for driver in hub.DRIVERS.values():
        provider = driver.provider
        assert provider.auth in ("oauth2", "bot_token", "api_key", "webhook_url")
        assert (provider.oauth is not None) == (provider.auth == "oauth2")
        assert {a.name for a in provider.actions} == set(driver.actions)
        assert not provider.webhooks or driver.events is not None
        assert not provider.profile_import or driver.profile is not None
        assert any(f.secret for f in provider.fields)
        for action in provider.actions:
            name = hub.tool_name(provider.id, action.name)
            assert name not in seen
            seen.add(name)
            assert action.cls in ("read", "write", "outward")
            assert action.schema["type"] == "object"
            assert set(action.schema["required"]) <= set(action.schema["properties"])
    assert "integrations.linkedin_share" in seen
    assert len(google.event_id_for("int_42")) == 40
    assert google.event_id_for("int_42") == google.event_id_for("int_42")
    assert set(google.event_id_for("int_42")) <= set("0123456789abcdefghijklmnopqrstuv")
    assert hub.hook_key("conn_1") != hub.hook_key("conn_2")
    assert len(hub.hook_key("conn_1")) == 32
