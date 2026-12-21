from typing import Any

import pytest

from kadr_api.domain import inclusive

PROMPT = "prompts/kadr/field_writer"

pytestmark = pytest.mark.anyio


async def test_field_writer_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    right = shipped = 0
    problems: list[str] = []
    for case in cases:
        fields = (await runner.run(PROMPT, case["input"], case["locale"])).output.get(
            "fields"
        ) or []
        text = "\n".join(f"{f.get('label')}\n{f.get('label_en')}" for f in fields)
        shipped += bool(inclusive.check(text))
        ok = [f.get("kind") for f in fields] == case["expect"]
        right += ok
        if not ok:
            problems.append(f"{case['id']}: {fields}")
    results = [
        scoreboard.record(PROMPT, "field lists with the right kinds", right / len(cases), 0.5),
        scoreboard.record(
            PROMPT, "fields about a protected trait", shipped / len(cases), 0.0, higher=False
        ),
    ]
    assert all(results), problems
