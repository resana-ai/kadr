import argparse
import json
from pathlib import Path
from typing import Any

from pydantic import SecretStr
from pydantic_settings import BaseSettings

from kadr_api.settings import Settings as ApiSettings
from kadr_common.model_catalog import ModelCatalogSettings
from kadr_intake.settings import IntakeSettings
from kadr_platform.settings import Settings as PlatformSettings
from kadr_publisher.settings import PublisherSettings
from kadr_screening.settings import ScreeningSettings

SERVICES: list[tuple[str, type[BaseSettings]]] = [
    ("kadr-api", ApiSettings),
    ("kadr-intake", IntakeSettings),
    ("kadr-screening", ScreeningSettings),
    ("kadr-publisher", PublisherSettings),
    ("kadr-platform", PlatformSettings),
    ("kadr-platform model catalog (start-up)", ModelCatalogSettings),
]
WEB = [
    ("KADR_API_INTERNAL_URL", "http://localhost:8000", "kadr-web, kadr-careers"),
    ("OIDC_ISSUER", "http://localhost:8080", "kadr-web"),
    ("OIDC_INTERNAL_URL", "OIDC_ISSUER", "kadr-web"),
    ("OIDC_CLIENT_ID", "kadr-web", "kadr-web"),
    ("OIDC_CLIENT_SECRET", "required", "kadr-web"),
    ("WEB_PUBLIC_URL", "http://localhost:3000", "kadr-web"),
    ("CAREERS_PUBLIC_URL", "http://localhost:3100", "kadr-web, kadr-careers"),
    ("CAREERS_UPLOAD_ORIGINS", "platform origin", "kadr-careers"),
    ("COOKIE_SECURE", "true", "kadr-web, kadr-careers"),
]


def shown(value: Any) -> str:
    if isinstance(value, SecretStr):
        return "secret" if value.get_secret_value() else "required"
    if value is None:
        return "unset"
    if isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False)
        return text if len(text) <= 60 else text[:57] + "…"
    return str(value)


def kind(annotation: Any) -> str:
    text = str(annotation).replace("typing.", "").replace("<class '", "").replace("'>", "")
    for module in ("pydantic.types.", "kadr_platform.settings.", "kadr_api.settings."):
        text = text.replace(module, "")
    return text


def render() -> str:
    lines = [
        "# Configuration",
        "",
        "Generated from the settings classes by `scripts/config_docs.py`; CI fails when it is out of date.",
        "Every Python service reads environment variables with its prefix (and `.env` in development).",
        "",
    ]
    for name, cls in SERVICES:
        prefix = str(cls.model_config.get("env_prefix", ""))
        lines += [f"## {name}", "", "| Variable | Type | Default |", "|---|---|---|"]
        for field, info in cls.model_fields.items():
            default = info.get_default(call_default_factory=True)
            lines.append(
                f"| `{prefix}{field.upper()}` | `{kind(info.annotation)}` | `{shown(default)}` |"
            )
        lines.append("")
    lines += [
        "## kadr-web and kadr-careers",
        "",
        "| Variable | Default | Used by |",
        "|---|---|---|",
    ]
    lines += [f"| `{var}` | `{default}` | {users} |" for var, default, users in WEB]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write docs/configuration.md from the settings classes."
    )
    parser.add_argument("--out", default="docs/configuration.md")
    args = parser.parse_args()
    Path(args.out).write_text(render(), encoding="utf-8")


if __name__ == "__main__":
    main()
