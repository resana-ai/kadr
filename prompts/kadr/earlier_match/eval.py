from typing import Any

import pytest

PROMPT = "prompts/kadr/earlier_match"

pytestmark = pytest.mark.anyio


async def test_earlier_match_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    asked = right = invented = 0
    problems: list[str] = []
    for case in golden(__file__):
        out = (await runner.run(PROMPT, case["input"], case["locale"])).output
        lines = {m.get("ref"): m.get("line") for m in out.get("matches") or []}
        for ref, expected in case["expect"].items():
            asked += 1
            got = lines.get(ref)
            right += got == expected
            invented += expected is None and got is not None
            if got != expected:
                problems.append(f"{case['id']} {ref}: {got}")
    results = [
        scoreboard.record(PROMPT, "criteria with the right line", right / asked, 0.8),
        scoreboard.record(
            PROMPT, "lines for criteria nobody met", invented / asked, 0.0, higher=False
        ),
    ]
    assert all(results), problems
