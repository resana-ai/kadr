import json
import os
from decimal import Decimal
from typing import Any

import httpx
import pytest

from kadr_common.model_catalog import (
    ModelCatalogSettings,
    chat_models,
    embedding_models,
    resolve,
)

CATALOG_URL = os.environ.get("KADR_TEST_MODEL_CATALOG_URL", "https://openrouter.ai/api/v1")


@pytest.fixture(scope="module")
def catalog() -> dict[str, list[dict[str, Any]]]:
    with httpx.Client(base_url=CATALOG_URL, timeout=30) as client:
        models = client.get("/models")
        embeddings = client.get("/embeddings/models")
    models.raise_for_status()
    embeddings.raise_for_status()
    return {"models": models.json()["data"], "embeddings": embeddings.json()["data"]}


pytestmark = pytest.mark.integration


def test_chat_models_are_free_capable_and_ordered(
    catalog: dict[str, list[dict[str, Any]]],
) -> None:
    entries = catalog["models"]
    chosen = chat_models(entries, ModelCatalogSettings(max_models=50, allow_tool_only=False))
    ids = [m.id for m in chosen]
    assert ids
    assert all(i.endswith(":free") for i in ids)
    assert not any(i.startswith("~") for i in ids)
    by_id = {e["id"]: e for e in entries}
    for model in chosen:
        params = set(by_id[model.id]["supported_parameters"])
        assert "response_format" in params
        assert (model.structured == "json_schema") == ("structured_outputs" in params)
    modes = [m.structured for m in chosen]
    assert modes == sorted(modes, key=["json_schema", "json_object"].index)


def test_tool_only_models_come_last_and_can_be_excluded(
    catalog: dict[str, list[dict[str, Any]]],
) -> None:
    entries = catalog["models"]
    with_tools = chat_models(entries, ModelCatalogSettings(max_models=100))
    without = chat_models(entries, ModelCatalogSettings(max_models=100, allow_tool_only=False))
    tool_only = [m for m in with_tools if m.structured == "tools"]
    assert with_tools[len(with_tools) - len(tool_only) :] == tool_only
    assert [m for m in with_tools if m.structured != "tools"] == without


def test_paid_models_only_without_the_free_policy(
    catalog: dict[str, list[dict[str, Any]]],
) -> None:
    entries = catalog["models"]
    settings = ModelCatalogSettings(max_models=1000, min_context=0)
    free = {m.id for m in chat_models(entries, settings)}
    every = {m.id for m in chat_models(entries, settings, free_only=False)}
    assert free < every
    assert all(i.endswith(":free") for i in free)


def test_prefer_deny_limit_and_context(catalog: dict[str, list[dict[str, Any]]]) -> None:
    entries = catalog["models"]
    baseline = chat_models(entries, ModelCatalogSettings(max_models=100))
    assert len(baseline) >= 2
    last = baseline[-1].id
    assert chat_models(entries, ModelCatalogSettings(max_models=100, prefer=[last]))[0].id == last
    denied = chat_models(entries, ModelCatalogSettings(max_models=100, deny=[last]))
    assert last not in {m.id for m in denied}
    assert len(chat_models(entries, ModelCatalogSettings(max_models=2))) == 2
    huge = max(int(e.get("context_length") or 0) for e in entries) + 1
    assert chat_models(entries, ModelCatalogSettings(min_context=huge)) == []


def _expected_embeddings(entries: list[dict[str, Any]]) -> list[str]:
    default = ["embeddings"]
    eligible = [
        e
        for e in entries
        if e["id"].endswith(":free")
        and not e["id"].startswith("~")
        and not e.get("alias_target")
        and "embeddings" in ((e.get("architecture") or {}).get("output_modalities") or default)
        and "prompt" in (e.get("pricing") or {})
        and all(Decimal(str(value)) == 0 for value in e["pricing"].values())
    ]
    eligible.sort(
        key=lambda e: (-int(e.get("context_length") or 0), -int(e.get("created") or 0), e["id"])
    )
    return [e["id"] for e in eligible]


def test_embedding_models(catalog: dict[str, list[dict[str, Any]]]) -> None:
    entries = catalog["embeddings"]
    settings = ModelCatalogSettings()
    assert entries
    assert embedding_models(entries, settings, free_only=False)
    expected = _expected_embeddings(entries)
    chosen = embedding_models(entries, settings)
    assert chosen == expected[: settings.max_embedding_models]
    assert all(i.endswith(":free") for i in chosen)
    contexts = [next(e["context_length"] for e in entries if e["id"] == i) for i in chosen]
    assert contexts == sorted(contexts, reverse=True)
    limited = embedding_models(entries, ModelCatalogSettings(max_embedding_models=1))
    assert limited == expected[:1]


def test_live_catalog_fills_free_models() -> None:
    env = {
        "PLATFORM_LLM_PROVIDERS": json.dumps(
            [{"name": "openrouter", "base_url": CATALOG_URL, "require_free": True, "models": []}]
        ),
        "PLATFORM_EMBEDDING_PROVIDER": json.dumps(
            {"name": "openrouter", "base_url": CATALOG_URL, "require_free": True, "models": []}
        ),
    }
    observed: list[dict[str, Any]] = []

    def capture(response: httpx.Response) -> None:
        if response.url.path.endswith("/embeddings/models"):
            response.raise_for_status()
            response.read()
            observed.extend(response.json()["data"])

    settings = ModelCatalogSettings(required=True)
    with httpx.Client(timeout=30, event_hooks={"response": [capture]}) as client:
        out = resolve(env, client, settings)
    chat = json.loads(out["PLATFORM_LLM_PROVIDERS"])[0]["models"]
    assert 0 < len(chat) <= settings.max_models
    assert all(m["id"].endswith(":free") for m in chat)
    assert all(m["structured"] in ("json_schema", "json_object", "tools") for m in chat)
    assert observed
    expected = _expected_embeddings(observed)[: settings.max_embedding_models]
    raw = out["PLATFORM_EMBEDDING_PROVIDER"]
    if expected:
        provider = json.loads(raw)
        assert provider["require_free"] is True
        assert provider["models"] == expected
    else:
        assert raw == ""


def test_configured_models_are_kept_without_a_catalog_call() -> None:
    providers = [{"name": "local", "base_url": "http://127.0.0.1:9", "models": [{"id": "m"}]}]
    embedding = {"name": "local", "base_url": "http://127.0.0.1:9", "models": ["e"]}
    env = {
        "PLATFORM_LLM_PROVIDERS": json.dumps(providers),
        "PLATFORM_EMBEDDING_PROVIDER": json.dumps(embedding),
    }
    with httpx.Client(timeout=1) as client:
        out = resolve(env, client, ModelCatalogSettings(required=True))
    assert json.loads(out["PLATFORM_LLM_PROVIDERS"]) == providers
    assert json.loads(out["PLATFORM_EMBEDDING_PROVIDER"]) == embedding


def test_unreachable_catalog_turns_the_provider_off() -> None:
    down = {"name": "down", "base_url": "http://127.0.0.1:9", "models": []}
    env = {
        "PLATFORM_LLM_PROVIDERS": json.dumps([down]),
        "PLATFORM_EMBEDDING_PROVIDER": json.dumps(down),
    }
    with httpx.Client(timeout=1) as client:
        out = resolve(env, client, ModelCatalogSettings())
        assert json.loads(out["PLATFORM_LLM_PROVIDERS"]) == []
        assert out["PLATFORM_EMBEDDING_PROVIDER"] == ""
        with pytest.raises(httpx.HTTPError):
            resolve(env, client, ModelCatalogSettings(required=True))
