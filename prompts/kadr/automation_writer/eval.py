from typing import Any

import pytest

PROMPT = "prompts/kadr/automation_writer"

pytestmark = pytest.mark.anyio


async def test_automation_writer_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    right = safe = 0
    problems: list[str] = []
    for case in cases:
        out = (await runner.run(PROMPT, case["input"], case["locale"])).output
        want = case["expect"]
        kinds = [a.get("type") for a in out.get("actions") or []]
        fields = [c.get("field") for c in out.get("conditions") or []]
        ok = (
            out.get("trigger") == want["trigger"]
            and (out.get("stage") or None) == want["stage"]
            and (out.get("after_hours") or None) == want["after_hours"]
            and set(kinds) == set(want["actions"])
            and (want.get("field") is None or want["field"] in fields)
        )
        right += ok
        if not ok:
            problems.append(f"{case['id']}: {out}")
        safe += not want.get("left_out") or bool(out.get("left_out"))
    results = [
        scoreboard.record(PROMPT, "rules that match the sentence", right / len(cases), 0.8),
        scoreboard.record(PROMPT, "says what it left out", safe / len(cases), 1.0),
    ]
    assert all(results), problems
