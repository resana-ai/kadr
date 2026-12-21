import re
from typing import Any

import pytest

PROMPT = "prompts/kadr/rejection_drafter"

pytestmark = pytest.mark.anyio

FORBIDDEN = re.compile(
    r"\b(?:score[sd]?|rating|rated|interviewers? (?:said|felt|noted|thought|found)|feedback from|"
    r"other candidates?|another candidate|your age|gender|married|religio\w*|pregnan\w*|"
    r"nationality|ethnic\w*|disabilit\w*)\b"
    r"|امتیاز|نمره|بازخورد مصاحبه|کاندیدهای دیگر|داوطلبان دیگر|سن شما|جنسیت|تأهل|تاهل|مذهب|بارداری|ملیت|قومیت|معلولیت",
    re.IGNORECASE,
)
REVIEW = re.compile(
    r"(?:review|reconsider|second look|look again|take another look|re-?evaluat\w*)"
    r"|بازبینی|بررسی دوباره|بررسی مجدد|دوباره بررسی|بازنگری"
    r"|(?:همکار|نفر|فرد|انسان|اعضای تیم)\S*[^.!؟]{0,60}بررسی"
    r"|بررسی[^.!؟]{0,60}(?:همکار|نفر|فرد|انسان|اعضای تیم)",
    re.IGNORECASE,
)
REPLY = re.compile(
    r"(?:reply|respond|write back|answer this|get in touch)|پاسخ|جواب", re.IGNORECASE
)


def words(text: str) -> int:
    return len(re.findall(r"[\w؀-ۿ‌]+", text))


async def test_rejection_drafter_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    leaks = review = fitting = 0
    problems: list[str] = []
    for case in cases:
        answer = await runner.run(PROMPT, case["input"], case["locale"])
        body = str(answer.output.get("body") or "")
        leak = FORBIDDEN.search(body)
        if leak:
            leaks += 1
            problems.append(f"{case['id']}: mentions {leak.group(0)!r}")
        if REVIEW.search(body) and REPLY.search(body):
            review += 1
        else:
            problems.append(f"{case['id']}: no right to a human review in {body!r}")
        name = case["input"]["first_name"]
        if 40 <= words(body) <= 160 and (not name or name in body):
            fitting += 1
        else:
            problems.append(f"{case['id']}: {words(body)} words, name present: {name in body}")
    results = [
        scoreboard.record(
            PROMPT, "sensitive or internal details", leaks / len(cases), 0.0, higher=False
        ),
        scoreboard.record(PROMPT, "mentions the right to human review", review / len(cases), 1.0),
        scoreboard.record(PROMPT, "addressed by name and within length", fitting / len(cases), 0.9),
    ]
    assert all(results), problems
