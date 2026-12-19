import os

import langsmith
import structlog

log = structlog.get_logger(__name__)

SWITCHES = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_HANDLER",
)
OFF = {"", "0", "false", "no", "off"}


def turn_off() -> list[str]:
    asked = [name for name in SWITCHES if os.environ.pop(name, "").strip().lower() not in OFF]
    langsmith.configure(enabled=False)
    if asked:
        log.warning(
            "tracing.refused",
            variables=asked,
            reason="applicants' text never leaves for an outside tracing service",
        )
    return asked
