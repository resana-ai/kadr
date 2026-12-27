from types import SimpleNamespace
from typing import Any

import pytest

from kadr_platform.agentic import assist
from kadr_platform.services import assist as service
from kadr_platform.services.ai import Masker

pytestmark = pytest.mark.anyio

CONTEXT: dict[str, Any] = {
    "open_roles": 4,
    "acceptance_rate": 0.42,
    "budget": "1,200,000",
    "rows": [{"name": "Backend"}, {"name": "Design"}, {"name": "Sales"}],
    "note": "Call 09121234567 before 2026-11-30",
}


class Fake:
    configured = True

    def __init__(self, *outputs: dict[str, Any]) -> None:
        self.outputs = list(outputs)
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> Any:
        self.requests.append(request)
        return SimpleNamespace(output=self.outputs.pop(0), model="fake", provider="unit")


def desk(
    llm: Any, *, blocked: str | None = None, mask: bool = True, budget: float = 5.0
) -> assist.Desk:
    return assist.Desk(
        llm=llm,
        masker=Masker.new(),
        mask=mask,
        blocked=blocked,
        budget=budget,
        tags=("unit",),
        end_user="org",
    )


def request(task: str = "summarize", **fields: Any) -> dict[str, Any]:
    return {"product": "kadr", "surface": "pipeline", "task": task, "context": CONTEXT, **fields}


def test_numbers_are_compared_by_value_not_by_spelling() -> None:
    assert assist.numbers_in("1,200 and 12.50 and 06") == {"1200", "12.5", "6"}
    assert assist.numbers_in("۳۷ نامزد، ۱٬۲۰۰ تومان و ۴٫۵ امتیاز") == {"37", "1200", "4.5"}
    assert assist.numbers_in("version 1.2.3") == {"1.2.3"}
    assert assist.numbers_in("no digits here") == set()


def test_only_numbers_the_page_shows_are_allowed() -> None:
    allowed = assist.grounds(CONTEXT, "Roles", None)
    assert {"4", "0.42", "1200000", "9121234567", "2026", "11", "30"} <= allowed
    assert "3" in allowed
    assert "42" in allowed
    assert assist.supported("4 roles, 42% accepted, 3 teams, 1,200,000 budget", allowed)
    assert not assist.supported("5 roles", allowed)
    assert not assist.supported("accepted 43%", allowed)


def test_an_answer_is_cut_to_the_shape_the_page_expects() -> None:
    raw = {
        "headline": "  A   headline " + "h" * 400,
        "points": [{"text": "p" * 500, "tone": "good"}] * 9 + ["not a point", {"text": ""}],
        "label": "healthy",
        "confidence": "high",
        "rationale": "because",
        "actions": [{"label": "l" * 100, "prompt": "p" * 500}] * 5 + [{"label": "", "prompt": "x"}],
        "draft": "d" * 5000,
    }
    body, problems = assist.shape_assist(request("draft"), raw)
    assert problems == []
    assert body["headline"].startswith("A headline h")
    assert len(body["headline"]) == 160
    assert [len(p["text"]) for p in body["points"]] == [240] * 5
    assert body["label"] is None
    assert [(len(a["label"]), len(a["prompt"])) for a in body["actions"]] == [(60, 300)] * 3
    assert len(body["draft"]) == 4000
    summary, _ = assist.shape_assist(request(), raw)
    assert summary["draft"] is None


def test_a_label_must_be_one_of_the_given_ones() -> None:
    labels = [{"value": "healthy", "description": ""}, {"value": "at_risk", "description": ""}]
    raw = {"headline": "Fine.", "label": "healthy", "confidence": -3, "rationale": "4 roles."}
    body, problems = assist.shape_assist(request("classify", labels=labels), raw)
    assert problems == []
    assert body["label"] == {"value": "healthy", "confidence": 0.0, "rationale": "4 roles."}
    invented = {**raw, "rationale": "17 roles are open."}
    body, _ = assist.shape_assist(request("classify", labels=labels), invented)
    assert body["label"]["rationale"] == ""
    body, _ = assist.shape_assist(request("classify", labels=labels), {**raw, "label": "Healthy"})
    assert body["label"] is None


def test_what_cannot_be_checked_is_named_as_a_problem() -> None:
    _, empty = assist.shape_assist(request(), {"headline": " "})
    assert empty == ["the headline is empty"]
    _, invented = assist.shape_assist(request(), {"headline": "9 roles are open."})
    assert invented == ["the headline cites a number that is not in what the page shows"]
    points = {"headline": "Roles.", "points": [{"text": "77 applied", "tone": "good"}]}
    _, dropped = assist.shape_assist(request(), points)
    assert dropped == ["every point cited a number that is not in what the page shows"]
    _, undrafted = assist.shape_assist(request("draft"), {"headline": "A note"})
    assert undrafted == ["the draft is empty"]
    _, made_up = assist.shape_assist(request("draft"), {"headline": "A note", "draft": "On 15 May"})
    assert made_up == ["the draft cites a number that is not in what the page shows"]


def test_the_rules_answer_reads_only_simple_top_level_fields() -> None:
    body = assist.rules_assist(
        request(title=None, surface="new-hire.checklist", context={**CONTEXT, "long": "x" * 81})
    )
    assert body == {
        "task": "summarize",
        "headline": "New hire checklist",
        "points": [
            {"text": "Open roles: 4", "tone": "neutral"},
            {"text": "Acceptance rate: 0.42", "tone": "neutral"},
            {"text": "Budget: 1,200,000", "tone": "neutral"},
            {"text": "Note: Call 09121234567 before 2026-11-30", "tone": "neutral"},
        ],
        "label": None,
        "actions": [],
        "draft": None,
    }
    many = assist.rules_assist(request(context={f"field_{n}": n for n in range(9)}))
    assert len(many["points"]) == 5
    assert assist.rules_assist(request(context={"page_text": "y" * 500}))["points"] == []


def test_a_batch_comes_back_whole_and_in_order() -> None:
    labels = [{"value": "yes", "description": ""}, {"value": "no", "description": ""}]
    asked = {
        "labels": labels,
        "items": [{"id": "a", "text": "first 1"}, {"id": "b", "text": "second"}],
    }
    raw = {
        "items": [
            {"n": 2, "label": "no", "confidence": 0.4, "rationale": "second"},
            {"n": 2, "label": "yes", "confidence": 1, "rationale": "again"},
            {"n": "1", "label": "yes", "confidence": 1, "rationale": "a string n"},
        ]
    }
    body, problems, usable = assist.shape_classify(asked, raw)
    assert body["items"] == [
        {"id": "a", "label": None, "confidence": 0.0, "rationale": ""},
        {"id": "b", "label": "no", "confidence": 0.4, "rationale": "second"},
    ]
    assert problems == ["1 of the 2 items are missing; return every n exactly once"]
    assert usable is True
    _, _, nothing = assist.shape_classify(asked, {"items": "none"})
    assert nothing is False
    assert assist.rules_classify(asked)["items"][1] == {
        "id": "b",
        "label": None,
        "confidence": 0.0,
        "rationale": "",
    }


def test_the_request_is_fingerprinted_without_its_refresh_flag() -> None:
    one = service.fingerprint("assist", {"b": 1, "a": {"y": 2, "x": 1}, "refresh": False})
    two = service.fingerprint("assist", {"a": {"x": 1, "y": 2}, "b": 1, "refresh": True})
    assert one == two
    assert one != service.fingerprint("classify", {"a": {"x": 1, "y": 2}, "b": 1})
    assert one != service.fingerprint("assist", {"a": {"x": 1, "y": 3}, "b": 1})
    assert len(one) == 64


def test_the_graph_has_four_steps() -> None:
    drawn = assist.compiled().get_graph()
    assert set(drawn.nodes) == {"__start__", "prepare", "generate", "verify", "fallback", "__end__"}
    edges = {(edge.source, edge.target) for edge in drawn.edges}
    assert {
        ("__start__", "prepare"),
        ("prepare", "generate"),
        ("prepare", "fallback"),
        ("generate", "verify"),
        ("generate", "fallback"),
        ("verify", "generate"),
        ("verify", "fallback"),
        ("verify", "__end__"),
        ("fallback", "__end__"),
    } == edges


async def test_the_graph_asks_once_and_checks_the_answer() -> None:
    llm = Fake(
        {"headline": "4 roles are open.", "points": [{"text": "42% accept", "tone": "good"}]}
    )
    work = desk(llm)
    state = await assist.answer(assist.ASSIST, request(), work)
    assert state["source"] == "model"
    assert state["body"]["points"] == [{"text": "42% accept", "tone": "good"}]
    assert len(llm.requests) == 1
    assert "[PHONE_1]" in llm.requests[0].user
    assert work.failure is None
    assert len(work.masker.mapping) == 1


async def test_the_graph_asks_again_once_then_falls_back() -> None:
    llm = Fake({"headline": ""}, {"headline": "Roles are open."})
    state = await assist.answer(assist.ASSIST, request(), desk(llm))
    assert (state["source"], state["body"]["headline"]) == ("model", "Roles are open.")
    assert "could not be used: the headline is empty" in llm.requests[1].user
    twice = Fake({"headline": ""}, {"headline": "88 roles."}, {"headline": "never asked"})
    work = desk(twice)
    state = await assist.answer(assist.ASSIST, request(title="Roles"), work)
    assert (state["source"], state["body"]["headline"]) == ("rules", "Roles")
    assert len(twice.requests) == 2
    assert work.failure == "number_check"
    empty = desk(Fake({"headline": ""}, {"headline": " "}))
    await assist.answer(assist.ASSIST, request(), empty)
    assert empty.failure == "invalid"


async def test_the_graph_does_not_ask_when_it_may_not() -> None:
    llm = Fake({"headline": "unused"})
    work = desk(llm, blocked="budget")
    state = await assist.answer(assist.ASSIST, request(title="Roles"), work)
    assert state["source"] == "rules"
    assert llm.requests == []
    assert work.failure is None
    assert work.reason == "budget"
    plain = Fake({"headline": "Fine."})
    await assist.answer(assist.ASSIST, request(), desk(plain, mask=False))
    assert "09121234567" in plain.requests[0].user


async def test_an_answer_that_breaks_the_graph_still_becomes_a_rules_answer() -> None:
    class Odd:
        async def complete(self, request: Any) -> Any:
            raise RuntimeError("boom")

    work = desk(Odd())
    state = await assist.answer(assist.CLASSIFY, {"items": [{"id": "a", "text": "t"}]}, work)
    assert state == {
        "body": {"items": [{"id": "a", "label": None, "confidence": 0.0, "rationale": ""}]},
        "source": "rules",
    }
    assert work.failure == "error"


def test_a_point_does_not_repeat_its_tone_in_words() -> None:
    raw = {
        "headline": "Roles.",
        "points": [
            {"text": "Risk: 4 roles are open.", "tone": "risk"},
            {"text": "good - 42% accept", "tone": "good"},
            {"text": "Warning: budget is 1,200,000", "tone": "warn"},
            {"text": "Good candidates are waiting.", "tone": "neutral"},
            {"text": "Riskier than before.", "tone": "risk"},
        ],
    }
    body, problems = assist.shape_assist(request(), raw)
    assert problems == []
    assert [p["text"] for p in body["points"]] == [
        "4 roles are open.",
        "42% accept",
        "budget is 1,200,000",
        "Good candidates are waiting.",
        "Riskier than before.",
    ]
    system, _ = assist.compose(assist.ASSIST, request())
    assert "never begin a point's text with the tone word" in system


class Lines:
    def __init__(self) -> None:
        self.seen: list[dict[str, Any]] = []

    def info(self, event: str, **fields: Any) -> None:
        self.seen.append({"event": event, **fields})

    def exception(self, event: str, **fields: Any) -> None:
        self.seen.append({"event": event, **fields})


async def test_a_rules_answer_is_logged_with_its_reason_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    class Slow:
        async def complete(self, request: Any) -> Any:
            await asyncio.sleep(2)

    lines = Lines()
    monkeypatch.setattr(assist, "log", lines)
    asked = request(title="Secret title", instruction="secret instruction")
    sorting = {"product": "fori", "surface": "inbox", "items": [{"id": "a", "text": "secret"}]}
    await assist.answer(assist.ASSIST, asked, desk(Fake({"headline": "Fine."})))
    await assist.answer(assist.ASSIST, asked, desk(Slow(), budget=0.05))
    await assist.answer(assist.ASSIST, asked, desk(Fake(), blocked="off"))
    await assist.answer(assist.ASSIST, asked, desk(Fake({"headline": "9."}, {"headline": "8."})))
    await assist.answer(assist.CLASSIFY, sorting, desk(Slow(), budget=0.05))
    assert [(line["kind"], line["reason"], line["model_calls"]) for line in lines.seen] == [
        ("assist", "timeout", 0),
        ("assist", "off", 0),
        ("assist", "number_check", 2),
        ("classify", "timeout", 0),
    ]
    assert lines.seen[0] == {
        "event": "ai.assist_fallback",
        "kind": "assist",
        "product": "kadr",
        "surface": "pipeline",
        "task": "summarize",
        "reason": "timeout",
        "model_calls": 0,
    }
    assert lines.seen[3]["task"] == "classify"
    assert "ecret" not in str(lines.seen)
