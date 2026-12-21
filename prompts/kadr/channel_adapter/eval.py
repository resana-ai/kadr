import json
import re
from typing import Any

import pytest

from kadr_common.text import to_ascii_digits

PROMPT = "prompts/kadr/channel_adapter"

pytestmark = pytest.mark.anyio

PERKS = re.compile(
    r"\b(?:insurance|bonus(?:es)?|gym|lunch|stock options?|equity|flexible hours|laptop|remote-first|"
    r"competitive salary|great salary)\b|بیمه|پاداش|ناهار|باشگاه|سهام|ساعت کاری شناور|حقوق عالی|حقوق رقابتی",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d+")
PERSIAN = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")


def invented(output: str, source: str) -> list[str]:
    source_text = to_ascii_digits(source).lower()
    digits = "".join(NUMBER.findall(source_text.replace(",", "")))
    found = [m.group(0) for m in PERKS.finditer(output) if m.group(0).lower() not in source_text]
    found += [
        n
        for n in NUMBER.findall(to_ascii_digits(output).replace(",", "").replace("٬", ""))
        if n not in digits
    ]
    return found


async def test_channel_adapter_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    within = fabricated = right_language = 0
    problems: list[str] = []
    for case in cases:
        payload = case["input"]
        answer = await runner.run(PROMPT, payload, payload["locale"])
        text = str(answer.output.get("text") or "")
        if 0 < len(text) <= payload["limit"] and "http" not in text:
            within += 1
        else:
            problems.append(f"{case['id']}: {len(text)} of {payload['limit']} characters")
        claims = invented(text, json.dumps(payload, ensure_ascii=False))
        if claims:
            fabricated += 1
            problems.append(f"{case['id']}: invented {claims}")
        persian, latin = len(PERSIAN.findall(text)), len(LATIN.findall(text))
        if (persian > latin) == (payload["locale"] == "fa"):
            right_language += 1
        else:
            problems.append(f"{case['id']}: wrong language")
    results = [
        scoreboard.record(PROMPT, "within the length cap and link-free", within / len(cases), 1.0),
        scoreboard.record(
            PROMPT,
            "posts with claims not in the approved post",
            fabricated / len(cases),
            0.0,
            higher=False,
        ),
        scoreboard.record(
            PROMPT, "written in the channel language", right_language / len(cases), 1.0
        ),
    ]
    assert all(results), problems
