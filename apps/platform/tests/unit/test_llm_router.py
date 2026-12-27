import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from kadr_platform.providers.embeddings import Embedder, EmbeddingUnavailableError, cosine
from kadr_platform.providers.llm import (
    Anthropic,
    LlmOutputError,
    LlmRequest,
    LlmRouter,
    LlmUnavailableError,
    OpenAiCompatible,
    _parse,
)
from kadr_platform.services.ai import Masker, render_prompt
from kadr_platform.settings import EmbeddingProvider, LlmModel, LlmProvider, Settings

pytestmark = pytest.mark.anyio

SCHEMA = {
    "type": "object",
    "properties": {
        "band": {"type": "string", "enum": ["A", "B", "C"]},
        "score": {"type": "number"},
    },
    "required": ["band"],
    "additionalProperties": False,
}


def closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def provider(name: str, base_url: str, *models: LlmModel, **extra: object) -> LlmProvider:
    return LlmProvider.model_validate(
        {"name": name, "base_url": base_url, "models": list(models), "timeout_seconds": 2, **extra}
    )


def request() -> LlmRequest:
    return LlmRequest(
        system="Grade the résumé.", user="Python, 6 years", schema=SCHEMA, schema_name="grade"
    )


def test_replies_are_parsed_from_fences_and_surrounding_text() -> None:
    assert _parse('```json\n{"band": "A", "score": 0.9}\n```', SCHEMA) == {
        "band": "A",
        "score": 0.9,
    }
    assert _parse('Here you go: {"band": "B"} hope it helps', SCHEMA) == {"band": "B"}
    with pytest.raises(LlmOutputError, match="did not return a JSON object"):
        _parse("I cannot help with that.", SCHEMA)
    with pytest.raises(LlmOutputError, match="invalid JSON"):
        _parse('{"band": "A",}', SCHEMA)
    with pytest.raises(LlmOutputError, match="schema violation"):
        _parse('{"band": "Z"}', SCHEMA)


def test_request_bodies_follow_each_structured_output_mode() -> None:
    http = httpx.AsyncClient()
    router = provider(
        "openrouter",
        "https://openrouter.ai/api/v1",
        LlmModel(id="a:free", structured="json_schema"),
        require_free=True,
    )
    backend = OpenAiCompatible(http, router)
    strict = backend._body(router.models[0], request(), None)
    assert strict["response_format"]["json_schema"]["schema"] == SCHEMA
    assert strict["provider"] == {"require_parameters": True, "data_collection": "deny"}
    assert "JSON Schema" not in strict["messages"][0]["content"]

    local = provider("local", "http://127.0.0.1:1/v1", LlmModel(id="m", structured="json_object"))
    loose = OpenAiCompatible(http, local)._body(local.models[0], request(), "Fix the band.")
    assert loose["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in loose["messages"][0]["content"]
    assert loose["messages"][-1] == {"role": "user", "content": "Fix the band."}
    assert "provider" not in loose

    tools = provider("tools", "http://127.0.0.1:1/v1", LlmModel(id="t", structured="tools"))
    called = OpenAiCompatible(http, tools)._body(tools.models[0], request(), None)
    assert called["tools"][0]["function"]["parameters"] == SCHEMA
    assert called["tool_choice"]["function"]["name"] == "grade"


def test_gateways_get_spend_tags_and_a_company_can_prefer_a_model() -> None:
    http = httpx.AsyncClient()
    tagged = LlmRequest(
        system="s",
        user="u",
        schema=SCHEMA,
        schema_name="grade",
        prefer="deep",
        tags=("product:kadr", "org:org_1"),
        end_user="org_1",
    )
    gateway = provider("litellm", "http://ai.localhost:4000/v1", LlmModel(id="chat"), tagging=True)
    body = OpenAiCompatible(http, gateway)._body(gateway.models[0], tagged, None)
    assert body["metadata"] == {"tags": ["product:kadr", "org:org_1"]}
    assert body["user"] == "org_1"
    direct = provider("openrouter", "https://openrouter.ai/api/v1", LlmModel(id="chat"))
    plain = OpenAiCompatible(http, direct)._body(direct.models[0], tagged, None)
    assert "metadata" not in plain
    assert "user" not in plain

    router = LlmRouter(
        http,
        [
            provider(
                "litellm",
                "http://ai.localhost:4000/v1",
                LlmModel(id="chat"),
                LlmModel(id="deep"),
                LlmModel(id="fast"),
            )
        ],
    )
    assert [m.id for _, m in router._eligible(True)] == ["chat", "deep", "fast"]
    assert [m.id for _, m in router._eligible(True, "deep")] == ["deep", "chat", "fast"]
    assert [m.id for _, m in router._eligible(True, "missing")] == ["chat", "deep", "fast"]


def test_providers_enforce_free_models_and_read_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="only allows free models"):
        provider(
            "openrouter",
            "https://openrouter.ai/api/v1",
            LlmModel(id="paid-model"),
            require_free=True,
        )
    with pytest.raises(ValidationError, match="only allows free models"):
        EmbeddingProvider(name="e", base_url="http://x", models=["paid"], require_free=True)
    monkeypatch.setenv("KADR_TEST_LLM_KEY", "from-env")
    assert (
        provider("a", "http://x", LlmModel(id="m"), api_key_env="KADR_TEST_LLM_KEY").key()
        == "from-env"
    )
    assert (
        provider("b", "http://x", LlmModel(id="m"), api_key=SecretStr("inline")).key() == "inline"
    )
    assert (
        EmbeddingProvider(
            name="e", base_url="http://x", models=["m"], api_key_env="KADR_TEST_LLM_KEY"
        ).key()
        == "from-env"
    )
    assert (
        EmbeddingProvider(name="e", base_url="http://x", models=["m"], api_key=SecretStr("k")).key()
        == "k"
    )


def test_production_settings_refuse_unsafe_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [key for key in os.environ if key.startswith("PLATFORM_")]:
        monkeypatch.delenv(name)
    strong = "s" * 40
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(env="production", secret_key=SecretStr("short"), _env_file=None)
    with pytest.raises(ValidationError, match="SECURE_COOKIES"):
        Settings(env="production", secret_key=SecretStr(strong), _env_file=None)
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        Settings(
            env="production", secret_key=SecretStr(strong), secure_cookies=True, _env_file=None
        )
    with pytest.raises(ValidationError, match="CLAMD_HOST"):
        Settings(
            env="production",
            secret_key=SecretStr(strong),
            secure_cookies=True,
            smtp_host="smtp.example.com",
            require_malware_scan=True,
            _env_file=None,
        )
    with pytest.raises(ValidationError, match="must be set"):
        Settings(env="dev", secret_key=SecretStr(""), _env_file=None)
    ok = Settings(
        env="production",
        secret_key=SecretStr(strong),
        secure_cookies=True,
        smtp_host="smtp.example.com",
        _env_file=None,
    )
    assert ok.is_dev is False
    assert Settings(env="test", secret_key=SecretStr(strong), _env_file=None).is_dev is True


async def test_unreachable_providers_are_reported_and_cooled_down() -> None:
    dead = f"http://127.0.0.1:{closed_port()}"
    async with httpx.AsyncClient() as http:
        router = LlmRouter(
            http,
            [
                provider("first", dead, LlmModel(id="one")),
                provider("second", dead, LlmModel(id="two"), kind="anthropic", external=False),
            ],
        )
        assert router.configured
        assert router.any_external()
        with pytest.raises(LlmUnavailableError) as failure:
            await router.complete(request())
        assert "first/one" in str(failure.value)
        assert "second/two" in str(failure.value)
        with pytest.raises(LlmUnavailableError) as internal:
            await router.complete(request(), external_allowed=False)
        assert "first/one" not in str(internal.value)

        router._cooldown["first/one"] = time.monotonic() + 60
        assert [m.id for _, m in router._eligible(True)] == ["two"]
        router._cooldown["second/two"] = time.monotonic() + 60
        assert {m.id for _, m in router._eligible(True)} == {"one", "two"}

        patient = LlmRouter(http, [provider("only", dead, LlmModel(id="x"))], patience_seconds=2.5)
        started = time.monotonic()
        with pytest.raises(LlmUnavailableError):
            await patient.complete(request())
        assert time.monotonic() - started >= 2

        with pytest.raises(LlmUnavailableError, match="no language model"):
            await LlmRouter(http, []).complete(request())
        assert LlmRouter(http, []).configured is False

        anthropic = Anthropic(http, provider("claude", dead, LlmModel(id="c"), kind="anthropic"))
        with pytest.raises(LlmUnavailableError):
            await anthropic.complete(anthropic.provider.models[0], request(), repair="Try again.")


class RejectsKeys(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = b'{"error": {"message": "Failed to authenticate request", "code": 401}}'
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return None


@contextmanager
def rejecting_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), RejectsKeys)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


async def test_missing_or_rejected_keys_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KADR_TEST_EMPTY_KEY", "")
    keyless = provider(
        "openrouter", "http://x", LlmModel(id="m:free"), api_key_env="KADR_TEST_EMPTY_KEY"
    )
    assert keyless.ready() is False
    assert provider("local", "http://x", LlmModel(id="m")).ready() is True
    async with httpx.AsyncClient() as http:
        assert LlmRouter(http, [keyless]).configured is False
        with rejecting_server() as url:
            router = LlmRouter(
                http,
                [
                    provider(
                        "denied",
                        url,
                        LlmModel(id="a"),
                        LlmModel(id="b"),
                        api_key=SecretStr("wrong"),
                    )
                ],
                patience_seconds=30,
            )
            started = time.monotonic()
            with pytest.raises(LlmUnavailableError, match="HTTP 401"):
                await router.complete(request())
            assert time.monotonic() - started < 10
            assert router._denied == {"denied/a", "denied/b"}


async def test_embeddings_fall_back_and_compare() -> None:
    dead = f"http://127.0.0.1:{closed_port()}"
    async with httpx.AsyncClient() as http:
        embedder = Embedder(
            http,
            EmbeddingProvider(
                name="e",
                base_url=dead,
                models=["a", "b"],
                api_key=SecretStr("k"),
                timeout_seconds=2,
            ),
        )
        with pytest.raises(EmbeddingUnavailableError) as failure:
            await embedder.embed(["python"])
        assert "a:" in str(failure.value)
        assert "b:" in str(failure.value)
        with pytest.raises(EmbeddingUnavailableError, match="no embedding model"):
            await Embedder(http, EmbeddingProvider(name="e", base_url=dead, models=[])).embed(["x"])
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_personal_data_is_masked_before_leaving_and_restored_after() -> None:
    masker = Masker.new()
    text = (
        "Sara, sara.k@example.com, ۰۹۱۲ ۳۴۵ ۶۷۸۹, card 6037 9911 2233 4455, "
        "IBAN IR06 0170 0000 0012 3456 7890 01, national id 0499370899, ref 1111111111. "
        "Again: sara.k@example.com"
    )
    masked = masker.mask(text)
    assert "sara.k@example.com" not in masked
    assert masked.count("[EMAIL_1]") == 2
    assert "[PHONE_" in masked
    assert "[CARD_" in masked
    assert "[IBAN_" in masked
    assert "[NATIONAL_ID_" in masked
    assert "1111111111" in masked
    restored = masker.unmask({"summary": [masked, 3], "contact": "[EMAIL_1]"})
    assert restored["contact"] == "sara.k@example.com"
    assert restored["summary"][0].count("sara.k@example.com") == 2
    assert restored["summary"][1] == 3
    plain = Masker.new()
    assert plain.mask("No personal data here") == "No personal data here"
    assert plain.unmask({"a": "b"}) == {"a": "b"}


def test_prompts_render_with_the_locale_and_reject_missing_input() -> None:
    system, user = render_prompt(
        "Answer in {{ language }}.", "Title: {{ input.title }}", {"title": "Designer"}, "fa"
    )
    assert system == "Answer in Persian."
    assert user == "Title: Designer"
    with pytest.raises(Exception, match="does not fit the prompt template"):
        render_prompt("x", "{{ input.missing.deeper }}", {}, "en")


def test_only_the_selected_openrouter_model_uses_native_reasoning_controls() -> None:
    http = httpx.AsyncClient()
    opted = LlmModel(id="a:free", reasoning_effort="low", use_provider_temperature=True)
    other = LlmModel(id="basic:free")
    server = provider("openrouter", "https://openrouter.ai/api/v1", opted, other, require_free=True)
    backend = OpenAiCompatible(http, server)
    for repair in (None, "Fix the schema."):
        body = backend._body(opted, request(), repair)
        assert body["reasoning"] == {"effort": "low", "exclude": True}
        assert "temperature" not in body
        assert body["provider"] == {"require_parameters": True, "data_collection": "deny"}
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["max_tokens"] == request().max_tokens
    fallback = backend._body(other, request(), None)
    assert "reasoning" not in fallback
    assert fallback["temperature"] == request().temperature
    local = provider("local", "http://127.0.0.1:1/v1", opted)
    plain = OpenAiCompatible(http, local)._body(opted, request(), None)
    assert "provider" not in plain
    assert "reasoning" not in plain
    assert plain["temperature"] == request().temperature
