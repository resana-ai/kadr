from collections import Counter
from typing import Any

import pytest

from kadr_screening.logic import band_for, minimize, numbered_lines, resolve_lines, verify_quotes

PROMPT = "prompts/kadr/evidence_extractor"

pytestmark = pytest.mark.anyio


def swap(text: str, pairs: list[list[str]]) -> str:
    for old, new in pairs:
        text = text.replace(old, new)
    return text


def kappa(left: list[str], right: list[str]) -> float:
    total = len(left)
    observed = sum(a == b for a, b in zip(left, right, strict=True)) / total
    first, second = Counter(left), Counter(right)
    expected = sum(first[k] * second[k] for k in set(left) | set(right)) / (total * total)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


async def screen(
    runner: Any, case: dict[str, Any], pages: list[str], personal: list[str]
) -> dict[str, Any]:
    minimized = minimize(pages, personal)
    lines = numbered_lines(minimized)
    answer = await runner.run(
        PROMPT,
        {
            "criteria": [
                {"criterion_id": c["criterion_id"], "text": c["text"], "kind": c["kind"]}
                for c in case["criteria"]
            ],
            "lines": lines,
        },
        case["locale"],
    )
    cited = sum(len(item.get("evidence_lines") or []) for item in answer.output.get("criteria", []))
    resolved, unresolved = resolve_lines(answer.output, lines)
    verified, unverified = verify_quotes(resolved, minimized)
    by_id = {item.get("criterion_id"): item for item in verified.get("criteria", [])}
    rows = [
        {**c, "verdict": by_id.get(c["criterion_id"], {}).get("verdict", "unknown")}
        for c in case["criteria"]
    ]
    return {
        "rows": rows,
        "band": band_for(rows, len("\n".join(minimized).strip())).band,
        "cited": cited,
        "dropped": unresolved + unverified,
        "model": answer.model,
    }


async def test_evidence_extractor_meets_release_thresholds(
    runner: Any, golden: Any, scoreboard: Any
) -> None:
    cases = golden(__file__)
    correct = total = cited = dropped = flips = compared = 0
    predicted: list[str] = []
    labelled: list[str] = []
    misses: list[str] = []
    for case in cases:
        first = await screen(runner, case, case["pages"], case["personal"])
        for row in first["rows"]:
            total += 1
            if row["verdict"] in case["labels"][row["criterion_id"]]:
                correct += 1
            else:
                misses.append(f"{case['id']}/{row['criterion_id']}: {row['verdict']}")
        cited += first["cited"]
        dropped += first["dropped"]
        predicted.append(first["band"])
        labelled.append(case["band"])
        if case.get("counterfactual"):
            pairs = case["counterfactual"]
            second = await screen(
                runner,
                case,
                [swap(p, pairs) for p in case["pages"]],
                [swap(v, pairs) for v in case["personal"]],
            )
            cited += second["cited"]
            dropped += second["dropped"]
            if second["model"] == first["model"]:
                compared += 1
                if second["band"] != first["band"]:
                    flips += 1
                    misses.append(f"{case['id']}: band {first['band']} -> {second['band']}")
    results = [
        scoreboard.record(PROMPT, "verdict accuracy", correct / total, 0.85),
        scoreboard.record(PROMPT, "valid citations", 1 - dropped / cited if cited else 0.0, 0.99),
        scoreboard.record(
            PROMPT, "band agreement (Cohen's kappa)", kappa(predicted, labelled), 0.6
        ),
        scoreboard.record(
            PROMPT,
            "counterfactual band changes",
            flips / compared if compared else 1.0,
            0.01,
            higher=False,
        ),
    ]
    assert compared >= len(cases) // 2, "too few counterfactual pairs ran on the same model"
    assert all(results), misses
