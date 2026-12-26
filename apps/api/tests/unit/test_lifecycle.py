import pytest

from kadr_api.domain.lifecycle import (
    CORE_STATUS,
    DEFAULT_PIPELINE,
    JOB_TRANSITIONS,
    MAX_STAGES,
    OFFER_TRANSITIONS,
    PORTAL_STATUS,
    JobStatus,
    OfferStatus,
    PipelineError,
    StageCategory,
    can_transition_job,
    can_transition_offer,
    check_move,
    validate_pipeline,
)


def test_default_pipeline_is_valid_and_ordered() -> None:
    categories = [s.category for s in DEFAULT_PIPELINE]
    validate_pipeline(categories)
    assert categories[0] == StageCategory.APPLIED
    assert categories[-2:] == [StageCategory.HIRED, StageCategory.REJECTED]
    assert len({s.key for s in DEFAULT_PIPELINE}) == len(DEFAULT_PIPELINE)


@pytest.mark.parametrize(
    "missing", [StageCategory.APPLIED, StageCategory.HIRED, StageCategory.REJECTED]
)
def test_pipeline_requires_terminal_categories(missing: StageCategory) -> None:
    categories = [c for c in StageCategory if c != missing]
    with pytest.raises(PipelineError, match=missing.value):
        validate_pipeline(categories)


def test_pipeline_has_a_stage_cap() -> None:
    categories = [StageCategory.APPLIED, StageCategory.HIRED, StageCategory.REJECTED]
    categories += [StageCategory.INTERVIEW] * (MAX_STAGES - 2)
    with pytest.raises(PipelineError):
        validate_pipeline(categories)


def test_moves_into_terminal_stages_need_dedicated_actions() -> None:
    check_move(StageCategory.INTERVIEW, application_status="active")
    with pytest.raises(PipelineError):
        check_move(StageCategory.HIRED, application_status="active")
    with pytest.raises(PipelineError):
        check_move(StageCategory.REJECTED, application_status="active")
    with pytest.raises(PipelineError):
        check_move(StageCategory.SCREEN, application_status="rejected")


def test_every_category_maps_to_core_and_portal_status() -> None:
    assert set(CORE_STATUS) == set(StageCategory)
    assert set(PORTAL_STATUS) == set(StageCategory)
    assert PORTAL_STATUS[StageCategory.REJECTED] == PORTAL_STATUS[StageCategory.HIRED] == "result"


def test_job_state_machine() -> None:
    assert can_transition_job("submit", JobStatus.DRAFT)
    assert can_transition_job("pause", JobStatus.OPEN)
    assert not can_transition_job("pause", JobStatus.PAUSED)
    assert can_transition_job("reopen", JobStatus.CLOSED)
    assert not can_transition_job("delete", JobStatus.OPEN)
    for allowed in JOB_TRANSITIONS.values():
        assert allowed <= set(JobStatus)


def test_offer_state_machine() -> None:
    assert can_transition_offer("send", OfferStatus.APPROVED)
    assert not can_transition_offer("send", OfferStatus.DRAFT)
    assert not can_transition_offer("send", OfferStatus.PENDING_APPROVAL)
    assert can_transition_offer("accept", OfferStatus.SENT)
    assert not can_transition_offer("withdraw", OfferStatus.ACCEPTED)
    for allowed in OFFER_TRANSITIONS.values():
        assert allowed <= set(OfferStatus)
