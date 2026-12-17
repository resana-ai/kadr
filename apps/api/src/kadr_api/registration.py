from pathlib import Path
from typing import Any

import structlog
import yaml

from kadr_api.settings import Settings
from kadr_common.platform import PlatformClient

log = structlog.get_logger(__name__)

MANIFEST = Path(__file__).with_name("manifest.yaml")


def prompts_dir(settings: Settings) -> Path:
    if settings.prompts_dir:
        return Path(settings.prompts_dir)
    return Path(__file__).resolve().parents[4] / "prompts" / "kadr"


def manifest(settings: Settings) -> dict[str, Any]:
    data = dict(yaml.safe_load(MANIFEST.read_text(encoding="utf-8")))
    data["app_url"] = settings.public_base_url
    data["gateway"] = {
        "base_url": settings.gateway_base_url or settings.api_public_url,
        "hires": "/v1/handoffs/hires/{ref}",
    }
    return data


def prompt_specs(settings: Settings) -> list[tuple[str, dict[str, Any]]]:
    specs = []
    for path in sorted(prompts_dir(settings).glob("*/prompt.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        specs.append(
            (
                str(raw["id"]),
                {
                    "title": raw["title"],
                    "system": raw["system"],
                    "user": raw["user"],
                    "output_schema": raw["output_schema"],
                    "params": raw.get("params") or {},
                },
            )
        )
    return specs


async def register(platform: PlatformClient, settings: Settings) -> dict[str, Any]:
    product = await platform.register_product("kadr", manifest(settings))
    versions = {}
    for prompt_id, spec in prompt_specs(settings):
        result = await platform.register_prompt(prompt_id, spec)
        versions[prompt_id] = result.get("version")
    log.info("kadr.registered", scopes=len(product.get("scopes", [])), prompts=versions)
    return {"product": product, "prompts": versions}
