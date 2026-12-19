import json
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.tools import StructuredTool

from kadr_platform.services import mcp_gateway

Outcome = dict[str, Any]
Call = Callable[[str, dict[str, Any]], Awaitable[Outcome]]

SEPARATOR = "__"
CONTENT_LIMIT = 6000
DESCRIPTION_LIMIT = 900
RESERVED = frozenset({"config", "run_manager"})
REASON = "why"
REASON_SCHEMA = {
    "type": "string",
    "description": "One short sentence for the person: what this call is for.",
}


def safe_name(name: str) -> str:
    return name.replace(".", SEPARATOR)


def parameters(schema: dict[str, Any] | None) -> dict[str, Any]:
    shaped = dict(schema or {})
    shaped["type"] = "object"
    if not isinstance(shaped.get("properties"), dict):
        shaped["properties"] = {}
    return shaped


def as_tool(tool: mcp_gateway.Tool, call: Call) -> StructuredTool:
    async def run(**arguments: Any) -> tuple[str, Outcome]:
        outcome = await call(tool.name, arguments)
        return json.dumps(outcome, ensure_ascii=False, default=str)[:CONTENT_LIMIT], outcome

    text = " ".join(tool.description.split())[:DESCRIPTION_LIMIT]
    schema = parameters(tool.input_schema)
    asks = REASON not in schema["properties"]
    if asks:
        schema = {**schema, "properties": {**schema["properties"], REASON: REASON_SCHEMA}}
    return StructuredTool(
        name=safe_name(tool.name),
        description=f"[{tool.cls}] {text}".strip(),
        args_schema=schema,
        coroutine=run,
        response_format="content_and_artifact",
        metadata={
            "gateway": tool.name,
            "class": tool.cls,
            "product": tool.product,
            "reason": asks,
        },
    )


def split(tool: StructuredTool | None, arguments: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if tool is None or not (tool.metadata or {}).get("reason") or REASON not in arguments:
        return arguments, ""
    rest = {key: value for key, value in arguments.items() if key != REASON}
    return rest, " ".join(str(arguments[REASON] or "").split())


async def invoke(
    tool: StructuredTool, call: Call, arguments: dict[str, Any], call_id: str
) -> Outcome:
    gateway = str((tool.metadata or {}).get("gateway") or tool.name)
    if RESERVED & set(arguments):
        return await call(gateway, arguments)
    reply = await tool.ainvoke(
        {"type": "tool_call", "name": tool.name, "args": arguments, "id": call_id}
    )
    artifact = getattr(reply, "artifact", None)
    if not isinstance(artifact, dict):
        raise TypeError(f"{gateway} returned no outcome")
    return artifact
