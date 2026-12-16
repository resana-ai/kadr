from collections.abc import Mapping
from datetime import datetime
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from kadr_common.events import CloudEvent
from kadr_common.ids import is_id

SHARED_EVENTS = (
    "vaght.booking.created",
    "vaght.booking.rescheduled",
    "vaght.booking.cancelled",
    "vaght.booking.completed",
    "vaght.booking.no_show",
    "sohbat.session.completed",
    "sohbat.report.ready",
    "tavan.attempt.completed",
    "tavan.attempt.scored",
    "sohbat.invitation.status_changed",
    "tavan.invitation.status_changed",
)
SHARED_TOPICS = sorted({name.rsplit(".", 1)[0] for name in SHARED_EVENTS})
SUBJECTS = {
    "vaght": ("booking_id", "bkg"),
    "sohbat": ("session_id", "ses"),
    "tavan": ("attempt_id", "att"),
}
INVITATION_SUBJECTS = {
    "sohbat.invitation.status_changed": ("sinv", "interview_id", "int"),
    "tavan.invitation.status_changed": ("inv", "assessment_id", "asm"),
}
INVITATION_STATES = {
    "sohbat": {"opened", "started", "expired", "withdrawn", "revoked", "alternative_requested"},
    "tavan": {"opened", "started", "expired", "withdrawn", "cancelled"},
}
OCCURRENCE_FIELDS = {
    "sohbat.session.completed": "ended_at",
    "tavan.attempt.completed": "completed_at",
    **dict.fromkeys(INVITATION_SUBJECTS, "changed_at"),
}


class SharedActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    tenant_id: str = Field(pattern=r"^org_[A-Za-z0-9_-]{1,36}$")
    application_id: str
    event_id: str
    subject: str
    emitted_at: AwareDatetime
    occurred_at: AwareDatetime
    revision: int | None = Field(default=None, ge=1, strict=True)
    invitation_status: str | None = None
    booking_source: Literal["link", "mcp"] | None = None
    guest_account: str | None = None
    previous_booking: str | None = None
    party: Literal["host", "guest"] | None = None
    reverted: bool = Field(default=False, strict=True)

    @property
    def product(self) -> str:
        return self.kind.split(".", 1)[0]

    @property
    def label(self) -> str:
        if self.invitation_status:
            return f"{self.product}.invitation.{self.invitation_status}"
        if self.party:
            suffix = "corrected" if self.reverted else "absent"
            return f"vaght.booking.{self.party}_{suffix}"
        return self.kind

    @model_validator(mode="after")
    def check_notice(self) -> Self:
        if self.kind not in SHARED_EVENTS:
            raise ValueError("unknown event")
        invitation = INVITATION_SUBJECTS.get(self.kind)
        if invitation:
            if self.invitation_status not in INVITATION_STATES[self.product]:
                raise ValueError("unknown invitation status")
        elif self.invitation_status is not None:
            raise ValueError("unexpected invitation status")
        for value, prefix in (
            (self.event_id, "evt"),
            (self.application_id, "app"),
            (self.subject, invitation[0] if invitation else SUBJECTS[self.product][1]),
        ):
            if not is_id(value, prefix) or value.strip() != value:
                raise ValueError("invalid identifier")
        if (self.revision is not None) != (self.kind == "tavan.attempt.scored"):
            raise ValueError("unexpected or missing grading revision")
        if (self.booking_source is not None) != (self.kind == "vaght.booking.created"):
            raise ValueError("unexpected or missing booking provenance")
        if self.booking_source == "mcp" and not self.guest_account:
            raise ValueError("guest-created references require the authenticated guest")
        if self.guest_account is not None and (
            not self.booking_source
            or not is_id(self.guest_account, "usr")
            or self.guest_account.strip() != self.guest_account
        ):
            raise ValueError("invalid booking guest")
        if (self.previous_booking is not None) != (self.kind == "vaght.booking.rescheduled"):
            raise ValueError("unexpected or missing predecessor")
        if self.previous_booking is not None and (
            not is_id(self.previous_booking, "bkg")
            or self.previous_booking.strip() != self.previous_booking
            or self.previous_booking == self.subject
        ):
            raise ValueError("invalid booking predecessor")
        if (self.party is not None) != (self.kind == "vaght.booking.no_show") or (
            self.reverted and not self.party
        ):
            raise ValueError("invalid absence event")
        if self.occurred_at > self.emitted_at or (
            self.kind not in OCCURRENCE_FIELDS and self.occurred_at != self.emitted_at
        ):
            raise ValueError("invalid activity time")
        return self


def shared_activity(
    topic: str, event: CloudEvent, sources: Mapping[str, str]
) -> SharedActivity | None:
    kind, data = event.type, event.data
    product = kind.split(".", 1)[0]
    ref = data.get("external_ref")
    invitation = INVITATION_SUBJECTS.get(kind)
    if (
        kind not in SHARED_EVENTS
        or topic != kind.rsplit(".", 1)[0]
        or event.specversion != "1.0"
        or not {"id", "time", "specversion"} <= event.model_fields_set
        or not sources.get(product)
        or event.source != sources[product].rstrip("/")
        or not event.tenantid
        or event.tenantid != data.get("tenant_id")
        or not event.subject
        or event.subject != data.get("invitation_id" if invitation else SUBJECTS[product][0])
        or not isinstance(ref, str)
        or not ref.startswith("kadr:app_")
        or (product == "tavan" and not invitation and data.get("mode") != "employer")
        or (kind == "sohbat.session.completed" and data.get("type") not in ("ai_interview", "live"))
    ):
        return None
    if invitation:
        _, parent_field, parent_prefix = invitation
        parent = data.get(parent_field)
        if (
            not isinstance(parent, str)
            or parent.strip() != parent
            or not is_id(parent, parent_prefix)
        ):
            return None

    at = event.time
    if kind in OCCURRENCE_FIELDS:
        value = data.get(OCCURRENCE_FIELDS[kind])
        if not isinstance(value, str):
            return None
        try:
            at = datetime.fromisoformat(value)
        except ValueError:
            return None
    try:
        return SharedActivity(
            kind=kind,
            tenant_id=event.tenantid,
            application_id=ref.removeprefix("kadr:"),
            event_id=event.id,
            subject=event.subject,
            emitted_at=event.time,
            occurred_at=at,
            invitation_status=data.get("status") if invitation else None,
            revision=data.get("revision"),
            booking_source=data.get("source"),
            guest_account=data.get("guest_resana_user_id"),
            previous_booking=data.get("previous_booking_id"),
            party=data.get("party"),
            reverted=data.get("reverted", False),
        )
    except ValidationError:
        return None
