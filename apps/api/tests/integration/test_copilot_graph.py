import json
import time
from collections.abc import Callable
from typing import Any

import anyio
import httpx
import pytest
from api_harness import Stack, free_port, serve_in_thread
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from test_copilot import ScriptedLlm, _core, _register, _wait, call, finish

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

RUNS = "/platform/v1/copilot/runs"


async def _until(
    core: httpx.AsyncClient, run_id: str, ready: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run: dict[str, Any] = (await core.get(f"{RUNS}/{run_id}")).json()
        if ready(run) or run["status"] == "failed":
            return run
        await anyio.sleep(0.2)
    raise AssertionError(f"run {run_id} never got there: {run}")


class FakeGateway:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.replies: list[Any] = []

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.post("/v1/chat/completions")
        async def completions(request: Request) -> JSONResponse:
            body = await request.json()
            self.requests.append(body)
            reply = self.replies.pop(0)
            if isinstance(reply, int):
                return JSONResponse({"error": {"message": "the model is down"}}, status_code=reply)
            return JSONResponse(
                {
                    "id": f"chatcmpl-{len(self.requests)}",
                    "object": "chat.completion",
                    "created": 1,
                    "model": body["model"],
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "tool_calls" if reply.get("tool_calls") else "stop",
                            "message": {"role": "assistant", **reply},
                        }
                    ],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
                }
            )

        return app


def calls(name: str, arguments: dict[str, Any], said: str, call_id: str) -> dict[str, Any]:
    function = {"name": name, "arguments": json.dumps(arguments)}
    return {
        "content": said,
        "tool_calls": [{"id": call_id, "type": "function", "function": function}],
    }


async def _parked(stack: Stack, run_id: str) -> Any:
    from kadr_platform.agentic import runner

    graph = await runner.compiled(stack.prt)
    return await graph.aget_state(runner.thread(run_id))


@pytest.mark.parametrize("mode", ["steps", "deep", "delegated"])
async def test_a_decision_is_visible_only_after_the_interrupt_is_saved(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from kadr_platform.agentic import deep, runner
    from kadr_platform.errors import ProblemError
    from kadr_platform.models import Approval, User
    from kadr_platform.services import copilot

    await _register(stack, platform_env)
    product = platform_env["__product"]
    product.calls.clear()
    writer, reader = stack.prt, platform_env["__app"].state.rt
    tool = "fori__publish_job" if mode == "deep" else "fori.publish_job"
    plans = [call(tool, {"job_id": "job_fake_1"})]
    replies = [finish("Published after approval.")]
    if mode == "delegated":
        task = "Publish the open backend developer job job_fake_1 on the careers site"
        plans.insert(0, call("task", {"description": task, "subagent_type": "shifts"}))
        replies.insert(0, finish("Published job_fake_1."))
    monkeypatch.setattr(writer, "llm", ScriptedLlm(plans))
    monkeypatch.setattr(reader, "llm", ScriptedLlm(replies))
    store = runner.checkpoints(writer)
    saver = await store.saver()
    assert store.durable
    write = type(saver).aput_writes
    reached, release = anyio.Event(), anyio.Event()
    thread_id = ""

    async def gated(target: Any, config: Any, writes: Any, *args: Any, **kwargs: Any) -> None:
        current = config["configurable"]["thread_id"]
        if current == thread_id and any(key == "__interrupt__" for key, _ in writes):
            reached.set()
            await release.wait()
        await write(target, config, writes, *args, **kwargs)

    monkeypatch.setattr(type(saver), "aput_writes", gated)
    core = await _core(stack, "sara")
    async with core, writer.sessionmaker() as session:
        user = await session.get(User, stack.uid("sara"))
        assert user is not None
        run = await copilot.start(
            session,
            writer,
            org_id=stack.org,
            user=user,
            goal="Publish this job",
            locale="en",
            mode="steps" if mode == "steps" else "deep",
        )
        thread_id = run.id if mode == "steps" else deep.deep_thread(run.id)
        path = f"{RUNS}/{run.id}"
        try:
            with anyio.fail_after(20):
                await reached.wait()
            before = (await core.get(path)).json()
            if mode == "delegated" and before["status"] == "running":
                child = before["children"][0]
                assert child["status"] == "waiting_approval"
                early = await core.post(
                    f"{RUNS}/{child['id']}/decisions",
                    json={"approval_id": child["pending_approval_id"], "decision": "approve"},
                )
                assert early.status_code == 409, early.text
        finally:
            release.set()
        waiting = await _wait(core, run.id, "waiting_approval", "failed")
        assert before["status"] == "running"
        assert before["pending_approval_id"] is None
        assert [s["status"] for s in before["steps"]] == ["running"]
        assert not product.calls
        assert waiting["status"] == "waiting_approval", waiting
        config = runner.thread(run.id) if mode == "steps" else deep.thread(run.id)
        checkpoint = await saver.aget_tuple(config)
        assert checkpoint is not None
        assert any(key == "__interrupt__" for _, key, _ in checkpoint.pending_writes or [])
        await session.refresh(run)
        approval_id = waiting["pending_approval_id"]
        assert approval_id
        assert run.pending_approval_id == approval_id
        approval = await session.get(Approval, approval_id)
        assert approval is not None
        assert approval.status == "pending"
        accepted = await core.post(
            f"{path}/decisions", json={"approval_id": approval_id, "decision": "approve"}
        )
        assert accepted.status_code == 202, accepted.text
        complete = await _wait(core, run.id, "done", "failed")
        assert complete["status"] == "done", complete
        assert complete["answer"] == "Published after approval."
        with pytest.raises(ProblemError) as stale:
            await copilot.decide(
                session,
                writer,
                run=run,
                user=user,
                approval_id=approval_id,
                decision="approve",
                background=False,
            )
        assert stale.value.code == "not_waiting"
        assert [c["tool"] for c in product.calls] == ["publish_job"]


async def test_a_waiting_run_is_parked_on_a_checkpoint_another_worker_can_resume(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.agentic import runner
    from kadr_platform.models import CopilotRun, User
    from kadr_platform.services import copilot

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original, worker_original = rt.llm, stack.prt.llm
    rt.llm = ScriptedLlm(
        [
            call("fori.list_jobs", {"status": "open"}, "Find the job"),
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it"),
        ]
    )
    stack.prt.llm = ScriptedLlm([finish("Published job_fake_1.")])
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        started = await core.post(RUNS, json={"goal": "Publish the backend job"})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert run["plan"] == []

        parked = await _parked(stack, run["id"])
        assert parked.next == ("approve",)
        assert [i.value for i in parked.interrupts] == [
            {"approval_id": run["pending_approval_id"], "tool": "fori.publish_job", "step": 2}
        ]
        assert parked.values["waiting"]["approval_id"] == run["pending_approval_id"]
        kinds = [m.type for m in parked.values["messages"]]
        assert kinds == ["ai", "tool", "ai", "tool"]
        assert parked.values["messages"][2].tool_calls[0]["name"] == "fori.publish_job"
        assert parked.values["messages"][3].content.startswith("pending_approval:")
        saver = await runner.checkpoints(stack.prt).saver()
        assert type(saver).__name__ == "AsyncPostgresSaver"
        assert runner.checkpoints(stack.prt).durable

        async with stack.prt.sessionmaker() as session:
            row = await session.get(CopilotRun, run["id"])
            sara = await session.get(User, stack.uid("sara"))
            assert row is not None
            assert sara is not None
            await copilot.decide(
                session,
                stack.prt,
                run=row,
                user=sara,
                approval_id=run["pending_approval_id"],
                decision="approve",
                background=False,
            )
            await session.refresh(row)
            assert row.status == "done"
            assert row.answer == "Published job_fake_1."
            assert [s["status"] for s in row.steps] == ["ok", "pending_approval", "ok"]
            assert row.steps[2]["approved_retry"] is True
        assert [c["tool"] for c in product.calls] == ["list_jobs", "publish_job"]
        assert len(stack.prt.llm.requests) == 1
        assert "then approved by the person" in stack.prt.llm.prompts[0]
        assert await saver.aget_tuple(runner.thread(run["id"])) is None
        assert (await _parked(stack, run["id"])).next == ()
    finally:
        rt.llm, stack.prt.llm = original, worker_original


async def test_a_rejected_step_is_not_done_and_the_run_goes_on(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it"),
            finish("I did not publish the job because you said no."),
        ]
    )
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        started = await core.post(RUNS, json={"goal": "Publish the backend job now"})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "reject"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert [s["status"] for s in run["steps"]] == ["pending_approval"]
        assert run["steps"][0]["decision"] == "rejected"
        assert "approved_retry" not in run["steps"][0]
        assert run["answer"].startswith("I did not publish")
        assert "pending_approval, then rejected by the person" in rt.llm.prompts[1]
        assert product.calls == []
        assert (await _parked(stack, run["id"])).next == ()
    finally:
        rt.llm = original


async def test_a_run_without_a_checkpoint_resumes_from_its_row(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.agentic import runner

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it"),
            finish("Published after the restart."),
        ]
    )
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        started = await core.post(RUNS, json={"goal": "Publish the job, then restart"})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert (await _parked(stack, run["id"])).next == ("approve",)
        await runner.checkpoints(stack.prt).forget(run["id"])
        assert (await _parked(stack, run["id"])).next == ()
        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert [s["status"] for s in run["steps"]] == ["pending_approval", "ok"]
        assert run["steps"][1]["approved_retry"] is True
        assert run["answer"] == "Published after the restart."
        assert [c["tool"] for c in product.calls] == ["publish_job"]
    finally:
        rt.llm = original


async def test_a_deep_run_plans_keeps_notes_and_records_every_step(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    todos = [
        {"content": "Find the open job", "status": "in_progress"},
        {"content": "Tell the person", "status": "pending"},
    ]
    rt.llm = ScriptedLlm(
        [
            call("write_todos", {"todos": todos}, "Plan the work"),
            call("fori__list_jobs", {"status": "open"}, "Look the job up"),
            call("write_file", {"file_path": "/notes.md", "content": "job_fake_1"}, "Keep the id"),
            call("fori__list_jobs", {"status": "open"}, "Look again"),
            call("no_such_tool", {}, "Try something that does not exist"),
            finish("job_fake_1 is the open job."),
        ]
    )
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        bad = await core.post(RUNS, json={"goal": "Find the open job", "mode": "wide"})
        assert bad.status_code == 422
        started = await core.post(RUNS, json={"goal": "Find the open job", "mode": "deep"})
        assert started.status_code == 202, started.text
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "job_fake_1 is the open job."
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("resana.write_todos", "ok"),
            ("fori.list_jobs", "ok"),
            ("resana.write_file", "ok"),
            ("fori.list_jobs", "skipped"),
            ("no_such_tool", "error"),
        ]
        assert run["plan"] == todos
        assert run["steps"][0]["builtin"] is True
        assert run["steps"][0]["result"] == {"todos": todos}
        assert run["steps"][1]["thought"] == "Look the job up"
        assert run["steps"][3]["result"] == {"note": "already done in step 2"}
        assert run["model"] == "scripted"
        assert [c["tool"] for c in product.calls] == ["list_jobs"]
        first = rt.llm.requests[0]
        assert "work from a plan" in first.system
        assert "You are Resana Copilot" in first.system
        shown = first.user.split("Tools:\n")[1]
        for name in ("write_todos", "read_file", "write_file", "task", "fori__list_jobs"):
            assert f"- {name} " in shown, name
        assert "- execute " not in shown
        assert "- resana__delegate " not in shown
        assert "person: Find the open job" in first.user
        assert "result of fori__list_jobs: ok:" in rt.llm.prompts[2]
        assert first.tags[:2] == ("product:resana", "feature:copilot")
    finally:
        rt.llm = original


async def test_a_deep_run_hands_parts_to_specialists_and_still_waits_for_the_person(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.agentic import deep, runner

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    task = "Publish the open backend developer job job_fake_1 on the careers site"
    rt.llm = ScriptedLlm(
        [
            call("task", {"description": "too short", "subagent_type": "shifts"}, "Hand it over"),
            call("task", {"description": task, "subagent_type": "shifts"}, "Hand it over well"),
            call("fori.list_jobs", {}, "Find the job"),
            call("fori.publish_job", {"job_id": "job_fake_1"}, "Publish it"),
            finish("Published job_fake_1 on the careers site."),
            call("fori__publish_job", {"job_id": "job_fake_2"}, "Publish the second one myself"),
            finish("Both jobs are published."),
        ]
    )
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        started = await core.post(RUNS, json={"goal": "Publish both jobs", "mode": "deep"})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("resana.delegate", "error"),
            ("resana.delegate", "pending_approval"),
        ]
        assert "full sentence" in run["steps"][0]["result"]["error"]
        handed = run["steps"][1]
        assert handed["arguments"] == {"agent": "shifts", "task": task}
        assert handed["approval_id"] == run["pending_approval_id"]
        child = run["children"][0]
        assert (child["id"], child["agent"], child["status"]) == (
            handed["child_run_id"],
            "shifts",
            "waiting_approval",
        )
        saver = await runner.checkpoints(stack.prt).saver()
        thread = deep.thread(run["id"])
        assert await saver.aget_tuple(thread) is not None
        assert "You lead a team of specialist agents" in rt.llm.requests[0].system
        assert "with the task tool" in rt.llm.requests[0].system
        assert rt.llm.requests[2].system.startswith("You are Shift hiring lead")

        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _until(
            core, run["id"], lambda r: len(r["steps"]) == 3 and r["status"] != "running"
        )
        assert run["status"] == "waiting_approval", run
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("resana.delegate", "error"),
            ("resana.delegate", "ok"),
            ("fori.publish_job", "pending_approval"),
        ]
        assert run["steps"][1]["result"]["answer"] == "Published job_fake_1 on the careers site."
        assert run["children"][0]["status"] == "done"
        assert "Published job_fake_1 on the careers site." in rt.llm.prompts[5]

        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "Both jobs are published."
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("resana.delegate", "error"),
            ("resana.delegate", "ok"),
            ("fori.publish_job", "pending_approval"),
            ("fori.publish_job", "ok"),
        ]
        assert run["steps"][2]["decision"] == "approved"
        assert run["steps"][3]["approved_retry"] is True
        assert [c["tool"] for c in product.calls] == ["list_jobs", "publish_job", "publish_job"]
        assert "do not repeat it" in rt.llm.prompts[6]
        assert await saver.aget_tuple(thread) is None
    finally:
        rt.llm = original


async def test_a_deep_run_that_loses_its_checkpoint_goes_on_as_a_normal_run(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.agentic import deep, runner

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm(
        [
            call("fori__publish_job", {"job_id": "job_fake_1"}, "Publish it"),
            finish("Published, the plain way."),
        ]
    )
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        started = await core.post(
            RUNS, json={"goal": "Publish it and lose the plan", "mode": "deep"}
        )
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert "Conversation so far:" in rt.llm.prompts[0]
        store = runner.checkpoints(stack.prt)
        saver = await store.saver()
        thread = deep.thread(run["id"])
        assert await saver.aget_tuple(thread) is not None
        await store.forget(deep.deep_thread(run["id"]))
        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "Published, the plain way."
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("fori.publish_job", "pending_approval"),
            ("fori.publish_job", "ok"),
        ]
        assert run["steps"][1]["approved_retry"] is True
        assert "Steps so far:" in rt.llm.prompts[1]
        assert [c["tool"] for c in product.calls] == ["publish_job"]
    finally:
        rt.llm = original


async def test_the_native_engine_calls_tools_through_the_gateway_model(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import SecretStr

    from kadr_platform.providers.llm import LlmRouter
    from kadr_platform.settings import LlmModel, LlmProvider

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    gateway = FakeGateway()
    port = free_port()
    server, thread = serve_in_thread(gateway.app(), port)
    provider = LlmProvider(
        name="litellm",
        base_url=f"http://127.0.0.1:{port}/v1",
        models=[LlmModel(id="resana-chat"), LlmModel(id="resana-reasoning")],
        api_key=SecretStr("sk-test-only"),
        external=False,
        tagging=True,
    )
    rt.llm = LlmRouter(rt.http, [provider])
    monkeypatch.setattr(rt.settings, "copilot_engine", "native")
    goal = "Publish the backend job with native tool calls"
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        gateway.replies = [
            calls("fori__list_jobs", {"status": "open"}, "I will look the job up.", "call_a"),
            calls(
                "fori__publish_job",
                {"job_id": "job_fake_1", "why": "Publish the job the person asked for."},
                "",
                "call_b",
            ),
            {"content": "Published job_fake_1 on the careers site."},
        ]
        started = await core.post(RUNS, json={"goal": goal})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("fori.list_jobs", "ok"),
            ("fori.publish_job", "pending_approval"),
        ]
        assert run["steps"][0]["thought"] == "I will look the job up."
        assert run["steps"][0]["arguments"] == {"status": "open"}
        assert run["steps"][1]["thought"] == "Publish the job the person asked for."
        assert run["steps"][1]["arguments"] == {"job_id": "job_fake_1"}
        first = gateway.requests[0]
        assert first["model"] in ("resana-chat", "resana-reasoning")
        assert run["model"] == first["model"]
        assert first["user"] == stack.org
        assert first["metadata"] == {
            "tags": ["product:resana", "feature:copilot", f"org:{stack.org}", "agent:copilot"]
        }
        offered = {tool["function"]["name"] for tool in first["tools"]}
        assert {"fori__list_jobs", "fori__publish_job", "resana__use_skill"} <= offered
        assert all("." not in name for name in offered)
        described = {t["function"]["name"]: t["function"] for t in first["tools"]}
        assert described["fori__publish_job"]["description"].startswith("[outward] ")
        assert described["fori__list_jobs"]["parameters"]["type"] == "object"
        assert "why" in described["fori__publish_job"]["parameters"]["properties"]
        assert [m["role"] for m in first["messages"]] == ["system", "user"]
        assert first["messages"][0]["content"].startswith("You are Resana Copilot")
        assert "is written as two underscores" in first["messages"][0]["content"]
        assert first["messages"][1]["content"] == goal
        second = gateway.requests[1]
        assert [m["role"] for m in second["messages"]] == ["system", "user", "assistant", "tool"]
        assert second["messages"][2]["tool_calls"][0]["function"]["name"] == "fori__list_jobs"
        assert second["messages"][3]["content"].startswith("ok: ")

        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "approve"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "Published job_fake_1 on the careers site."
        assert [s["status"] for s in run["steps"]] == ["ok", "pending_approval", "ok"]
        assert [c["tool"] for c in product.calls] == ["list_jobs", "publish_job"]
        third = gateway.requests[2]
        assert [m["role"] for m in third["messages"]] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
            "tool",
            "assistant",
            "tool",
        ]
        assert third["messages"][5]["content"].startswith(
            "pending_approval, then approved by the person"
        )
        assert "do not repeat it" in third["messages"][7]["content"]
        assert len(gateway.requests) == 3

        step = {"thought": "", "action": "finish", "tool": "", "arguments_json": "", "message": ""}
        gateway.replies = [
            500,
            500,
            {"content": json.dumps({**step, "message": "The structured engine answered."})},
        ]
        started = await core.post(RUNS, json={"goal": "Answer even when tool calling is down"})
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "The structured engine answered."
        assert len(gateway.requests) == 6
        assert "tools" in gateway.requests[3]
        assert gateway.requests[3]["model"] != gateway.requests[4]["model"]
        fallback = gateway.requests[5]
        assert fallback["response_format"]["json_schema"]["name"] == "copilot_step"
        assert "tools" not in fallback
        assert "Steps so far:" in fallback["messages"][1]["content"]
    finally:
        rt.llm = original
        server.should_exit = True
        thread.join(timeout=5)


async def test_a_deep_run_on_the_native_engine_takes_one_step_at_a_time(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import SecretStr

    from kadr_platform.providers.llm import LlmRouter
    from kadr_platform.settings import LlmModel, LlmProvider

    product = platform_env["__product"]
    await _register(stack, platform_env)
    rt = platform_env["__app"].state.rt
    original = rt.llm
    gateway = FakeGateway()
    port = free_port()
    server, thread = serve_in_thread(gateway.app(), port)
    provider = LlmProvider(
        name="litellm",
        base_url=f"http://127.0.0.1:{port}/v1",
        models=[LlmModel(id="resana-chat")],
        api_key=SecretStr("sk-test-only"),
        external=False,
        tagging=True,
    )
    rt.llm = LlmRouter(rt.http, [provider])
    monkeypatch.setattr(rt.settings, "copilot_engine", "native")
    owner = await _core(stack, "negar")
    try:
        product.calls.clear()
        core = await _core(stack, "sara")
        both = calls("fori__list_jobs", {"status": "open"}, "Looking it up.", "call_1")
        both["tool_calls"].append(
            {
                "id": "call_2",
                "type": "function",
                "function": {"name": "fori__create_job", "arguments": json.dumps({"title": "x"})},
            }
        )
        gateway.replies = [
            both,
            calls("fori__publish_job", {"job_id": "job_fake_1"}, "Publishing it.", "call_3"),
            {"content": "I did not publish the job because you said no."},
        ]
        started = await core.post(RUNS, json={"goal": "Publish the job, deeply", "mode": "deep"})
        run = await _wait(core, started.json()["id"], "waiting_approval", "failed")
        assert run["status"] == "waiting_approval", run
        assert [(s["tool"], s["status"]) for s in run["steps"]] == [
            ("fori.list_jobs", "ok"),
            ("fori.publish_job", "pending_approval"),
        ]
        first = gateway.requests[0]
        offered = {tool["function"]["name"] for tool in first["tools"]}
        assert {"write_todos", "read_file", "write_file", "task", "fori__list_jobs"} <= offered
        assert not {"execute", "delete", "resana__delegate"} & offered
        assert first["user"] == stack.org
        assert f"org:{stack.org}" in first["metadata"]["tags"]
        system = json.dumps(first["messages"][0]["content"])
        assert "You are Resana Copilot" in system
        assert "work from a plan" in system
        answered = gateway.requests[1]["messages"]
        assert [m["role"] for m in answered[-2:]] == ["assistant", "tool"]
        assert [c["id"] for c in answered[-2]["tool_calls"]] == ["call_1"]
        assert [c["tool"] for c in product.calls] == ["list_jobs"]

        decided = await core.post(
            f"{RUNS}/{run['id']}/decisions",
            json={"approval_id": run["pending_approval_id"], "decision": "reject"},
        )
        assert decided.status_code == 202, decided.text
        run = await _wait(core, run["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"] == "I did not publish the job because you said no."
        assert run["steps"][1]["decision"] == "rejected"
        assert len(run["steps"]) == 2
        told = gateway.requests[2]["messages"][-1]
        assert told["role"] == "tool"
        assert told["content"].startswith("pending_approval, then rejected by the person")
        assert [c["tool"] for c in product.calls] == ["list_jobs"]

        saved = await owner.put(
            "/platform/v1/copilot/settings",
            json={"autonomy": "ask", "products": [], "max_steps": 1, "instructions": ""},
        )
        assert saved.status_code == 200, saved.text
        gateway.replies = [calls("fori__list_jobs", {}, "One look.", "call_9")]
        started = await core.post(RUNS, json={"goal": "Look once, deeply", "mode": "deep"})
        run = await _wait(core, started.json()["id"], "done", "failed")
        assert run["status"] == "done", run
        assert run["answer"].startswith("I reached this company's step limit")
        assert len(run["steps"]) == 1
        assert len(gateway.requests) == 4
    finally:
        rt.llm = original
        await owner.put(
            "/platform/v1/copilot/settings",
            json={"autonomy": "ask", "products": [], "max_steps": 8, "instructions": ""},
        )
        server.should_exit = True
        thread.join(timeout=5)
