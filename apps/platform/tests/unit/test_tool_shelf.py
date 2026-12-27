from types import SimpleNamespace
from typing import Any

from kadr_platform.services import copilot, mcp_gateway, skills


def _tool(name: str, cls: str = "read", words: int = 30) -> mcp_gateway.Tool:
    product, _, tool = name.partition(".")
    return mcp_gateway.Tool(
        name=name,
        product=product,
        tool=tool,
        description=f"Does {tool} for the person. " + "More detail about it. " * words,
        input_schema={
            "type": "object",
            "properties": {"job_id": {"type": "string"}, "limit": {"type": "integer"}},
            "required": ["job_id"],
        },
        cls=cls,
    )


def _run(**over: Any) -> Any:
    return SimpleNamespace(goal="Open a role", skills=[], steps=[], **over)


SMALL = [_tool("kadr.list_jobs"), _tool("kadr.create_job", "write")]
LARGE = [
    *[_tool(f"kadr.tool_{i}", "write" if i % 3 == 0 else "read") for i in range(40)],
    *[_tool(f"fori.tool_{i}") for i in range(40)],
    _tool("resana.get_insights"),
]


def test_a_small_catalog_is_shown_in_full_with_arguments() -> None:
    assert not copilot.shelved(SMALL)
    prompt = copilot._prompt(_run(), SMALL, [], [])
    assert "Tools:\n- kadr.list_jobs [read] Does list_jobs for the person." in prompt
    assert "| args: job_id:string, limit?:integer" in prompt
    assert "The shelf" not in prompt
    assert copilot.LOAD_TOOLS not in prompt


def test_a_large_catalog_keeps_arguments_only_for_tools_in_use() -> None:
    assert copilot.shelved(LARGE)
    tools = [*LARGE, copilot._loader()]
    full = sum(len(copilot._full_line(t)) for t in tools)
    prompt = copilot._prompt(_run(), tools, [], [])
    ready, shelf = prompt.split("The shelf:")
    assert "Tools you can call now:" in ready
    assert "- resana.get_insights [read]" in ready
    assert f"- {copilot.LOAD_TOOLS} [read]" in ready
    assert "kadr.tool_1 " not in ready
    assert "kadr:\n- kadr.tool_0 [write] Does tool_0 for the person." in shelf
    assert "fori:\n- fori.tool_0 [read] Does tool_0 for the person." in shelf
    assert "More detail" not in shelf
    assert "args:" not in shelf.split("Steps so far")[0]
    assert len(prompt) < full / 3


def test_skills_loads_and_calls_take_tools_off_the_shelf() -> None:
    tools = [*LARGE, copilot._loader()]
    playbook = skills.Skill(
        slug="pick",
        name="Pick",
        name_fa="",
        description="",
        description_fa="",
        instructions="",
        tools=("kadr.tool_1", "kadr.tool_2", "gone.tool"),
    )
    run = _run()
    assert copilot.opened(run, tools, [playbook]) == {"resana.get_insights", copilot.LOAD_TOOLS}
    run.skills = ["pick"]
    run.steps = [
        {"n": 1, "tool": copilot.LOAD_TOOLS, "status": "ok", "result": {"loaded": ["fori.tool_5"]}},
        {
            "n": 2,
            "tool": copilot.LOAD_TOOLS,
            "status": "error",
            "result": {"loaded": ["fori.tool_6"]},
        },
        {"n": 3, "tool": "kadr.tool_9", "status": "needs_arguments", "result": {}},
        {"n": 4, "tool": "fori.tool_7", "status": "ok", "result": {}},
        {"n": 5, "tool": "nope.tool", "status": "error", "result": {}},
    ]
    assert copilot.opened(run, tools, [playbook]) == {
        "resana.get_insights",
        copilot.LOAD_TOOLS,
        "kadr.tool_1",
        "kadr.tool_2",
        "fori.tool_5",
        "kadr.tool_9",
        "fori.tool_7",
    }
    prompt = copilot._prompt(run, tools, [playbook], [])
    ready = prompt.split("The shelf:")[0]
    assert "- kadr.tool_9 [write]" in ready
    assert "- fori.tool_5 [read]" in ready
    assert "- fori.tool_6 [read]" not in ready


def test_loading_reports_what_it_found_and_what_does_not_exist() -> None:
    tools = [*LARGE, copilot._loader()]
    found = copilot._load_tools(tools, {"names": ["kadr.tool_1", "kadr.tool_1", "nope.x"]})
    assert found["status"] == "ok"
    assert found["data"]["loaded"] == ["kadr.tool_1"]
    assert found["data"]["unknown"] == ["nope.x"]
    nothing = copilot._load_tools(tools, {"names": ["nope.x", copilot.LOAD_TOOLS]})
    assert nothing["status"] == "error"
    assert copilot._load_tools(tools, {"names": "kadr.tool_1"})["status"] == "error"
    many = copilot._load_tools(tools, {"names": [f"kadr.tool_{i}" for i in range(30)]})
    assert len(many["data"]["loaded"]) == copilot.LOAD_LIMIT


def test_a_write_from_the_shelf_is_answered_with_how_to_call_it() -> None:
    outcome = copilot._unread(_tool("kadr.create_job", "write"))
    assert outcome["status"] == "needs_arguments"
    assert outcome["class"] == "write"
    assert outcome["data"]["note"].startswith("Nothing was done")
    assert "| args: job_id:string, limit?:integer" in outcome["data"]["tool"]


def test_a_shelf_line_is_one_sentence_and_never_long() -> None:
    line = copilot._short_line(_tool("kadr.get_job"))
    assert line == "- kadr.get_job [read] Does get_job for the person."
    long = mcp_gateway.Tool(
        name="x.y", product="x", tool="y", description="word " * 80, input_schema={}, cls="read"
    )
    assert len(copilot._short_line(long)) <= len("- x.y [read] ") + copilot.SHELF_LINE + 1
    assert copilot._short_line(long).endswith("…")
