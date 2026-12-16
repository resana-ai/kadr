import json
from datetime import UTC, datetime
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from kadr_common.event_schemas import EVENT_DATA
from kadr_common.ids import new_id

SPEC_VERSION: Final = "1.0"

PUBLIC_EVENTS: Final[dict[str, tuple[str, str]]] = {
    "kadr.job.published": ("kadr.job", "job_id"),
    "kadr.job.closed": ("kadr.job", "job_id"),
    "kadr.application.received": ("kadr.application", "application_id"),
    "kadr.application.stage_changed": ("kadr.application", "application_id"),
    "kadr.candidate.hired": ("kadr.candidate", "candidate_id"),
    "kadr.candidate.merged": ("kadr.candidate", "candidate_id"),
    "kadr.candidate.deleted": ("kadr.candidate", "candidate_id"),
    "kadr.offer.sent": ("kadr.offer", "offer_id"),
    "kadr.offer.answered": ("kadr.offer", "offer_id"),
    "kadr.offer.expiring": ("kadr.offer", "offer_id"),
    "kadr.offer.withdrawn": ("kadr.offer", "offer_id"),
    "kadr.offer.approval_requested": ("kadr.offer", "offer_id"),
    "kadr.job.approval_requested": ("kadr.job", "job_id"),
    "kadr.application.silent": ("kadr.application", "application_id"),
    "kadr.interview.scheduled": ("kadr.interview", "interview_id"),
}

INTERNAL_TOPICS: Final = {
    "publication_commands": "kadr-int.publication.commands",
    "intake_items": "kadr-int.intake.items",
    "screening_requests": "kadr-int.screening.requests",
    "careers_cache": "kadr-int.careers.cache",
    "dead_letters": "kadr-int.dlq",
    "again": "kadr-int.again",
}

CORE_TOPICS: Final = {
    "application": "core.application",
    "job": "core.job",
    "message": "core.message",
    "dsr": "core.dsr",
    "entitlement": "core.entitlement",
    "integration": "core.integration",
    "consent": "core.consent",
    "user": "core.user",
    "companion": "core.companion",
}

FORBIDDEN_DATA_KEYS: Final = frozenset(
    {
        "name",
        "full_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "mobile",
        "address",
        "answers",
        "resume",
        "resume_text",
        "body",
        "note",
        "score",
        "match_score",
        "band",
        "compensation",
        "salary_offer",
        "amount_offered",
        "rating",
        "evidence",
    }
)


class CloudEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    specversion: str = SPEC_VERSION
    id: str = Field(default_factory=lambda: new_id("evt"))
    source: str
    type: str
    subject: str | None = None
    time: datetime = Field(default_factory=lambda: datetime.now(UTC))
    datacontenttype: str = "application/json"
    tenantid: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)

    def to_bytes(self) -> bytes:
        return self.model_dump_json(exclude_none=True).encode()

    @classmethod
    def from_bytes(cls, raw: bytes) -> CloudEvent:
        return cls.model_validate(json.loads(raw))


class PersonalDataInEventError(ValueError):
    pass


class EventContractError(ValueError):
    pass


def assert_no_personal_data(data: dict[str, Any]) -> None:

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if key in FORBIDDEN_DATA_KEYS:
                    raise PersonalDataInEventError(f"personal field {path}{key} in event data")
                walk(inner, f"{path}{key}.")
        elif isinstance(value, list):
            for item in value:
                walk(item, path)

    walk(data, "")


def public_event(
    event_type: str, *, source: str, tenant_id: str, data: dict[str, Any]
) -> tuple[str, str, CloudEvent]:
    if event_type not in PUBLIC_EVENTS:
        raise ValueError(f"unknown public event {event_type}")
    topic, key_field = PUBLIC_EVENTS[event_type]
    if event_type != "kadr.job.published":
        assert_no_personal_data(data)
    try:
        EVENT_DATA[event_type].model_validate(data)
    except ValidationError as exc:
        raise EventContractError(f"{event_type} data breaks its contract: {exc}") from exc
    key = str(data[key_field])
    event = CloudEvent(source=source, type=event_type, subject=key, tenantid=tenant_id, data=data)
    return topic, key, event


def internal_command(
    kind: str, *, source: str, tenant_id: str, key: str, data: dict[str, Any]
) -> tuple[str, str, CloudEvent]:
    topic = INTERNAL_TOPICS[kind]
    event = CloudEvent(
        source=source,
        type=f"{topic}.{data.get('command', 'item')}",
        subject=key,
        tenantid=tenant_id,
        data=data,
    )
    return topic, key, event
