from typing import Any

import pytest

from kadr_common.model_catalog import ModelCatalogSettings, chat_models, embedding_models


@pytest.mark.parametrize(
    ("pricing", "allowed"),
    [
        ({"prompt": "0", "completion": 0, "request": "0.00000"}, True),
        ({"prompt": "0", "completion": "0.0000000001"}, False),
        ({"prompt": "0", "request": "0.01"}, False),
        ({"prompt": "0", "completion": "0", "reasoning": "0.001"}, False),
        ({"prompt": "0", "completion": None}, False),
        ({"completion": 0}, False),
        ({"request": "0"}, False),
        ({"prompt": "free"}, False),
        ({"prompt": None}, False),
        ({"prompt": "NaN"}, False),
        ({}, False),
        (None, False),
    ],
)
def test_a_free_suffix_also_needs_explicit_zero_pricing(pricing: Any, allowed: bool) -> None:
    entries = [
        {
            "id": "vendor/model:free",
            "pricing": pricing,
            "context_length": 65536,
            "supported_parameters": ["response_format"],
        }
    ]
    settings = ModelCatalogSettings()
    assert bool(chat_models(entries, settings)) == allowed
    assert bool(embedding_models(entries, settings)) == allowed


def test_input_only_zero_pricing_is_valid_for_embedding_models_but_never_chat() -> None:
    entry = {
        "id": "vendor/import:free",
        "pricing": {"prompt": "0"},
        "context_length": 65536,
        "supported_parameters": ["response_format"],
    }
    settings = ModelCatalogSettings()
    assert chat_models([entry], settings) == []
    assert embedding_models([entry], settings) == ["vendor/import:free"]


def test_native_sampling_only_for_an_opted_in_reasoning_model() -> None:
    fixture = {
        "id": "vendor/reasoning:free",
        "pricing": {"prompt": "0", "completion": "0"},
        "context_length": 65536,
        "supported_parameters": ["response_format", "reasoning"],
    }
    entries = [
        fixture,
        {**fixture, "id": "vendor/basic:free", "supported_parameters": ["response_format"]},
    ]
    defaults = ModelCatalogSettings(low_reasoning=False)
    assert all("reasoning_effort" not in m.as_config() for m in chat_models(entries, defaults))
    prefer = ModelCatalogSettings(low_reasoning=True, prefer=["vendor/reasoning:free"])
    reasoning, basic = chat_models(entries, prefer)
    assert reasoning.as_config()["reasoning_effort"] == "low"
    assert reasoning.as_config()["use_provider_temperature"] is True
    assert basic.as_config() == {"id": "vendor/basic:free", "structured": "json_object"}
    assert chat_models([{**fixture, "pricing": {"prompt": "0.01"}}], prefer) == []
    pinned = ModelCatalogSettings(chat_allowlist=["vendor/reasoning:free"])
    assert [m.id for m in chat_models(entries, pinned)] == ["vendor/reasoning:free"]
    assert chat_models(entries[1:], pinned) == []
    assert chat_models([{**fixture, "pricing": {"prompt": "0.01"}}], pinned) == []
    assert chat_models(entries, ModelCatalogSettings(chat_allowlist=["vendor/*"])) == []
