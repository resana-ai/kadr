from dataclasses import dataclass
from enum import StrEnum


class StageCategory(StrEnum):
    APPLIED = "applied"
    SCREEN = "screen"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    HIRED = "hired"
    REJECTED = "rejected"


CORE_STATUS: dict[StageCategory, str] = {
    StageCategory.APPLIED: "new",
    StageCategory.SCREEN: "reviewing",
    StageCategory.ASSESSMENT: "reviewing",
    StageCategory.INTERVIEW: "interview",
    StageCategory.OFFER: "offer",
    StageCategory.HIRED: "hired",
    StageCategory.REJECTED: "rejected",
}

PORTAL_STATUS: dict[StageCategory, str] = {
    StageCategory.APPLIED: "received",
    StageCategory.SCREEN: "reviewing",
    StageCategory.ASSESSMENT: "reviewing",
    StageCategory.INTERVIEW: "interview",
    StageCategory.OFFER: "offer",
    StageCategory.HIRED: "result",
    StageCategory.REJECTED: "result",
}

MAX_STAGES = 15


@dataclass(frozen=True, slots=True)
class StageSpec:
    key: str
    name_fa: str
    name_en: str
    category: StageCategory
    sla_hours: int | None = None


DEFAULT_PIPELINE: tuple[StageSpec, ...] = (
    StageSpec("new", "جدید", "New", StageCategory.APPLIED, 72),
    StageSpec("screen", "غربالگری", "Screening", StageCategory.SCREEN, 72),
    StageSpec("phone", "تماس اولیه", "Phone screen", StageCategory.INTERVIEW, 96),
    StageSpec("technical", "مصاحبه‌ی فنی", "Technical interview", StageCategory.INTERVIEW, 120),
    StageSpec("final", "مصاحبه‌ی نهایی", "Final interview", StageCategory.INTERVIEW, 120),
    StageSpec("offer", "پیشنهاد همکاری", "Offer", StageCategory.OFFER, 168),
    StageSpec("hired", "استخدام", "Hired", StageCategory.HIRED),
    StageSpec("rejected", "رد", "Rejected", StageCategory.REJECTED),
)


class PipelineError(ValueError):
    pass


def validate_pipeline(categories: list[StageCategory]) -> None:
    if len(categories) > MAX_STAGES:
        raise PipelineError(f"a pipeline has at most {MAX_STAGES} stages")
    for needed in (StageCategory.APPLIED, StageCategory.HIRED, StageCategory.REJECTED):
        if needed not in categories:
            raise PipelineError(f"a pipeline needs a stage in category '{needed}'")


def check_move(target: StageCategory, *, application_status: str) -> None:
    if application_status != "active":
        raise PipelineError("only an active application can be moved")
    if target in (StageCategory.HIRED, StageCategory.REJECTED):
        raise PipelineError(f"use the dedicated action to move into '{target}'")


class JobStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    OPEN = "open"
    PAUSED = "paused"
    CLOSED = "closed"
    FILLED = "filled"
    ARCHIVED = "archived"


JOB_TRANSITIONS: dict[str, set[str]] = {
    "submit": {JobStatus.DRAFT},
    "approve": {JobStatus.PENDING_APPROVAL},
    "request_changes": {JobStatus.PENDING_APPROVAL},
    "publish": {JobStatus.DRAFT, JobStatus.OPEN, JobStatus.PAUSED},
    "pause": {JobStatus.OPEN},
    "resume": {JobStatus.PAUSED},
    "close": {JobStatus.OPEN, JobStatus.PAUSED, JobStatus.FILLED},
    "reopen": {JobStatus.CLOSED, JobStatus.FILLED},
    "archive": {JobStatus.CLOSED, JobStatus.FILLED, JobStatus.DRAFT},
    "delete": {JobStatus.DRAFT},
}

ACTIVE_JOB_STATUSES = frozenset({JobStatus.OPEN, JobStatus.PAUSED})
REOPEN_WINDOW_DAYS = 90


def can_transition_job(action: str, status: str) -> bool:
    return status in JOB_TRANSITIONS[action]


class ApplicationStatus(StrEnum):
    ACTIVE = "active"
    REJECTION_SCHEDULED = "rejection_scheduled"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    HIRED = "hired"


OPEN_APPLICATION_STATUSES = frozenset(
    {ApplicationStatus.ACTIVE, ApplicationStatus.REJECTION_SCHEDULED}
)
UNDO_WINDOW_SECONDS = 10


class OfferStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SENT = "sent"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


ACTIVE_OFFER_STATUSES = frozenset(
    {OfferStatus.DRAFT, OfferStatus.PENDING_APPROVAL, OfferStatus.APPROVED, OfferStatus.SENT}
)

OFFER_TRANSITIONS: dict[str, set[str]] = {
    "submit": {OfferStatus.DRAFT},
    "approve": {OfferStatus.PENDING_APPROVAL},
    "request_changes": {OfferStatus.PENDING_APPROVAL},
    "edit": {OfferStatus.DRAFT, OfferStatus.APPROVED, OfferStatus.PENDING_APPROVAL},
    "send": {OfferStatus.APPROVED},
    "accept": {OfferStatus.SENT},
    "decline": {OfferStatus.SENT},
    "expire": {OfferStatus.SENT},
    "withdraw": {OfferStatus.APPROVED, OfferStatus.SENT},
}


def can_transition_offer(action: str, status: str) -> bool:
    return status in OFFER_TRANSITIONS[action]


class PostingStatus(StrEnum):
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    PENDING_REVIEW = "pending_review"
    AWAITING_MANUAL = "awaiting_manual"
    FAILED = "failed"
    EXPIRED = "expired"
    REMOVED = "removed"


class PostingMode(StrEnum):
    RESANA = "resana"
    CAREERS = "careers"
    API = "api"
    OWN_CHANNEL = "own_channel"
    GUIDED_MANUAL = "guided_manual"
    FEED = "feed"
    COMPANION = "companion"


LIVE_POSTING_STATUSES = frozenset(
    {
        PostingStatus.QUEUED,
        PostingStatus.SCHEDULED,
        PostingStatus.PUBLISHING,
        PostingStatus.PUBLISHED,
        PostingStatus.PENDING_REVIEW,
        PostingStatus.AWAITING_MANUAL,
        PostingStatus.FAILED,
    }
)

FAILURE_ALERT_THRESHOLD = 3
