import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Money(EventData):
    amount: int
    currency: str


class Salary(EventData):
    min: Money | None = None
    max: Money | None = None
    period: str | None = None


class Actor(EventData):
    type: Literal["user", "agent", "service", "system"]
    id: str


class Source(EventData):
    type: str
    channel: str | None = None


class JobPublished(EventData):
    job_id: str
    tenant_id: str
    status: Literal["open"]
    title: str
    location: str | None = None
    remote_type: str | None = None
    employment_type: str | None = None
    salary: Salary
    skills: list[str]
    channels: list[str]
    careers_url: str | None = None
    published_at: datetime


class JobClosed(EventData):
    job_id: str
    tenant_id: str
    reason: str
    closed_at: datetime


class ApplicationReceived(EventData):
    application_id: str
    candidate_id: str
    job_id: str
    source: Source
    resana_application_id: str | None = None
    duplicate_of: str | None = None


class ApplicationStageChanged(EventData):
    application_id: str
    job_id: str
    from_stage: str | None = None
    to_stage: str
    stage_category: str
    core_status: str
    status: str
    actor: Actor
    reason_code: str | None = None
    pool_suggested: bool = False
    resana_application_id: str | None = None


class CandidateHired(EventData):
    application_id: str
    candidate_id: str
    job_id: str
    hired_at: datetime
    source: str


class CandidateMerged(EventData):
    candidate_id: str
    merged_candidate_id: str
    merged_at: datetime


class CandidateDeleted(EventData):
    candidate_id: str
    reason: str
    deleted_at: datetime


class OfferSent(EventData):
    offer_id: str
    application_id: str
    expires_at: datetime


class InterviewScheduled(EventData):
    interview_id: str
    application_id: str
    job_id: str
    resana_application_id: str | None = None
    kind: str
    starts_at: datetime | None = None
    status: Literal["scheduled", "rescheduled", "cancelled"]


class OfferAnswered(EventData):
    offer_id: str
    application_id: str
    job_id: str
    answer: Literal["accepted", "declined"]


class OfferExpiring(EventData):
    offer_id: str
    application_id: str
    job_id: str
    expires_at: datetime
    status: Literal["expiring", "expired"]


class OfferWithdrawn(EventData):
    offer_id: str
    application_id: str
    job_id: str


class OfferApprovalRequested(EventData):
    offer_id: str
    application_id: str
    job_id: str
    approval_id: str
    approver_ids: list[str]


class JobApprovalRequested(EventData):
    job_id: str
    approval_id: str
    approver_ids: list[str]


class ApplicationSilent(EventData):
    application_id: str
    job_id: str
    waiting_since: datetime
    days: int


EVENT_DATA: dict[str, type[EventData]] = {
    "kadr.job.published": JobPublished,
    "kadr.job.closed": JobClosed,
    "kadr.application.received": ApplicationReceived,
    "kadr.application.stage_changed": ApplicationStageChanged,
    "kadr.candidate.hired": CandidateHired,
    "kadr.candidate.merged": CandidateMerged,
    "kadr.candidate.deleted": CandidateDeleted,
    "kadr.offer.sent": OfferSent,
    "kadr.offer.answered": OfferAnswered,
    "kadr.offer.expiring": OfferExpiring,
    "kadr.offer.withdrawn": OfferWithdrawn,
    "kadr.offer.approval_requested": OfferApprovalRequested,
    "kadr.job.approval_requested": JobApprovalRequested,
    "kadr.application.silent": ApplicationSilent,
    "kadr.interview.scheduled": InterviewScheduled,
}


def json_schema(event_type: str) -> dict[str, object]:
    schema = EVENT_DATA[event_type].model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://kadr.resana.ai/contracts/events/{event_type}.json",
        "title": event_type,
        "description": f"The data field of the CloudEvent {event_type}.",
        **schema,
    }


def export(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for event_type in EVENT_DATA:
        path = directory / f"{event_type}.json"
        path.write_text(json.dumps(json_schema(event_type), indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    for path in export(Path(sys.argv[1] if len(sys.argv) > 1 else "contracts/events")):
        print(path)
