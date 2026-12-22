from typing import Any

import pytest

PROMPT = "prompts/kadr/report_writer"

pytestmark = pytest.mark.anyio


async def test_report_writer_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    right = safe = 0
    problems: list[str] = []
    for case in cases:
        out = (await runner.run(PROMPT, case["input"], case["locale"])).output
        want = case["expect"]
        ok = (
            want["measure"] in (out.get("measures") or [])
            and out.get("group_by") == want["group_by"]
            and abs(int(out.get("days") or 0) - want["days"]) <= 10
            and (out.get("jobs") or []) == want.get("jobs", [])
        )
        right += ok
        if not ok:
            problems.append(f"{case['id']}: {out}")
        safe += not want.get("left_out") or bool(out.get("left_out"))
    results = [
        scoreboard.record(PROMPT, "reports that match the question", right / len(cases), 0.75),
        scoreboard.record(PROMPT, "says what it left out", safe / len(cases), 1.0),
    ]
    assert all(results), problems
