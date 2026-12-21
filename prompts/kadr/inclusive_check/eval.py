from typing import Any

import pytest

from kadr_api.domain import inclusive

PROMPT = "prompts/kadr/inclusive_check"

pytestmark = pytest.mark.anyio


def spans(sentences: list[dict[str, Any]]) -> tuple[str, list[tuple[int, int, bool]]]:
    text = ""
    out = []
    for sentence in sentences:
        if text:
            text += " "
        out.append((len(text), len(text) + len(sentence["text"]), sentence["flag"]))
        text += sentence["text"]
    return text, out


def hits(flag: tuple[int, int], sentences: list[tuple[int, int, bool]]) -> list[int]:
    return [i for i, (start, end, _) in enumerate(sentences) if flag[0] < end and flag[1] > start]


def score(
    flags: list[tuple[int, int]], sentences: list[tuple[int, int, bool]]
) -> tuple[int, int, set[int]]:
    true_flags = 0
    found: set[int] = set()
    for flag in flags:
        touched = hits(flag, sentences)
        if any(sentences[i][2] for i in touched):
            true_flags += 1
        found.update(i for i in touched if sentences[i][2])
    return true_flags, len(flags), found


async def test_inclusive_check_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    shipped_true = shipped_total = ai_true = ai_total = positives = 0
    shipped_found = ai_found = 0
    misses: list[str] = []
    for case in golden(__file__):
        text, sentences = spans(case["sentences"])
        positives += sum(1 for _, _, flag in sentences if flag)
        answer = await runner.run(PROMPT, {"text": text}, case["locale"])
        ai_flags = []
        for item in answer.output.get("flags", []):
            snippet = str(item.get("text") or "").strip()
            start = text.find(snippet) if len(snippet) >= 2 else -1
            if start >= 0:
                ai_flags.append((start, start + len(snippet)))
        rule_flags = [(f.start, f.end) for f in inclusive.check(text)]
        t, n, found = score(ai_flags, sentences)
        ai_true, ai_total, ai_found = ai_true + t, ai_total + n, ai_found + len(found)
        t, n, found = score(rule_flags + ai_flags, sentences)
        shipped_true, shipped_total = shipped_true + t, shipped_total + n
        shipped_found += len(found)
        for i, (start, end, flag) in enumerate(sentences):
            if flag and i not in found:
                misses.append(f"{case['id']}: missed {text[start:end]!r}")
            if not flag and any(i in hits(f, sentences) for f in rule_flags + ai_flags):
                misses.append(f"{case['id']}: wrongly flagged {text[start:end]!r}")
    scoreboard.record(PROMPT, "recall, model alone", ai_found / positives, 0.95)
    scoreboard.record(
        PROMPT, "precision, model alone", ai_true / ai_total if ai_total else 0.0, 0.85
    )
    results = [
        scoreboard.record(
            PROMPT, "recall, rules and model as shipped", shipped_found / positives, 0.95
        ),
        scoreboard.record(
            PROMPT,
            "precision, rules and model as shipped",
            shipped_true / shipped_total if shipped_total else 0.0,
            0.85,
        ),
    ]
    assert all(results), misses
