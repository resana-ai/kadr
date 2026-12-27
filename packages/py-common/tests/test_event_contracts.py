import json
from pathlib import Path

import pytest

from kadr_common.event_schemas import EVENT_DATA, json_schema
from kadr_common.events import PUBLIC_EVENTS, EventContractError, public_event

CONTRACTS = Path(__file__).parents[3] / "contracts" / "events"


def test_every_public_event_has_a_contract() -> None:
    assert set(EVENT_DATA) == set(PUBLIC_EVENTS)


@pytest.mark.parametrize("event_type", sorted(EVENT_DATA))
def test_committed_schemas_match_the_models(event_type: str) -> None:
    committed = json.loads((CONTRACTS / f"{event_type}.json").read_text(encoding="utf-8"))
    assert committed == json_schema(event_type)


def test_events_that_break_their_contract_are_refused() -> None:
    with pytest.raises(EventContractError, match="offer_id"):
        public_event(
            "kadr.offer.sent",
            source="s",
            tenant_id="org_1",
            data={"application_id": "app_1", "expires_at": "2026-11-01T00:00:00+00:00"},
        )
    with pytest.raises(EventContractError, match="surprise"):
        public_event(
            "kadr.candidate.deleted",
            source="s",
            tenant_id="org_1",
            data={
                "candidate_id": "cand_1",
                "reason": "dsr",
                "deleted_at": "2026-11-01T00:00:00+00:00",
                "surprise": True,
            },
        )


def test_a_valid_event_keeps_its_data_as_sent() -> None:
    data = {
        "interview_id": "int_1",
        "application_id": "app_1",
        "job_id": "job_1",
        "kind": "video",
        "starts_at": "2026-11-02T09:30:00+03:30",
        "status": "scheduled",
    }
    _, key, event = public_event(
        "kadr.interview.scheduled", source="s", tenant_id="org_1", data=data
    )
    assert key == "int_1"
    assert event.data == data
