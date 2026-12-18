from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        json_schema_serialization_defaults_required=True,
    )


class Money(Model):
    amount: int = Field(ge=0)
    currency: Literal["IRR", "USD"] = "IRR"


class Ok(Model):
    ok: bool = True


class Accepted(Model):
    status: str = "accepted"


class ActorRef(Model):
    type: Literal["user", "agent", "service", "candidate", "system"]
    id: str | None = None
    name: str | None = None


class TimelineItem(Model):
    id: str
    kind: str
    at: datetime
    actor: ActorRef
    ref: str | None = None
    meta: dict[str, object] = Field(default_factory=dict)


class Count(Model):
    total: int
