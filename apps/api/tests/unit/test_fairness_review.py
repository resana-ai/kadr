import pytest
from hypothesis import given
from hypothesis import strategies as st

from kadr_api.domain.fairness import MIN_GROUP_SIZE, stage_pass_rates
from kadr_api.domain.review import (
    ScorecardAttribute,
    ScorecardError,
    Vote,
    anonymous_label,
    can_see_others_feedback,
    validate_scorecard,
    vote_tally,
)


def _rows(group: str, entered: int, passed: int) -> list[tuple[str, bool]]:
    return [(group, i < passed) for i in range(entered)]


def test_groups_below_threshold_are_hidden_entirely() -> None:
    rates = stage_pass_rates(_rows("a", 40, 20) + _rows("b", 29, 29))
    small = next(r for r in rates if r.group == "b")
    assert small.hidden
    assert small.entered == 0
    assert small.passed is None
    assert small.rate is None


def test_four_fifths_rule_raises_alert() -> None:
    rates = {r.group: r for r in stage_pass_rates(_rows("a", 50, 25) + _rows("b", 50, 15))}
    assert rates["a"].impact_ratio == 1.0
    assert rates["b"].impact_ratio == 0.6
    assert rates["b"].alert
    assert not rates["a"].alert


def test_no_alert_when_ratio_is_fair() -> None:
    rates = stage_pass_rates(_rows("a", 40, 20) + _rows("b", 40, 17))
    assert not any(r.alert for r in rates)


@given(st.lists(st.tuples(st.sampled_from(["a", "b", "c"]), st.booleans()), max_size=200))
def test_fairness_never_leaks_small_groups(rows: list[tuple[str, bool]]) -> None:
    for rate in stage_pass_rates(rows):
        if rate.hidden:
            assert rate.entered == 0
            assert rate.passed is None
        else:
            assert rate.entered >= MIN_GROUP_SIZE
            assert rate.impact_ratio is not None
            assert 0 <= rate.impact_ratio <= 1


def test_anonymous_label_is_english_by_default_and_persian_on_request() -> None:
    assert anonymous_label(7) == "Candidate 7"
    assert anonymous_label(12, "fa") == "کاندید ۱۲"


def test_extreme_ratings_need_evidence() -> None:
    validate_scorecard([ScorecardAttribute("SQL", 3, "")], "yes")
    validate_scorecard([ScorecardAttribute("SQL", 4, "wrote a window query live")], "strong_yes")
    with pytest.raises(ScorecardError, match="evidence"):
        validate_scorecard([ScorecardAttribute("SQL", 1, "bad")], "no")
    with pytest.raises(ScorecardError, match="between 1 and 4"):
        validate_scorecard([ScorecardAttribute("SQL", 5, "great answer overall")], "yes")
    with pytest.raises(ScorecardError, match="recommendation"):
        validate_scorecard([ScorecardAttribute("SQL", 2, "")], "maybe")
    with pytest.raises(ScorecardError):
        validate_scorecard([], "yes")


def test_interviewers_see_feedback_only_after_their_own() -> None:
    assert not can_see_others_feedback(
        has_submitted_own=False, is_interviewer_of_meeting=True, role_sees_all=True
    )
    assert can_see_others_feedback(
        has_submitted_own=True, is_interviewer_of_meeting=True, role_sees_all=False
    )
    assert can_see_others_feedback(
        has_submitted_own=False, is_interviewer_of_meeting=False, role_sees_all=True
    )
    assert not can_see_others_feedback(
        has_submitted_own=False, is_interviewer_of_meeting=False, role_sees_all=False
    )


def test_vote_tally_counts_every_option() -> None:
    tally = vote_tally(["yes", "yes", "strong_no"])
    assert tally == {Vote.STRONG_NO: 1, Vote.NO: 0, Vote.YES: 2, Vote.STRONG_YES: 0}
