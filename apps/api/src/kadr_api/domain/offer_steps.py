from collections.abc import Collection
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_STEPS = 5


class OfferStep(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    approver_ids: list[str] = Field(min_length=1, max_length=20)
    everyone: bool = False
    when: Literal["always", "above_amount", "outside_range"] = "always"
    amount: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check(self) -> OfferStep:
        self.approver_ids = list(dict.fromkeys(self.approver_ids))
        if self.when == "above_amount" and self.amount is None:
            raise ValueError("give the monthly amount above which this step is needed")
        if self.when != "above_amount":
            self.amount = None
        return self


def position(amount: int, low: int | None, high: int | None) -> str | None:
    if low is None and high is None:
        return None
    if low is not None and amount < low:
        return "below"
    if high is not None and amount > high:
        return "above"
    return "inside"


def needed(
    steps: list[OfferStep], amount: int, low: int | None, high: int | None
) -> list[OfferStep]:
    place = position(amount, low, high)
    out = []
    for step in steps:
        if step.when == "above_amount" and amount <= (step.amount or 0):
            continue
        if step.when == "outside_range" and place not in ("below", "above"):
            continue
        out.append(step)
    return out


def parse_steps(raw: Any) -> list[OfferStep]:
    return [OfferStep.model_validate(item) for item in raw or []]


class NoApproverError(ValueError):
    def __init__(self, step: str | None) -> None:
        super().__init__(step or "")
        self.step = step


def resolve(
    step: dict[str, Any], active: Collection[str], defaults: list[str], *, strict: bool = True
) -> dict[str, Any]:
    configured = [str(i) for i in step.get("configured") or step.get("approver_ids") or []]
    present = [i for i in configured if i in active]
    covered = not present
    people = present or [i for i in defaults if i in active]
    if strict and not people:
        raise NoApproverError(step.get("name"))
    return {
        **step,
        "configured": configured,
        "approver_ids": people,
        "left_out": [i for i in configured if i not in active],
        "covered": covered and bool(configured),
    }


def waiting_for(approver_ids: list[str], rule: str, decided: Collection[str]) -> list[str]:
    if rule != "all" and decided:
        return []
    return [i for i in approver_ids if i not in decided]


def stuck(
    approver_ids: list[str], rule: str, decided: Collection[str], active: Collection[str]
) -> bool:
    waiting = waiting_for(approver_ids, rule, decided)
    gone = [i for i in waiting if i not in active]
    return bool(gone) and (rule == "all" or len(gone) == len(waiting))
