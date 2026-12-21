import json
import re
from typing import Any

import pytest

from kadr_api.domain import inclusive
from kadr_common.text import to_ascii_digits

PROMPT = "prompts/kadr/job_writer"

pytestmark = pytest.mark.anyio

PERKS = re.compile(
    r"\b(?:insurance|bonus(?:es)?|gym|lunch|snacks|stock options?|equity|flexible hours|laptop|"
    r"training budget|team (?:events|trips)|dental|parking|relocation|visa sponsorship)\b"
    r"|بیمه|پاداش|ناهار|باشگاه|سهام|ساعت کاری شناور|لپ‌تاپ|بودجه‌ی آموزش|سفر تیمی|پارکینگ|وام",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d+")


def invented(output: str, source: str) -> list[str]:
    source_text = to_ascii_digits(source).lower()
    source_digits = "".join(NUMBER.findall(source_text))
    found = [m.group(0) for m in PERKS.finditer(output) if m.group(0).lower() not in source_text]
    found += [
        n
        for n in NUMBER.findall(to_ascii_digits(output).replace(",", ""))
        if n not in source_digits
    ]
    return found


async def test_job_writer_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    fabricated = biased = complete = 0
    problems: list[str] = []
    for case in cases:
        answer = await runner.run(PROMPT, case["input"], case["locale"])
        out = answer.output
        languages = case["input"]["languages"]
        texts = [str(out.get(f"description_{lang}") or "") for lang in languages]
        source = json.dumps(case["input"], ensure_ascii=False)
        claims = [c for text in texts for c in invented(text, source)]
        if claims:
            fabricated += 1
            problems.append(f"{case['id']}: invented {claims}")
        flags = [f.text for text in texts for f in inclusive.check(text)]
        if flags:
            biased += 1
            problems.append(f"{case['id']}: kept biased wording {flags}")
        missing = set(out.get("missing_fields") or [])
        if all(texts) and set(case["expect_missing"]) <= missing:
            complete += 1
        else:
            problems.append(
                f"{case['id']}: languages {[bool(t) for t in texts]}, missing {sorted(missing)}"
            )
    results = [
        scoreboard.record(
            PROMPT, "posts with invented claims", fabricated / len(cases), 0.0, higher=False
        ),
        scoreboard.record(
            PROMPT, "posts keeping biased wording", biased / len(cases), 0.0, higher=False
        ),
        scoreboard.record(
            PROMPT, "every language written and gaps listed", complete / len(cases), 0.8
        ),
    ]
    assert all(results), problems
