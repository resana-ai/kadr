import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from deepagents import CompiledSubAgent, FilesystemMiddleware, FsToolName, SubAgentMiddleware
from deepagents.backends import StateBackend
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRequest,
    ModelResponse,
    TodoListMiddleware,
    ToolCallRequest,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langchain_core.runnables.config import var_child_runnable_config
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from kadr_platform.agentic import tools as toolkit
from kadr_platform.agentic.bench import (
    STEP_LIMIT_ANSWER,
    Bench,
    child_of,
    child_status,
    child_summary,
    now,
    replay_approved,
    report_to_parent,
    result_text,
    taken,
    tell_owner,
    why_not,
)
from kadr_platform.agentic.models import text_of
from kadr_platform.agentic.prompting import (
    DEEP_LEAD,
    _arguments,
    _deep_brief,
    _step_outcome,
    _unread,
)
from kadr_platform.agentic.runner import checkpoints, verdict
from kadr_platform.errors import ProblemError
from kadr_platform.models import CopilotRun
from kadr_platform.runtime import Runtime
from kadr_platform.services import mcp_gateway, team

PLAN_TOOL = "write_todos"
TASK_TOOL = "task"
PLAN = f"{mcp_gateway.LOCAL}.{PLAN_TOOL}"
FILE_TOOLS: tuple[FsToolName, ...] = ("ls", "read_file", "write_file", "edit_file")
RECURSION_LIMIT = 400
CALLS_PER_STEP = 6
CALLS_SPARE = 20
PAUSES = 6
ARGUMENT_LIMIT = 2000
NOTE_LIMIT = 600

Handler = Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]]
Agent = CompiledStateGraph[Any, Any, Any, Any]


def deep_thread(run_id: str) -> str:
    return f"{run_id}:deep"


def chain(run: CopilotRun, call_id: str) -> list[dict[str, Any]]:
    return [dict(s) for s in run.steps if s.get("call_id") == call_id]


def clipped(arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        key: f"{value[:ARGUMENT_LIMIT]}…"
        if isinstance(value, str) and len(value) > ARGUMENT_LIMIT
        else value
        for key, value in arguments.items()
    }


def thought_of(request: ToolCallRequest) -> str:
    state = request.state if isinstance(request.state, dict) else {}
    for message in reversed(state.get("messages") or []):
        if isinstance(message, AIMessage):
            return str(message.additional_kwargs.get("thought") or text_of(message))[:NOTE_LIMIT]
    return ""


def said(reply: ToolMessage | Command[Any]) -> tuple[str, bool]:
    message: Any = reply
    if isinstance(reply, Command):
        update = reply.update if isinstance(reply.update, dict) else {}
        message = next(iter(reversed(update.get("messages") or [])), None)
    if isinstance(message, ToolMessage):
        return text_of(message), message.status == "error"
    return "", False


async def park(bench: Bench, approval_id: str | None, detail: str) -> None:
    run = bench.run
    if run.status == "waiting_approval" and run.pending_approval_id == approval_id:
        return
    run.status = "waiting_approval"
    run.pending_approval_id = approval_id
    run.updated_at = now()
    await tell_owner(bench.session, bench.rt, run, "approval_requested", detail)
    await report_to_parent(bench.session, run)
    await bench.session.commit()


async def hand_over(bench: Bench, slug: str, task: str, call_id: str) -> CopilotRun:
    session, run = bench.session, bench.run
    step = next((s for s in chain(run, call_id) if s.get("child_run_id")), None)
    if step is None:
        child = child_of(run, slug, task)
        session.add(child)
        step = {
            "n": len(run.steps) + 1,
            "thought": (bench.note or "")[:NOTE_LIMIT],
            "tool": mcp_gateway.DELEGATE,
            "arguments": {"agent": slug, "task": task},
            "status": "running",
            "at": now().isoformat(),
            "call_id": call_id,
            "child_run_id": child.id,
        }
        run.steps = [*run.steps, step]
        run.updated_at = now()
        await session.commit()
        await bench.launch(bench.rt, child.id)
    else:
        found = await session.get(CopilotRun, str(step["child_run_id"]))
        if found is None:
            raise ProblemError(409, "child_gone", "the specialist's run no longer exists")
        child = found
    for _ in range(PAUSES):
        await session.refresh(child)
        steps = [dict(s) for s in run.steps]
        for mine in steps:
            if mine.get("child_run_id") == child.id:
                mine.update(
                    {"status": child_status(child), "class": "read", "result": child_summary(child)}
                )
                mine["approval_id"] = child.pending_approval_id
        run.steps = steps
        run.updated_at = now()
        await session.commit()
        if child.status != "waiting_approval":
            return child
        await park(bench, child.pending_approval_id, task)
        interrupt(
            {
                "approval_id": child.pending_approval_id,
                "tool": mcp_gateway.DELEGATE,
                "child_run_id": child.id,
            }
        )
    raise ProblemError(409, "approval_loop", "the specialist's approval could not be settled")


def specialist_agent(bench: Bench, specialist: team.Agent) -> CompiledSubAgent:
    async def work(state: dict[str, Any], config: RunnableConfig) -> dict[str, Any]:
        messages = state.get("messages") or []
        task = text_of(messages[-1]).strip() if messages else ""
        call_id = str((config.get("metadata") or {}).get("lc_subagent_tool_call_id") or "")
        child = await hand_over(bench, specialist.slug, task, call_id)
        answer = (child.answer or "").strip() or f"The specialist ended as {child.status}."
        if child.status != "done":
            answer = f"The specialist could not finish: {answer}"
        return {"messages": [AIMessage(answer)]}

    return CompiledSubAgent(
        name=specialist.slug,
        description=f"{specialist.name}. {specialist.description}".strip(),
        runnable=RunnableLambda(work),
    )


class Ledger(AgentMiddleware[Any, Any, Any]):
    def __init__(self, bench: Bench, *, native: bool) -> None:
        super().__init__()
        self.bench = bench
        self.native = native
        self.lock = asyncio.Lock()

    def _offered(self, tool: BaseTool | dict[str, Any], ready: set[str]) -> bool:
        name = str(tool.get("name") or "") if isinstance(tool, dict) else tool.name
        gateway = self.bench.alias.get(name)
        return gateway is None or gateway in ready

    async def awrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], Awaitable[ModelResponse[Any]]],
    ) -> ModelResponse[Any] | AIMessage:
        bench = self.bench
        run = bench.run
        if taken(run) >= bench.limit:
            return AIMessage(STEP_LIMIT_ANSWER)
        ready = bench.ready_names()
        brief = _deep_brief(
            run,
            bench.tools,
            bench.playbooks,
            team_work=bool(bench.specialists),
            native=self.native,
        )
        response = await handler(
            request.override(
                tools=[tool for tool in request.tools if self._offered(tool, ready)],
                system_message=SystemMessage(f"{bench.system}\n\n{brief}"),
            )
        )
        reply = next((m for m in reversed(response.result) if isinstance(m, AIMessage)), None)
        if reply is None:
            return response
        run.model = str(reply.response_metadata.get("model_name") or "") or run.model
        if len(reply.tool_calls) <= 1:
            return response
        single = AIMessage(
            content=reply.content,
            tool_calls=reply.tool_calls[:1],
            additional_kwargs={
                k: v for k, v in reply.additional_kwargs.items() if k != "tool_calls"
            },
            response_metadata=reply.response_metadata,
            usage_metadata=reply.usage_metadata,
            id=reply.id,
        )
        return ModelResponse(result=[single], structured_response=response.structured_response)

    async def awrap_tool_call(
        self, request: ToolCallRequest, handler: Handler
    ) -> ToolMessage | Command[Any]:
        async with self.lock:
            name = str(request.tool_call["name"])
            gateway = self.bench.alias.get(name)
            if gateway is not None:
                return await self._gateway(request, gateway)
            if request.tool is None:
                return await self._unknown(request)
            if name == TASK_TOOL:
                return await self._task(request, handler)
            return await self._builtin(request, handler)

    def _told(self, request: ToolCallRequest, step: dict[str, Any]) -> ToolMessage:
        return ToolMessage(
            f"{_step_outcome(step)}: {result_text(step)}",
            tool_call_id=str(request.tool_call["id"]),
            name=str(request.tool_call["name"]),
        )

    async def _record(self, request: ToolCallRequest, **fields: Any) -> dict[str, Any]:
        run = self.bench.run
        step = {
            "n": len(run.steps) + 1,
            "thought": thought_of(request),
            "arguments": clipped(dict(request.tool_call["args"])),
            "at": now().isoformat(),
            "call_id": str(request.tool_call["id"]),
            **fields,
        }
        run.steps = [*run.steps, step]
        run.updated_at = now()
        await self.bench.session.commit()
        return step

    async def _unknown(self, request: ToolCallRequest) -> ToolMessage:
        name = str(request.tool_call["name"])
        known = chain(self.bench.run, str(request.tool_call["id"]))
        step = (
            known[-1]
            if known
            else await self._record(
                request,
                tool=name,
                status="error",
                result={"error": f"{name} is not an available tool"},
            )
        )
        return self._told(request, step)

    async def _builtin(
        self, request: ToolCallRequest, handler: Handler
    ) -> ToolMessage | Command[Any]:
        name = str(request.tool_call["name"])
        reply = await handler(request)
        if chain(self.bench.run, str(request.tool_call["id"])):
            return reply
        text, failed = said(reply)
        result: dict[str, Any] = {"note": " ".join(text.split())[:NOTE_LIMIT]}
        if name == PLAN_TOOL and not failed:
            result = {"todos": request.tool_call["args"].get("todos") or []}
        await self._record(
            request,
            tool=f"{mcp_gateway.LOCAL}.{name}",
            status="error" if failed else "ok",
            result=result,
            builtin=True,
            **{"class": "read"},
        )
        return reply

    async def _task(self, request: ToolCallRequest, handler: Handler) -> ToolMessage | Command[Any]:
        bench = self.bench
        arguments = dict(request.tool_call["args"])
        slug = str(arguments.get("subagent_type") or "")
        task = str(arguments.get("description") or "").strip()
        known = chain(bench.run, str(request.tool_call["id"]))
        if known and not known[-1].get("child_run_id"):
            return self._told(request, known[-1])
        if not known:
            error = why_not(bench, slug, task)
            if error is not None:
                step = await self._record(
                    request,
                    tool=mcp_gateway.DELEGATE,
                    arguments={"agent": slug, "task": task},
                    status="error",
                    result={"error": error},
                    **{"class": "read"},
                )
                return self._told(request, step)
        bench.note = thought_of(request) or None
        try:
            return await handler(request)
        finally:
            bench.note = None

    async def _first(self, request: ToolCallRequest, name: str) -> None:
        bench = self.bench
        session, run = bench.session, bench.run
        arguments, reason = toolkit.split(bench.toolbox[name], dict(request.tool_call["args"]))
        call_id = str(request.tool_call["id"])
        ready = bench.ready_names()
        step: dict[str, Any] = {
            "n": len(run.steps) + 1,
            "thought": thought_of(request) or reason[:NOTE_LIMIT],
            "tool": name,
            "arguments": arguments,
            "status": "running",
            "at": now().isoformat(),
            "call_id": call_id,
        }
        done_before = next(
            (
                s
                for s in run.steps
                if s.get("tool") == name
                and s.get("status") == "ok"
                and mcp_gateway.digest(_arguments(json.dumps(s.get("arguments") or {})))
                == mcp_gateway.digest(arguments)
            ),
            None,
        )
        if done_before is not None:
            step.update(
                status="skipped", result={"note": f"already done in step {done_before['n']}"}
            )
            run.steps = [*run.steps, step]
            run.updated_at = now()
            await session.commit()
            return
        run.steps = [*run.steps, step]
        run.updated_at = now()
        await session.commit()
        bench.note = step["thought"] or None
        try:
            if name not in ready and bench.by_name[name].cls != "read":
                outcome = _unread(bench.by_name[name])
            else:
                outcome = await toolkit.invoke(
                    bench.toolbox[name], bench.execute, arguments, call_id
                )
        except ProblemError as exc:
            outcome = {"status": "error", "class": "", "data": {"error": exc.detail}}
        finally:
            bench.note = None
        step = {
            **step,
            "status": outcome["status"],
            "class": outcome.get("class"),
            "result": outcome.get("data"),
            "approval_id": outcome.get("approval_id"),
        }
        run.steps = [*run.steps[:-1], step]
        run.updated_at = now()
        await session.commit()

    async def _gateway(self, request: ToolCallRequest, name: str) -> ToolMessage:
        bench = self.bench
        run = bench.run
        call_id = str(request.tool_call["id"])
        if not chain(run, call_id):
            await self._first(request, name)
        for _ in range(PAUSES):
            last = chain(run, call_id)[-1]
            if last.get("status") != "pending_approval":
                return self._told(request, last)
            decision = last.get("decision")
            if decision is None:
                approval_id = str(last.get("approval_id") or "") or None
                await park(bench, approval_id, str(last.get("thought") or name))
                interrupt({"approval_id": approval_id, "tool": name, "step": last.get("n")})
                continue
            if decision != "approved" or last.get("replayed"):
                return self._told(request, last)
            await replay_approved(bench)
            run.updated_at = now()
            await bench.session.commit()
        raise ProblemError(409, "approval_loop", "the approval for this step could not be settled")


def build(bench: Bench, saver: BaseCheckpointSaver[str]) -> Agent:
    natives = bench.native_models()
    models: list[BaseChatModel] = [*natives, bench.steps_model()]
    backend = StateBackend()
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        Ledger(bench, native=bool(natives)),
        ModelCallLimitMiddleware(
            thread_limit=CALLS_PER_STEP * bench.limit + CALLS_SPARE, exit_behavior="end"
        ),
        TodoListMiddleware(),
        FilesystemMiddleware(backend=backend, tools=list(FILE_TOOLS)),
    ]
    if bench.specialists:
        middleware.append(
            SubAgentMiddleware(
                backend=backend,
                subagents=[specialist_agent(bench, agent) for agent in bench.specialists],
            )
        )
    if len(models) > 1:
        middleware.append(ModelFallbackMiddleware(*models[1:]))
    offered = [tool for name, tool in bench.toolbox.items() if name != mcp_gateway.DELEGATE]
    agent: Agent = create_agent(
        models[0],
        offered,
        system_prompt=bench.system,
        middleware=middleware,
        checkpointer=saver,
        name="resana-copilot-deep",
    )
    return agent


def thread(run_id: str) -> RunnableConfig:
    return {
        "configurable": {"thread_id": deep_thread(run_id)},
        "recursion_limit": RECURSION_LIMIT,
    }


async def parked(rt: Runtime, run_id: str) -> bool:
    saver = await checkpoints(rt).saver()
    return await saver.aget_tuple({"configurable": {"thread_id": deep_thread(run_id)}}) is not None


async def advance(bench: Bench) -> bool:
    await bench.prepare(lead=DEEP_LEAD)
    agent = build(bench, await checkpoints(bench.rt).saver())
    config = thread(bench.run.id)
    token = var_child_runnable_config.set(None)
    try:
        snapshot = await agent.aget_state(config)
        payload: Any
        if snapshot.interrupts:
            payload = Command(resume=verdict(bench.run))
        elif snapshot.next:
            payload = None
        else:
            payload = {"messages": [HumanMessage(bench.run.goal)]}
        result = await agent.ainvoke(payload, config, durability="sync")
    finally:
        var_child_runnable_config.reset(token)
    if result.get("__interrupt__"):
        return True
    messages = result.get("messages") or []
    reply = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    thought = str(reply.additional_kwargs.get("thought") or "") if reply is not None else ""
    bench.run.answer = ((text_of(reply) if reply is not None else "") or thought).strip()
    bench.run.status = "done"
    return False
