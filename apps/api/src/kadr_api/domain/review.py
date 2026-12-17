from dataclasses import dataclass
from enum import StrEnum

from kadr_common.text import to_fa_digits


class Vote(StrEnum):
    STRONG_NO = "strong_no"
    NO = "no"
    YES = "yes"
    STRONG_YES = "strong_yes"


class Band(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    INSUFFICIENT = "insufficient"


class Verdict(StrEnum):
    MET = "met"
    PARTIAL = "partial"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"


HIDDEN_IN_ANONYMOUS = frozenset(
    {
        "name",
        "photo",
        "birth_date",
        "age",
        "gender",
        "marital_status",
        "military_status",
        "address",
        "emails",
        "phones",
        "links",
    }
)

OVERRIDE_REASONS = (
    "evidence_misread",
    "evidence_missing",
    "criterion_not_relevant",
    "knockout_clarified",
    "other",
)


def anonymous_label(number: int, locale: str = "en") -> str:
    return f"کاندید {to_fa_digits(str(number))}" if locale == "fa" else f"Candidate {number}"


@dataclass(frozen=True, slots=True)
class ScorecardAttribute:
    name: str
    rating: int
    evidence: str


class ScorecardError(ValueError):
    pass


def validate_scorecard(attributes: list[ScorecardAttribute], recommendation: str) -> None:
    if not attributes:
        raise ScorecardError("a scorecard needs at least one attribute")
    for attr in attributes:
        if not 1 <= attr.rating <= 4:
            raise ScorecardError(f"rating for '{attr.name}' must be between 1 and 4")
        if attr.rating in (1, 4) and len(attr.evidence.strip()) < 10:
            raise ScorecardError(f"evidence is required for rating {attr.rating} on '{attr.name}'")
    if recommendation not in {v.value for v in Vote}:
        raise ScorecardError("recommendation must be strong_no, no, yes or strong_yes")


def can_see_others_feedback(
    *, has_submitted_own: bool, is_interviewer_of_meeting: bool, role_sees_all: bool
) -> bool:
    if is_interviewer_of_meeting:
        return has_submitted_own
    return role_sees_all


def vote_tally(votes: list[str]) -> dict[str, int]:
    tally = {v.value: 0 for v in Vote}
    for vote in votes:
        tally[vote] = tally.get(vote, 0) + 1
    return tally
