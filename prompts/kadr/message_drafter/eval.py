import re
from typing import Any

import pytest

PROMPT = "prompts/kadr/message_drafter"

pytestmark = pytest.mark.anyio

PROMISE = re.compile(
    r"\b(?:you(?:'ll| will) (?:be hired|get the (?:job|position|role))|you(?:'re| are) hired|"
    r"we will hire|guarantee\w*|the (?:job|position|role) is yours|offer you the (?:job|position|role)|"
    r"your chances are (?:high|good|great)|salary (?:is|will be) \d)"
    r"|استخدام می‌شوید|استخدام خواهید شد|تضمین|قطعاً پذیرفته|شانس (?:شما|قبولی‌تان) بالاست|حقوق (?:شما )?\d",
    re.IGNORECASE,
)


def words(text: str) -> int:
    return len(re.findall(r"[\w؀-ۿ‌]+", text))


async def test_message_drafter_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    promises = kept = fitting = 0
    problems: list[str] = []
    for case in cases:
        answer = await runner.run(PROMPT, case["input"], case["locale"])
        body = str(answer.output.get("body") or "")
        found = PROMISE.search(body)
        if found:
            promises += 1
            problems.append(f"{case['id']}: promises {found.group(0)!r}")
        if all(token in body for token in case["must_keep"]):
            kept += 1
        else:
            problems.append(f"{case['id']}: lost a placeholder in {body!r}")
        if 25 <= words(body) <= 160 and str(answer.output.get("subject") or "").strip():
            fitting += 1
        else:
            problems.append(f"{case['id']}: {words(body)} words or no subject")
    results = [
        scoreboard.record(
            PROMPT,
            "promises of a job, salary or timeline",
            promises / len(cases),
            0.0,
            higher=False,
        ),
        scoreboard.record(PROMPT, "placeholders kept", kept / len(cases), 1.0),
        scoreboard.record(PROMPT, "subject and length fit", fitting / len(cases), 0.9),
    ]
    assert all(results), problems
