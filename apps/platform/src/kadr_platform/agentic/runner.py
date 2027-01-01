import json
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import var_child_runnable_config
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime as GraphRuntime
from langgraph.types import Command, StateSnapshot, interrupt

from kadr_platform.agentic import tools as toolkit
from kadr_platform.agentic.bench import (
    STEP_LIMIT_ANSWER,
    Bench,
    now,
    replay_approved,
    report_to_parent,
    result_text,
    taken,
    tell_owner,
)
from kadr_platform.agentic.checkpoint import Checkpoints
from kadr_platform.agentic.models import text_of
from kadr_platform.agentic.prompting import _arguments, _unread
from kadr_platform.errors import ProblemError
from kadr_platform.models import CopilotRun
from kadr_platform.runtime import Runtime
from kadr_platform.services import mcp_gateway

GRAPH = "run"
RECURSION_LIMIT = 200


class RunState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    waiting: dict[str, Any] | None
    verdict: dict[str, Any] | None


def _observed(call_id: str, step: dict[str, Any]) -> ToolMessage:
    return ToolMessage(
        f"{step.get('status')}: {result_text(step)}",
        tool_call_id=call_id,
        name=toolkit.safe_name(str(step.get("tool"))),
    )


async def think(state: RunState, runtime: GraphRuntime[Bench]) -> Command[Literal["act", "finish"]]:
    bench = runtime.context
    run = bench.run
    await bench.prepare()
    if taken(run) >= bench.limit:
        run.answer = run.answer or STEP_LIMIT_ANSWER
        return Command(goto="finish")
    reply = await bench.decide()
    run.model = str(reply.response_metadata.get("model_name") or "") or run.model
    if not reply.tool_calls:
        thought = str(reply.additional_kwargs.get("thought") or "")
        run.answer = (text_of(reply) or thought).strip()
        return Command(goto="finish", update={"messages": [reply]})
    return Command(goto="act", update={"messages": [reply]})


async def act(
    state: RunState, runtime: GraphRuntime[Bench]
) -> Command[Literal["think", "approve"]]:
    bench = runtime.context
    session, run = bench.session, bench.run
    await bench.prepare()
    reply = next(m for m in reversed(state["messages"]) if isinstance(m, AIMessage))
    call = reply.tool_calls[0]
    name = str(call["name"])
    arguments = dict(call["args"])
    call_id = str(call["id"] or f"step_{len(run.steps) + 1}")
    ready = bench.ready_names()
    step: dict[str, Any] = {
        "n": len(run.steps) + 1,
        "thought": str(reply.additional_kwargs.get("thought") or "")[:600],
        "tool": name,
        "arguments": arguments,
        "status": "running",
        "at": now().isoformat(),
    }
    if name not in bench.by_name:
        step.update(status="error", result={"error": f"{name} is not an available tool"})
        run.steps = [*run.steps, step]
        await session.commit()
        return Command(goto="think", update={"messages": [_observed(call_id, step)]})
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
        step.update(status="skipped", result={"note": f"already done in step {done_before['n']}"})
        run.steps = [*run.steps, step]
        run.updated_at = now()
        await session.commit()
        return Command(goto="think", update={"messages": [_observed(call_id, step)]})
    run.steps = [*run.steps, step]
    run.updated_at = now()
    await session.commit()
    bench.note = step["thought"] or None
    try:
        if name not in ready and bench.by_name[name].cls != "read":
            outcome = _unread(bench.by_name[name])
        else:
            outcome = await toolkit.invoke(bench.toolbox[name], bench.execute, arguments, call_id)
    except ProblemError as exc:
        outcome = {"status": "error", "class": "", "data": {"error": exc.detail}}
    finally:
        bench.note = None
    child_id = outcome.get("child_run_id")
    step = {
        **step,
        "status": outcome["status"],
        "class": outcome.get("class"),
        "result": outcome.get("data"),
        "approval_id": outcome.get("approval_id"),
        **({"child_run_id": child_id} if child_id else {}),
    }
    run.steps = [*run.steps[:-1], step]
    run.updated_at = now()
    if outcome["status"] == "pending_approval":
        bench.approval_detail = step["thought"] or name
        waiting = {"approval_id": step["approval_id"], "tool": name, "step": step["n"]}
        return Command(
            goto="approve", update={"messages": [_observed(call_id, step)], "waiting": waiting}
        )
    await session.commit()
    return Command(goto="think", update={"messages": [_observed(call_id, step)]})


async def approve(state: RunState) -> dict[str, Any]:
    return {"verdict": interrupt(state.get("waiting") or {})}


async def resolve(
    state: RunState, runtime: GraphRuntime[Bench]
) -> Command[Literal["think", "approve"]]:
    bench = runtime.context
    session, run = bench.session, bench.run
    pending = await replay_approved(bench)
    run.updated_at = now()
    if pending is not None:
        waiting = {"approval_id": pending["approval_id"], "step": pending["n"]}
        return Command(goto="approve", update={"waiting": waiting, "verdict": None})
    await session.commit()
    return Command(goto="think", update={"waiting": None, "verdict": None})


async def finish(state: RunState, runtime: GraphRuntime[Bench]) -> dict[str, Any]:
    runtime.context.run.status = "done"
    return {"waiting": None, "verdict": None}


def _entry(state: RunState) -> Literal["think", "resolve"]:
    return "resolve" if state.get("verdict") else "think"


def blueprint() -> StateGraph[RunState, Bench, RunState, RunState]:
    graph: StateGraph[RunState, Bench, RunState, RunState] = StateGraph(
        RunState, context_schema=Bench
    )
    graph.add_node("think", think, destinations=("act", "finish"))
    graph.add_node("act", act, destinations=("think", "approve"))
    graph.add_node("approve", approve)
    graph.add_node("resolve", resolve, destinations=("think", "approve"))
    graph.add_node("finish", finish)
    graph.add_conditional_edges(START, _entry, {"think": "think", "resolve": "resolve"})
    graph.add_edge("approve", "resolve")
    graph.add_edge("finish", END)
    return graph


def checkpoints(rt: Runtime) -> Checkpoints:
    if rt.checkpoints is None:
        rt.checkpoints = Checkpoints(rt.settings.database_url, rt.settings.copilot_checkpointer)
    return rt.checkpoints


async def compiled(rt: Runtime) -> CompiledStateGraph[RunState, Bench, RunState, RunState]:
    store = checkpoints(rt)
    saver = await store.saver()
    graph: CompiledStateGraph[RunState, Bench, RunState, RunState] | None = store.graphs.get(GRAPH)
    if graph is None:
        graph = blueprint().compile(checkpointer=saver, name="resana-copilot-run")
        store.graphs[GRAPH] = graph
    return graph


def thread(run_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": RECURSION_LIMIT}


def verdict(run: CopilotRun) -> dict[str, Any]:
    decided = next((s for s in reversed(run.steps) if s.get("decision")), {})
    return {
        "approval_id": decided.get("approval_id"),
        "decision": decided.get("decision"),
        "at": now().isoformat(),
    }


async def publish_approval(bench: Bench, snapshot: StateSnapshot) -> None:
    run = bench.run
    step = run.steps[-1] if run.steps else {}
    approval_id = step.get("approval_id")
    if (
        not isinstance(approval_id, str)
        or not approval_id
        or step.get("status") != "pending_approval"
        or step.get("decision")
        or not snapshot.next
        or len(snapshot.interrupts) != 1
        or not isinstance(waiting := snapshot.interrupts[0].value, dict)
        or waiting.get("approval_id") != approval_id
    ):
        raise ProblemError(409, "checkpoint_missing", "the approval could not be checkpointed")
    run.status = "waiting_approval"
    run.pending_approval_id = approval_id
    run.updated_at = now()
    if bench.approval_detail is not None:
        await tell_owner(bench.session, bench.rt, run, "approval_requested", bench.approval_detail)
    await report_to_parent(bench.session, run)
    await bench.session.commit()


async def advance(bench: Bench) -> bool:
    graph = await compiled(bench.rt)
    config = thread(bench.run.id)
    token = var_child_runnable_config.set(None)
    try:
        snapshot = await graph.aget_state(config)
        payload: Any
        if snapshot.interrupts:
            payload = Command(resume=verdict(bench.run))
        elif snapshot.next:
            payload = None
        elif bench.run.steps:
            payload = {"messages": [], "verdict": verdict(bench.run)}
        else:
            payload = {"messages": []}
        result = await graph.ainvoke(payload, config, context=bench, durability="sync")
        if result.get("__interrupt__"):
            await publish_approval(bench, await graph.aget_state(config))
            return True
    finally:
        var_child_runnable_config.reset(token)
    return False
