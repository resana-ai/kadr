import pytest
from pydantic import ValidationError

from kadr_api.domain.offer_steps import (
    NoApproverError,
    OfferStep,
    needed,
    parse_steps,
    position,
    resolve,
    stuck,
    waiting_for,
)

STEPS = parse_steps(
    [
        {"name": "Hiring manager", "approver_ids": ["ali"]},
        {"name": "Finance", "approver_ids": ["nima"], "when": "outside_range"},
        {"name": "Board", "approver_ids": ["negar"], "when": "above_amount", "amount": 2000},
    ]
)
FINANCE = {"name": "Finance", "rule": "any", "configured": ["nima", "sima"]}


@pytest.mark.parametrize(
    ("amount", "names"),
    [
        (800, ["Hiring manager"]),
        (1200, ["Hiring manager", "Finance"]),
        (500, ["Hiring manager", "Finance"]),
        (2500, ["Hiring manager", "Finance", "Board"]),
    ],
)
def test_an_offer_gets_the_steps_its_amount_calls_for(amount: int, names: list[str]) -> None:
    assert [s.name for s in needed(STEPS, amount, 600, 1000)] == names


def test_a_job_without_a_range_never_counts_as_outside_it() -> None:
    assert position(10, None, None) is None
    assert [s.name for s in needed(STEPS, 1500, None, None)] == ["Hiring manager"]


def test_an_amount_step_needs_its_amount() -> None:
    with pytest.raises(ValidationError):
        OfferStep(name="Finance", approver_ids=["a"], when="above_amount")


def test_a_step_keeps_its_active_people_and_names_who_was_left_out() -> None:
    step = resolve({**FINANCE, "rule": "all"}, {"sima", "negar"}, ["negar"])
    assert step["approver_ids"] == ["sima"]
    assert step["left_out"] == ["nima"]
    assert step["rule"] == "all"
    assert step["covered"] is False
    assert step["configured"] == ["nima", "sima"]


def test_a_step_without_active_people_goes_to_the_default_approvers() -> None:
    step = resolve(FINANCE, {"negar", "ali"}, ["negar"])
    assert step["approver_ids"] == ["negar"]
    assert step["left_out"] == ["nima", "sima"]
    assert step["covered"] is True


@pytest.mark.parametrize("defaults", [[], ["gone"]])
def test_a_step_nobody_can_approve_is_refused_by_name(defaults: list[str]) -> None:
    with pytest.raises(NoApproverError) as caught:
        resolve(FINANCE, {"ali"}, defaults)
    assert caught.value.step == "Finance"


def test_a_resolved_step_is_resolved_again_from_the_people_who_were_chosen() -> None:
    first = resolve(FINANCE, {"negar"}, ["negar"])
    assert resolve(first, {"negar", "nima"}, ["negar"])["approver_ids"] == ["nima"]


def test_a_step_is_stuck_only_when_it_waits_for_someone_who_left() -> None:
    assert waiting_for(["a", "b"], "all", {"a"}) == ["b"]
    assert stuck(["a", "b"], "all", {"a"}, {"a"})
    assert not stuck(["a", "b"], "all", {"b"}, {"a"})
    assert not stuck(["a", "b"], "any", set(), {"a"})
    assert stuck(["a", "b"], "any", set(), {"c"})
