from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kadr_common.events import CloudEvent
from kadr_common.ids import is_id

ONBOARDING_TOPIC = "pazira.new_hire"
START_CHANGED = "pazira.new_hire.rescheduled"


class HireSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: Literal["kadr"]
    ref_id: str


class StartChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(pattern=r"^org_[A-Za-z0-9_-]{1,36}$")
    event_id: str
    new_hire_id: str
    source_ref: HireSource
    version: int = Field(ge=1, strict=True)
    previous_start_date: date
    start_date: date

    @model_validator(mode="after")
    def check_notice(self) -> Self:
        pairs = ((self.event_id, "evt"), (self.new_hire_id, "nh"), (self.source_ref.ref_id, "app"))
        if any(value.strip() != value or not is_id(value, prefix) for value, prefix in pairs):
            raise ValueError("Invalid onboarding reference")
        if self.previous_start_date == self.start_date:
            raise ValueError("Unchanged date")
        return self


def start_change(event: CloudEvent, source: str | None) -> StartChange | None:
    if (
        event.type != START_CHANGED
        or event.specversion != "1.0"
        or not {"id", "time", "specversion"} <= event.model_fields_set
        or not source
        or event.source != source.rstrip("/")
        or not event.tenantid
        or event.tenantid != event.data.get("tenant_id")
        or not event.subject
        or event.subject != event.data.get("new_hire_id")
        or "event_id" in event.data
    ):
        return None
    try:
        result = StartChange.model_validate({**event.data, "event_id": event.id})
    except ValidationError:
        return None
    if (
        event.data["start_date"] != result.start_date.isoformat()
        or event.data["previous_start_date"] != result.previous_start_date.isoformat()
    ):
        return None
    return result
