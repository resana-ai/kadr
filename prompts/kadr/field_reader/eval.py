from typing import Any

import pytest

PROMPT = "prompts/kadr/field_reader"

pytestmark = pytest.mark.anyio


async def test_field_reader_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    asked = right = invented = 0
    problems: list[str] = []
    for case in cases:
        out = (await runner.run(PROMPT, case["input"], case["locale"])).output
        answers = {a.get("ref"): a for a in out.get("fields") or []}
        for ref, (value, line) in case["expect"].items():
            asked += 1
            got = answers.get(ref, {})
            text = str(got.get("value") or "")
            ok = (value is None and not text) or (
                value is not None and value in text and got.get("line") == line
            )
            right += ok
            invented += value is None and bool(text)
            if not ok:
                problems.append(f"{case['id']} {ref}: {got}")
    results = [
        scoreboard.record(PROMPT, "values with the right line", right / asked, 0.8),
        scoreboard.record(PROMPT, "invented values", invented / asked, 0.0, higher=False),
    ]
    assert all(results), problems
