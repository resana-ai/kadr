import re
from types import SimpleNamespace
from typing import Any

import pytest

from kadr_platform.errors import ProblemError
from kadr_platform.services import mcp_connectors as connectors
from kadr_platform.services import skills, team


def test_built_in_skills_are_complete_and_name_real_looking_tools() -> None:
    slugs = [skill.slug for skill in skills.BUILTIN]
    assert len(slugs) == len(set(slugs)) == 17
    for skill in skills.BUILTIN:
        assert skills.SLUG.match(skill.slug)
        assert skill.name
        assert skill.name_fa
        assert re.search(r"[؀-ۿ]", skill.name_fa)
        assert 40 <= len(skill.description) <= skills.DESCRIPTION_LIMIT
        assert 200 <= len(skill.instructions) <= skills.INSTRUCTIONS_LIMIT
        assert skill.tools
        for tool in skill.tools:
            assert re.match(r"^[a-z]+\.[a-z_]+$", tool), tool
            assert tool in skill.instructions, f"{skill.slug} lists {tool} but never mentions it"


def test_built_in_skills_only_name_kadr_tools_that_kadr_serves() -> None:
    from kadr_api.mcp import TOOL_CLASSES

    for skill in skills.BUILTIN:
        for tool in skill.tools:
            product, _, name = tool.partition(".")
            if product == "kadr":
                assert name in TOOL_CLASSES, f"{skill.slug} names {tool}"
        for name in re.findall(r"\bkadr\.([a-z_]+)\b", skill.instructions):
            assert name in TOOL_CLASSES, f"{skill.slug} mentions kadr.{name}"


def test_every_built_in_skill_belongs_to_a_specialist() -> None:
    owned = {slug for agent in team.BUILTIN for slug in agent.skills}
    assert {skill.slug for skill in skills.BUILTIN} == owned


def test_built_in_agents_start_with_skills_that_exist() -> None:
    known = {skill.slug for skill in skills.BUILTIN}
    slugs = [agent.slug for agent in team.BUILTIN]
    assert len(slugs) == len(set(slugs)) == 7
    for agent in team.BUILTIN:
        assert team.SLUG.match(agent.slug)
        assert set(agent.skills) <= known
        assert re.search(r"[؀-ۿ]", agent.name_fa)
        assert len(agent.instructions) <= team.INSTRUCTIONS_LIMIT
        assert agent.read_only or agent.products


def test_a_skill_shows_its_products_and_speaks_the_persons_language() -> None:
    skill = next(s for s in skills.BUILTIN if s.slug == "open-a-role")
    english = skills.view(skill, "en")
    persian = skills.view(skill, "fa")
    assert english["products"] == ["fori", "kadr", "moaref"]
    assert english["name"] == "Open and publish a role"
    assert persian["name"] == "ساخت و انتشار یک آگهی"
    assert persian["instructions"] == english["instructions"]
    assert english["builtin"] is True


def test_only_the_short_list_is_shown_until_a_skill_is_loaded() -> None:
    first, second = skills.BUILTIN[0], skills.BUILTIN[1]
    brief = skills.brief([first, second])
    assert brief.splitlines() == [
        f"- {first.slug}: {first.description}",
        f"- {second.slug}: {second.description}",
    ]
    assert first.instructions not in brief
    loaded = skills.loaded([first, second], [second.slug, "gone"])
    assert loaded.startswith(f"## {second.name} ({second.slug})")
    assert second.instructions in loaded
    assert first.instructions not in loaded


def test_a_specialist_only_reaches_its_own_tools() -> None:
    recruiter = next(a for a in team.BUILTIN if a.slug == "recruiter")
    assert team.allows(recruiter, "kadr.list_jobs", "kadr", "read")
    assert team.allows(recruiter, "kadr.publish_job", "kadr", "outward")
    assert not team.allows(recruiter, "pazira.start_onboarding", "pazira", "write")
    assert not team.allows(recruiter, "resana.export_data", "resana", "write")
    assert team.allows(recruiter, "resana.use_skill", "resana", "read")
    assert not team.allows(recruiter, "resana.delegate", "resana", "read")


def test_the_analyst_reads_everywhere_and_changes_nothing() -> None:
    analyst = next(a for a in team.BUILTIN if a.slug == "analyst")
    assert team.allows(analyst, "kadr.list_jobs", "kadr", "read")
    assert team.allows(analyst, "fori.get_branch_funnel", "fori", "read")
    assert team.allows(analyst, "resana.export_data", "resana", "write")
    assert not team.allows(analyst, "kadr.create_job", "kadr", "write")
    assert not team.allows(analyst, "kadr.publish_job", "kadr", "outward")
    assert not team.allows(analyst, "resana.delegate", "resana", "read")


def test_a_custom_agent_can_be_pinned_to_named_tools() -> None:
    pinned = team.Agent(
        slug="night-crew",
        name="Night crew",
        name_fa="Night crew",
        description="d",
        description_fa="d",
        instructions="i",
        products=("fori",),
        tools=("fori.list_slots",),
        builtin=False,
    )
    assert team.allows(pinned, "fori.list_slots", "fori", "read")
    assert not team.allows(pinned, "fori.publish_opening", "fori", "outward")
    assert team.roster([pinned]) == "- night-crew: d"


def test_agent_fields_are_validated() -> None:
    assert team._model("default") is None
    assert team._model("resana-fast") == "resana-fast"
    assert team._steps(None) == 8
    assert team._names(["kadr", "kadr", "fori"], "products", team.SCOPE, 12) == ["kadr", "fori"]
    for bad in (
        lambda: team._model("gpt-99"),
        lambda: team._steps(0),
        lambda: team._steps("many"),
        lambda: team._names(["Not A Product"], "products", team.SCOPE, 12),
        lambda: team._names("kadr", "products", team.SCOPE, 12),
        lambda: team._text({"name": "ab"}, "name", 120, 3),
        lambda: skills._tools(["kadr list jobs"]),
        lambda: skills._tools("kadr.list_jobs"),
    ):
        with pytest.raises(ProblemError) as raised:
            bad()
        assert raised.value.status == 422
    assert skills._tools(["kadr.list_jobs", "kadr.list_jobs"]) == ["kadr.list_jobs"]
    assert skills._tools(None) == []


def test_outside_tools_are_cleaned_before_they_reach_the_catalog() -> None:
    read = connectors._tool(
        {
            "name": "lookup_salary",
            "description": "  Median pay\nfor a role  ",
            "inputSchema": {"type": "object", "properties": {"role": {"type": "string"}}},
            "annotations": {"readOnlyHint": True},
        }
    )
    assert read == {
        "name": "lookup_salary",
        "description": "Median pay for a role",
        "inputSchema": {"type": "object", "properties": {"role": {"type": "string"}}},
        "class": "read",
    }
    write = connectors._tool({"name": "postMessage", "description": "x" * 900})
    assert write is not None
    assert write["class"] == "outward"
    assert len(write["description"]) == connectors.DESCRIPTION_LIMIT
    assert write["inputSchema"] == {"type": "object"}
    huge = connectors._tool({"name": "big", "inputSchema": {"type": "object", "x": "y" * 5000}})
    assert huge is not None
    assert huge["inputSchema"] == {"type": "object"}
    assert connectors._tool({"name": "bad name!"}) is None
    assert connectors._tool({"name": "1starts_with_digit"}) is None
    assert connectors._tool("not a tool") is None
    hinted_false = connectors._tool({"name": "t", "annotations": {"readOnlyHint": "yes"}})
    assert hinted_false is not None
    assert hinted_false["class"] == "outward"


def _connector(trust: str) -> Any:
    return SimpleNamespace(trust=trust, tools=[{"name": "a", "class": "read"}, {"name": "b"}])


def test_trust_decides_which_outside_calls_wait_for_a_person() -> None:
    assert connectors.needs_approval(_connector("ask"), "read", "trusted") is True
    assert connectors.needs_approval(_connector("reads"), "read", None) is False
    assert connectors.needs_approval(_connector("reads"), "outward", "trusted") is True
    assert connectors.needs_approval(_connector("trusted"), "outward", None) is True
    assert connectors.needs_approval(_connector("trusted"), "outward", "trusted") is False
    assert connectors.tool_class(_connector("reads"), "a") == "read"
    assert connectors.tool_class(_connector("reads"), "b") == "outward"
    assert connectors.tool_class(_connector("reads"), "missing") is None


def test_answers_are_read_from_json_or_an_event_stream() -> None:
    plain = connectors._decode("application/json", '{"jsonrpc":"2.0","id":1,"result":{"a":1}}')
    assert plain["result"] == {"a": 1}
    stream = (
        "event: message\n"
        'data: {"jsonrpc":"2.0","method":"notifications/progress","params":{}}\n\n'
        "event: message\n"
        'data: {"jsonrpc":"2.0","id":1,"result":{"tools":[]}}\n\n'
    )
    assert connectors._decode("text/event-stream; charset=utf-8", stream)["result"] == {"tools": []}
    for kind, text in (
        ("text/event-stream", "data: not json\n\n"),
        ("application/json", "<html>"),
        ("application/json", "[1, 2]"),
    ):
        with pytest.raises(ProblemError) as raised:
            connectors._decode(kind, text)
        assert raised.value.status == 502


def test_secret_headers_cannot_replace_transport_headers() -> None:
    assert connectors._header("X-Api-Key") == "X-Api-Key"
    assert connectors._header("") is None
    for bad in ("Host", "content-type", "Mcp-Session-Id", "bad header", "x" * 81):
        with pytest.raises(ProblemError):
            connectors._header(bad)
    assert connectors._trust(None) == "reads"
    with pytest.raises(ProblemError):
        connectors._trust("blindly")
    with pytest.raises(ProblemError):
        connectors._name("x")


def test_briefings_drop_raw_ids_and_spell_out_codes() -> None:
    from kadr_platform.services.copilot import plain

    assert (
        plain("Arman Karimi (ID nh_06GVCD30NDT5VA95RQWWFBR6K8) is scheduled, then")
        == "Arman Karimi is scheduled, then"
    )
    assert (
        plain("رفع خطای انتشار در own_channel برای آگهی job_06GVCD30NDT5VA95RQWWFBR6K8 لازم است")
        == "رفع خطای انتشار در own channel برای آگهی لازم است"
    )
    assert plain("Applicants drop at apply_started; 3 moved.") == (
        "Applicants drop at apply started; 3 moved."
    )
    assert plain("Nothing to change here.") == "Nothing to change here."
