import json
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from pydantic import ConfigDict

from kadr_platform.agentic.prompting import STEP_SCHEMA, _arguments, _schema_line
from kadr_platform.agentic.tools import REASON_SCHEMA
from kadr_platform.providers.llm import LlmRequest, LlmRouter
from kadr_platform.settings import LlmModel, LlmProvider

NEXT_STEP = (
    "Decide the next step: call_tool with exactly one tool name from the list and its "
    "arguments as a JSON object in arguments_json, or finish with the message for the person "
    "(tool and arguments_json empty)."
)
RESULT_LIMIT = 1500


def text_of(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    parts = [
        str(block.get("text") or "") if isinstance(block, dict) else str(block) for block in content
    ]
    return "".join(parts)


def _tool_line(tool: dict[str, Any]) -> str:
    function = tool.get("function") or tool
    description = " ".join(str(function.get("description") or "").split())[:400]
    schema = dict(function.get("parameters") or {})
    asked = {k: v for k, v in (schema.get("properties") or {}).items() if v != REASON_SCHEMA}
    return f"- {function.get('name')} {description} | args: {_schema_line({**schema, 'properties': asked})}"


def _turn(message: BaseMessage) -> str:
    if isinstance(message, ToolMessage):
        return f"result of {message.name or 'the tool'}: {text_of(message)[:RESULT_LIMIT]}"
    if isinstance(message, AIMessage):
        calls = [
            f"{call['name']} {json.dumps(call['args'], ensure_ascii=False)}"
            for call in message.tool_calls
        ]
        said = text_of(message).strip()
        return "you: " + "; ".join([*([said] if said else []), *(f"called {c}" for c in calls)])
    return f"person: {text_of(message)}"


def render(messages: Sequence[BaseMessage], tools: Sequence[dict[str, Any]]) -> tuple[str, str]:
    system = "\n\n".join(text_of(m) for m in messages if isinstance(m, SystemMessage))
    rest = [m for m in messages if not isinstance(m, SystemMessage)]
    if not tools and len(rest) == 1 and isinstance(rest[0], HumanMessage):
        return system, text_of(rest[0])
    sections = ["Conversation so far:\n" + ("\n".join(_turn(m) for m in rest) or "nothing yet")]
    if tools:
        sections.append("Tools:\n" + "\n".join(_tool_line(tool) for tool in tools))
    sections.append(NEXT_STEP)
    return system, "\n\n".join(sections)


class StepChatModel(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    llm: Any
    prefer: str | None = None
    labels: tuple[str, ...] = ()
    end_user: str | None = None
    temperature: float = 0.1
    max_tokens: int = 1200

    @property
    def _llm_type(self) -> str:
        return "resana-steps"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError("the copilot's model is asynchronous")

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        system, user = render(messages, kwargs.get("tools") or [])
        result = await self.llm.complete(
            LlmRequest(
                system=system,
                user=user,
                schema=STEP_SCHEMA,
                schema_name="copilot_step",
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                prefer=self.prefer,
                tags=self.labels,
                end_user=self.end_user,
            )
        )
        out = result.output
        thought = str(out.get("thought") or "")
        calling = out.get("action") != "finish" and bool(out.get("tool"))
        calls = (
            [
                {
                    "name": str(out.get("tool")),
                    "args": _arguments(out.get("arguments_json")),
                    "id": f"call_{uuid.uuid4().hex[:24]}",
                    "type": "tool_call",
                }
            ]
            if calling
            else []
        )
        message = AIMessage(
            content="" if calling else str(out.get("message") or ""),
            tool_calls=calls,
            additional_kwargs={"thought": thought},
            response_metadata={"model_name": str(result.model or "")},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self.bind(tools=[convert_to_openai_tool(tool) for tool in tools])


def gateway_models(
    llm: Any, prefer: str | None
) -> tuple[LlmProvider, list[LlmModel]] | tuple[None, list[LlmModel]]:
    provider = llm.gateway() if isinstance(llm, LlmRouter) else None
    if provider is None:
        return None, []
    models = sorted(provider.models, key=lambda model: model.id != prefer)
    return provider, models


def gateway_chat(
    provider: LlmProvider,
    model: LlmModel,
    *,
    http: Any,
    tags: tuple[str, ...],
    end_user: str | None,
    temperature: float = 0.1,
    max_tokens: int = 1200,
) -> ChatOpenAI:
    extra: dict[str, Any] = {"metadata": {"tags": list(tags)}}
    if end_user:
        extra["user"] = end_user
    return ChatOpenAI(
        model=model.id,
        base_url=provider.base_url.rstrip("/"),
        api_key=provider.key() or "none",
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=0,
        timeout=provider.timeout_seconds,
        http_async_client=http,
        use_responses_api=False,
        default_headers=dict(provider.headers) or None,
        extra_body=extra,
    )
