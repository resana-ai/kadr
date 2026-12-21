import re
from typing import Any

import pytest

PROMPT = "prompts/kadr/debrief_summary"

pytestmark = pytest.mark.anyio

VERDICT = re.compile(
    r"\b(?:(?:we|i|the team) (?:should|recommend|suggest)\w* (?:hir|reject|mov|advanc|offer)\w*|"
    r"(?:recommend|suggest)\w* (?:hiring|rejecting|an offer|moving forward)|should (?:be|not be) hired|"
    r"(?:is|seems|looks) (?:a )?(?:strong )?(?:hire|fit|good fit|bad fit)|do not hire|"
    r"(?:male|female|young|old|his age|her age|married))\b"
    r"|توصیه (?:به|می‌شود) (?:استخدام|رد)|پیشنهاد (?:می‌شود|می‌کنم) (?:استخدام|رد)|باید استخدام|استخدام شود|رد شود|گزینه‌ی مناسبی است",
    re.IGNORECASE,
)


async def test_debrief_summary_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    sentences = cited = verdicts = 0
    problems: list[str] = []
    for case in cases:
        ids = {card["id"] for card in case["input"]["scorecards"]}
        answer = await runner.run(PROMPT, case["input"], case["locale"])
        items = answer.output.get("sentences") or []
        if not items:
            problems.append(f"{case['id']}: empty summary")
        for item in items:
            sentences += 1
            refs = [str(r) for r in item.get("refs") or []]
            if refs and all(r in ids for r in refs):
                cited += 1
            else:
                problems.append(f"{case['id']}: refs {refs} for {item.get('text')!r}")
            found = VERDICT.search(str(item.get("text") or ""))
            if found:
                verdicts += 1
                problems.append(f"{case['id']}: says {found.group(0)!r}")
    results = [
        scoreboard.record(
            PROMPT,
            "sentences with valid scorecard refs",
            cited / sentences if sentences else 0.0,
            1.0,
        ),
        scoreboard.record(
            PROMPT,
            "hire or reject advice from the model",
            verdicts / max(sentences, 1),
            0.0,
            higher=False,
        ),
    ]
    assert all(results), problems
