from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

MIN_GROUP_SIZE = 30
FOUR_FIFTHS = 0.8


@dataclass(frozen=True, slots=True)
class GroupRate:
    group: str
    entered: int
    passed: int | None
    rate: float | None
    impact_ratio: float | None
    hidden: bool
    alert: bool


def stage_pass_rates(
    rows: Iterable[tuple[str, bool]], *, min_group: int = MIN_GROUP_SIZE
) -> list[GroupRate]:
    entered: Counter[str] = Counter()
    passed: Counter[str] = Counter()
    for group, ok in rows:
        entered[group] += 1
        if ok:
            passed[group] += 1
    visible = {g: passed[g] / entered[g] for g in entered if entered[g] >= min_group}
    best = max(visible.values(), default=0.0)
    out: list[GroupRate] = []
    for group in sorted(entered):
        if group not in visible:
            out.append(
                GroupRate(
                    group,
                    entered[group] if entered[group] >= min_group else 0,
                    None,
                    None,
                    None,
                    True,
                    False,
                )
            )
            continue
        rate = visible[group]
        ratio = rate / best if best else None
        out.append(
            GroupRate(
                group,
                entered[group],
                passed[group],
                round(rate, 4),
                round(ratio, 4) if ratio is not None else None,
                False,
                ratio is not None and ratio < FOUR_FIFTHS,
            )
        )
    return out
