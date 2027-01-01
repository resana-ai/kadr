from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import Command

from kadr_platform.agentic import bench, checkpoint, deep, models, prompting, runner
from kadr_platform.agentic import tools as toolkit
from kadr_platform.services import mcp_gateway

pytestmark = pytest.mark.anyio


def _tool(name: str, cls: str = "read", schema: dict[str, Any] | None = None) -> mcp_gateway.Tool:
    product, _, tool = name.partition(".")
    return mcp_gateway.Tool(
        name=name,
        product=product,
        tool=tool,
        description=f"Does {tool}\n  for the   person.",
        input_schema=schema
        or {"properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
        cls=cls,
    )


class Scripted:
    def __init__(self, *outputs: dict[str, Any]) -> None:
        self.outputs = list(outputs)
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> Any:
        self.requests.append(request)
        return SimpleNamespace(output=self.outputs.pop(0), model="unit-model")


def test_the_run_graph_is_think_act_approve_resolve_finish() -> None:
    drawn = runner.blueprint().compile().get_graph()
    assert set(drawn.nodes) == {
        "__start__",
        "think",
        "act",
        "approve",
        "resolve",
        "finish",
        "__end__",
    }
    edges = {(edge.source, edge.target) for edge in drawn.edges}
    assert edges == {
        ("__start__", "think"),
        ("__start__", "resolve"),
        ("think", "act"),
        ("think", "finish"),
        ("act", "think"),
        ("act", "approve"),
        ("approve", "resolve"),
        ("resolve", "think"),
        ("resolve", "approve"),
        ("finish", "__end__"),
    }
    assert runner.thread("cop_1")["configurable"] == {"thread_id": "cop_1"}
    assert deep.thread("cop_1")["configurable"] == {"thread_id": "cop_1:deep"}


def test_a_gateway_tool_becomes_a_langchain_tool_with_a_safe_name() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        calls.append((name, arguments))
        return {"status": "ok", "class": "outward", "data": {"id": "job_1"}}

    made = toolkit.as_tool(_tool("fori.publish_job", "outward"), call)
    assert made.name == "fori__publish_job"
    assert made.description == "[outward] Does publish_job for the person."
    assert made.args_schema == {
        "type": "object",
        "properties": {"job_id": {"type": "string"}, "why": toolkit.REASON_SCHEMA},
        "required": ["job_id"],
    }
    assert made.metadata == {
        "gateway": "fori.publish_job",
        "class": "outward",
        "product": "fori",
        "reason": True,
    }
    assert toolkit.parameters(None) == {"type": "object", "properties": {}}
    assert toolkit.parameters({"type": "string"}) == {"type": "object", "properties": {}}
    assert toolkit.split(made, {"job_id": "j1", "why": " Publish  it\nnow "}) == (
        {"job_id": "j1"},
        "Publish it now",
    )
    assert toolkit.split(made, {"job_id": "j1"}) == ({"job_id": "j1"}, "")
    assert toolkit.split(None, {"why": "kept"}) == ({"why": "kept"}, "")
    own = toolkit.as_tool(
        _tool("kadr.ask", schema={"properties": {"why": {"type": "string"}}}), call
    )
    assert own.args_schema == {"type": "object", "properties": {"why": {"type": "string"}}}
    assert toolkit.split(own, {"why": "the tool's own argument"}) == (
        {"why": "the tool's own argument"},
        "",
    )


async def test_a_tool_call_returns_the_gateway_outcome_whatever_its_arguments_are_named() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        calls.append((name, arguments))
        return {"status": "ok", "class": "read", "data": {"n": len(calls)}}

    made = toolkit.as_tool(_tool("kadr.search"), call)
    plain = await toolkit.invoke(made, call, {"job_id": "j1", "extra": [1, 2]}, "call_1")
    assert plain == {"status": "ok", "class": "read", "data": {"n": 1}}
    reserved = await toolkit.invoke(made, call, {"config": {"a": 1}, "run_manager": "x"}, "call_2")
    assert reserved["data"] == {"n": 2}
    assert calls == [
        ("kadr.search", {"job_id": "j1", "extra": [1, 2]}),
        ("kadr.search", {"config": {"a": 1}, "run_manager": "x"}),
    ]
    message = await made.ainvoke(
        {"type": "tool_call", "name": made.name, "args": {"job_id": "j2"}, "id": "call_3"}
    )
    assert isinstance(message, ToolMessage)
    assert message.artifact["data"] == {"n": 3}
    assert message.content == '{"status": "ok", "class": "read", "data": {"n": 3}}'


async def test_the_structured_model_keeps_the_old_prompt_and_speaks_tool_calls() -> None:
    llm = Scripted(
        {
            "thought": "Look it up",
            "action": "call_tool",
            "tool": "kadr.list_jobs",
            "arguments_json": '{"status": "open"}',
            "message": "",
        },
        {"thought": "Done", "action": "finish", "tool": "", "arguments_json": "", "message": ""},
        {"thought": "", "action": "call_tool", "tool": "", "arguments_json": "{", "message": "Hi"},
    )
    model = models.StepChatModel(llm=llm, prefer="resana-fast", labels=("org:o1",), end_user="o1")
    called = await model.ainvoke([SystemMessage("You are a copilot."), HumanMessage("Goal: x")])
    assert isinstance(called, AIMessage)
    assert called.content == ""
    assert called.tool_calls[0]["name"] == "kadr.list_jobs"
    assert called.tool_calls[0]["args"] == {"status": "open"}
    assert called.additional_kwargs["thought"] == "Look it up"
    assert called.response_metadata["model_name"] == "unit-model"
    request = llm.requests[0]
    assert (request.system, request.user) == ("You are a copilot.", "Goal: x")
    assert (request.prefer, request.tags, request.end_user) == ("resana-fast", ("org:o1",), "o1")
    assert request.schema == prompting.STEP_SCHEMA
    assert request.schema_name == "copilot_step"
    finished = await model.ainvoke([HumanMessage("Goal: x")])
    assert finished.tool_calls == []
    assert finished.additional_kwargs["thought"] == "Done"
    toolless = await model.ainvoke([HumanMessage("Goal: x")])
    assert (toolless.content, toolless.tool_calls) == ("Hi", [])


async def test_the_structured_model_renders_a_conversation_when_tools_are_bound() -> None:
    llm = Scripted(
        {"thought": "", "action": "finish", "tool": "", "arguments_json": "", "message": "ok"}
    )

    async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"status": "ok"}

    bound = models.StepChatModel(llm=llm).bind_tools([toolkit.as_tool(_tool("kadr.get_job"), call)])
    await bound.ainvoke(
        [
            SystemMessage("Rules."),
            SystemMessage([{"type": "text", "text": "More rules."}]),
            HumanMessage("Find the job"),
            AIMessage(
                "Looking",
                tool_calls=[{"name": "kadr__get_job", "args": {"job_id": "j1"}, "id": "c1"}],
            ),
            ToolMessage("ok: found", tool_call_id="c1", name="kadr__get_job"),
        ]
    )
    request = llm.requests[0]
    assert request.system == "Rules.\n\nMore rules."
    assert request.user.startswith(
        "Conversation so far:\n"
        "person: Find the job\n"
        'you: Looking; called kadr__get_job {"job_id": "j1"}\n'
        "result of kadr__get_job: ok: found\n\n"
        "Tools:\n- kadr__get_job [read] Does get_job for the person. | args: job_id:string"
    )
    assert request.user.endswith(models.NEXT_STEP)


def test_past_steps_become_a_tool_calling_transcript() -> None:
    steps = [
        {
            "n": 1,
            "thought": "Publish it",
            "tool": "fori.publish_job",
            "arguments": {"job_id": "j1"},
            "status": "pending_approval",
            "decision": "approved",
            "result": None,
        },
        {
            "n": 2,
            "thought": "",
            "tool": "fori.publish_job",
            "arguments": {"job_id": "j1"},
            "status": "ok",
            "approved_retry": True,
            "result": {"published": True},
        },
    ]
    asked, waited, retried, done = bench.transcript(steps)
    assert isinstance(asked, AIMessage)
    assert asked.content == "Publish it"
    assert asked.tool_calls == [
        {"name": "fori__publish_job", "args": {"job_id": "j1"}, "id": "step_1", "type": "tool_call"}
    ]
    assert isinstance(waited, ToolMessage)
    assert (waited.tool_call_id, waited.name) == ("step_1", "fori__publish_job")
    assert waited.content == "pending_approval, then approved by the person: null"
    assert isinstance(retried, AIMessage)
    assert isinstance(done, ToolMessage)
    assert isinstance(done.content, str)
    assert done.content.startswith("ok (the action the person approved; it is done, do not repeat")
    assert done.content.endswith('{"published": true}')


def test_only_real_steps_count_against_the_company_limit() -> None:
    run: Any = SimpleNamespace(
        agent=None,
        steps=[
            {"n": 1, "tool": "resana.write_todos", "builtin": True},
            {"n": 2, "tool": "kadr.list_jobs", "status": "ok"},
            {"n": 3, "tool": "kadr.publish_job", "status": "pending_approval"},
            {"n": 4, "tool": "kadr.publish_job", "status": "ok", "approved_retry": True},
            {"n": 5, "tool": "nope", "status": "error"},
        ],
    )
    assert bench.taken(run) == 3
    assert bench.actor(run) == "resana-copilot"
    run.agent = "shifts"
    assert bench.actor(run) == "resana-copilot:shifts"


def test_the_prompts_for_native_and_deep_runs_explain_the_tool_names() -> None:
    run: Any = SimpleNamespace(goal="g", skills=[], steps=[])
    tools = [_tool("kadr.list_jobs")]
    native = prompting._native_brief(run, tools, [], [])
    assert native.startswith("Today: ")
    assert "kadr.list_jobs is kadr__list_jobs" in native
    assert "answer the person in plain text" in native
    assert "Goal:" not in native
    planned = prompting._deep_brief(run, tools, [], team_work=True, native=False)
    assert "work from a plan" in planned
    assert "with the task tool" in planned
    assert "kadr.list_jobs is kadr__list_jobs" in planned
    assert "answer the person in plain text" not in planned
    alone = prompting._deep_brief(run, tools, [], team_work=False, native=True)
    assert "with the task tool" not in alone
    assert "answer the person in plain text" in alone


def test_deep_run_bookkeeping_is_keyed_by_the_tool_call() -> None:
    run: Any = SimpleNamespace(
        steps=[
            {"n": 1, "call_id": "a", "status": "pending_approval"},
            {"n": 2, "call_id": "b", "status": "ok"},
            {"n": 3, "call_id": "a", "status": "ok", "approved_retry": True},
        ]
    )
    assert [s["n"] for s in deep.chain(run, "a")] == [1, 3]
    assert deep.chain(run, "missing") == []
    assert deep.clipped({"content": "x" * 3000, "path": "/n.md", "n": 3}) == {
        "content": "x" * 2000 + "…",
        "path": "/n.md",
        "n": 3,
    }
    assert deep.said(ToolMessage("written", tool_call_id="c")) == ("written", False)
    assert deep.said(ToolMessage("no such file", tool_call_id="c", status="error")) == (
        "no such file",
        True,
    )
    update: Command[str] = Command(
        update={"todos": [], "messages": [ToolMessage("Updated", tool_call_id="c")]}
    )
    assert deep.said(update) == ("Updated", False)
    assert deep.said(Command(update={"files": {}})) == ("", False)
    assert deep.PLAN == "resana.write_todos"


def test_the_checkpointer_reads_its_connection_from_the_database_url() -> None:
    info = checkpoint.conninfo(
        "postgresql+asyncpg://core:s3cret@db.internal:6432/platform?ssl=true"
    )
    assert "host=db.internal" in info
    assert "port=6432" in info
    assert "user=core" in info
    assert "dbname=platform" in info
    assert "sslmode=require" in info
    assert "search_path=platform" in info
    local = checkpoint.conninfo("postgresql+asyncpg://postgres@/platform")
    assert "host=localhost" in local
    assert "port=5432" in local
    assert "sslmode" not in local


async def test_runs_are_kept_in_memory_when_asked_or_when_postgres_is_away(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kept = checkpoint.Checkpoints("postgresql+asyncpg://nobody@127.0.0.1:1/none", "memory")
    saver = await kept.saver()
    assert type(saver).__name__ == "InMemorySaver"
    assert kept.durable is False
    assert await kept.saver() is saver
    await kept.forget("cop_1")
    await kept.close()

    monkeypatch.setattr(checkpoint, "CONNECT_SECONDS", 0.3)
    away = checkpoint.Checkpoints("postgresql+asyncpg://nobody@127.0.0.1:1/none", "postgres")
    away.graphs["run"] = object()
    fallback = await away.saver()
    assert type(fallback).__name__ == "InMemorySaver"
    assert away.durable is False
    assert away.kind == "postgres"
    assert await away.saver() is fallback
    assert "run" in away.graphs

    class Pool:
        closed = False

        async def close(self) -> None:
            self.closed = True

    pool, back = Pool(), object()

    async def reachable(self: checkpoint.Checkpoints) -> tuple[Any, Any]:
        return pool, back

    monkeypatch.setattr(checkpoint.Checkpoints, "_postgres", reachable)
    away._retry_at = 0.0
    assert await away.saver() is back
    assert away.durable is True
    assert away.graphs == {}
    await away.close()
    assert pool.closed is True
