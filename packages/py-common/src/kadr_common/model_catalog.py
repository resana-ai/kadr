import argparse
import fnmatch
import json
import os
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import httpx
import structlog
from pydantic_settings import BaseSettings, SettingsConfigDict

log = structlog.get_logger(__name__)

Structured = Literal["json_schema", "json_object", "tools"]
MODE_RANK: dict[Structured, int] = {"json_schema": 0, "json_object": 1, "tools": 2}
PROVIDER_VARIABLES = ("PLATFORM_LLM_PROVIDERS", "PLATFORM_EMBEDDING_PROVIDER")


class ModelCatalogSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KADR_MODEL_CATALOG_")

    max_models: int = 6
    max_embedding_models: int = 3
    min_context: int = 32768
    allow_tool_only: bool = True
    low_reasoning: bool = False
    chat_allowlist: list[str] = []
    prefer: list[str] = []
    deny: list[str] = []
    timeout_seconds: float = 20.0
    required: bool = False


@dataclass(frozen=True)
class CatalogModel:
    id: str
    structured: Structured
    context_length: int
    created: int
    low_reasoning: bool = False

    def as_config(self) -> dict[str, str | bool]:
        config: dict[str, str | bool] = {"id": self.id, "structured": self.structured}
        if self.low_reasoning:
            config.update(reasoning_effort="low", use_provider_temperature=True)
        return config


def _matches(model_id: str, patterns: Iterable[str]) -> bool:
    return any(fnmatch.fnmatchcase(model_id, p) for p in patterns)


def _mode(entry: Mapping[str, Any], allow_tool_only: bool) -> Structured | None:
    params = set(entry.get("supported_parameters") or [])
    if "structured_outputs" in params:
        return "json_schema"
    if "response_format" in params:
        return "json_object"
    if allow_tool_only and "tools" in params:
        return "tools"
    return None


def _zero_cost(entry: Mapping[str, Any], *, embedding: bool = False) -> bool:
    pricing = entry.get("pricing")
    if not isinstance(pricing, dict) or "prompt" not in pricing:
        return False
    if not embedding and "completion" not in pricing:
        return False
    try:
        return all(Decimal(str(price)).is_zero() for price in pricing.values())
    except InvalidOperation:
        return False


def _usable(
    entry: Mapping[str, Any], free_only: bool, settings: ModelCatalogSettings, output: str
) -> bool:
    model_id = str(entry.get("id") or "")
    if not model_id or model_id.startswith("~") or entry.get("alias_target"):
        return False
    if free_only and (
        not model_id.endswith(":free") or not _zero_cost(entry, embedding=output == "embeddings")
    ):
        return False
    if _matches(model_id, settings.deny):
        return False
    outputs = (entry.get("architecture") or {}).get("output_modalities") or [output]
    return output in outputs


def _preferred(model_id: str, settings: ModelCatalogSettings) -> int:
    for index, pattern in enumerate(settings.prefer):
        if fnmatch.fnmatchcase(model_id, pattern):
            return index
    return len(settings.prefer)


def chat_models(
    entries: Iterable[Mapping[str, Any]],
    settings: ModelCatalogSettings,
    *,
    free_only: bool = True,
) -> list[CatalogModel]:
    found = []
    for entry in entries:
        if not _usable(entry, free_only, settings, "text"):
            continue
        if settings.chat_allowlist and entry["id"] not in settings.chat_allowlist:
            continue
        if int(entry.get("context_length") or 0) < settings.min_context:
            continue
        mode = _mode(entry, settings.allow_tool_only)
        if mode is None:
            continue
        found.append(
            CatalogModel(
                id=str(entry["id"]),
                structured=mode,
                context_length=int(entry.get("context_length") or 0),
                created=int(entry.get("created") or 0),
                low_reasoning=settings.low_reasoning
                and "reasoning" in (entry.get("supported_parameters") or []),
            )
        )
    found.sort(
        key=lambda m: (
            _preferred(m.id, settings),
            MODE_RANK[m.structured],
            -m.context_length,
            -m.created,
            m.id,
        )
    )
    return found[: settings.max_models]


def embedding_models(
    entries: Iterable[Mapping[str, Any]],
    settings: ModelCatalogSettings,
    *,
    free_only: bool = True,
) -> list[str]:
    found = [e for e in entries if _usable(e, free_only, settings, "embeddings")]
    found.sort(
        key=lambda e: (
            _preferred(str(e["id"]), settings),
            -int(e.get("context_length") or 0),
            -int(e.get("created") or 0),
            str(e["id"]),
        )
    )
    return [str(e["id"]) for e in found[: settings.max_embedding_models]]


def _catalog(client: httpx.Client, base_url: str, path: str) -> list[dict[str, Any]]:
    res = client.get(f"{base_url.rstrip('/')}/{path}")
    res.raise_for_status()
    data = res.json().get("data")
    if not isinstance(data, list):
        raise TypeError(f"{base_url}/{path} did not return a model list")
    return [d for d in data if isinstance(d, dict)]


def _fill_chat(
    provider: dict[str, Any], client: httpx.Client, settings: ModelCatalogSettings
) -> None:
    if provider.get("models"):
        return
    entries = _catalog(client, str(provider["base_url"]), "models")
    models = chat_models(entries, settings, free_only=bool(provider.get("require_free")))
    provider["models"] = [m.as_config() for m in models]
    log.info("model_catalog.chat", provider=provider.get("name"), models=[m.id for m in models])


def _fill_embedding(
    provider: dict[str, Any], client: httpx.Client, settings: ModelCatalogSettings
) -> None:
    if provider.get("models"):
        return
    entries = _catalog(client, str(provider["base_url"]), "embeddings/models")
    provider["models"] = embedding_models(
        entries, settings, free_only=bool(provider.get("require_free"))
    )
    if not provider["models"]:
        log.warning(
            "model_catalog.embeddings_disabled",
            provider=provider.get("name"),
            available=len(entries),
            require_free=bool(provider.get("require_free")),
            reason="no_eligible_models",
        )
        return
    log.info("model_catalog.embeddings", provider=provider.get("name"), models=provider["models"])


def resolve(
    env: Mapping[str, str],
    client: httpx.Client,
    settings: ModelCatalogSettings | None = None,
) -> dict[str, str]:
    settings = settings or ModelCatalogSettings()
    out: dict[str, str] = {}
    raw = env.get("PLATFORM_LLM_PROVIDERS")
    if raw:
        providers = json.loads(raw)
        for provider in providers:
            try:
                _fill_chat(provider, client, settings)
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                if settings.required:
                    raise
                provider["models"] = []
                log.warning(
                    "model_catalog.unreachable", provider=provider.get("name"), error=str(exc)
                )
        out["PLATFORM_LLM_PROVIDERS"] = json.dumps(
            [p for p in providers if p.get("models")], ensure_ascii=False
        )
    raw = env.get("PLATFORM_EMBEDDING_PROVIDER")
    if raw:
        provider = json.loads(raw)
        try:
            _fill_embedding(provider, client, settings)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            if settings.required:
                raise
            provider["models"] = []
            log.warning("model_catalog.unreachable", provider=provider.get("name"), error=str(exc))
        out["PLATFORM_EMBEDDING_PROVIDER"] = (
            json.dumps(provider, ensure_ascii=False) if provider["models"] else ""
        )
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="kadr_common.model_catalog",
        description=(
            "Fill empty model lists in PLATFORM_LLM_PROVIDERS and PLATFORM_EMBEDDING_PROVIDER from "
            "each provider's live model catalog, then run a module with the resolved environment."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="print the resolved provider configuration")
    run = sub.add_parser("exec", help="resolve, then run `python -m MODULE ARGS`")
    run.add_argument("module")
    run.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    settings = ModelCatalogSettings()
    with httpx.Client(timeout=settings.timeout_seconds) as client:
        resolved = resolve(os.environ, client, settings)
    if args.command == "show":
        print(json.dumps({k: json.loads(v) if v else None for k, v in resolved.items()}, indent=2))
        return
    env = {**os.environ, **resolved}
    if not env.get("PLATFORM_EMBEDDING_PROVIDER"):
        env.pop("PLATFORM_EMBEDDING_PROVIDER", None)
    os.execvpe(sys.executable, [sys.executable, "-m", args.module, *args.args], env)


if __name__ == "__main__":
    main()
