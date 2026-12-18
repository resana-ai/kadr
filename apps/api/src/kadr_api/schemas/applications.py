from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from kadr_api.schemas.common import Model, TimelineItem

BandT = Literal["A", "B", "C", "insufficient"]
SourceType = Literal[
    "careers",
    "resana",
    "email",
    "upload",
    "zip",
    "csv",
    "quick_add",
    "referral",
    "transfer",
    "manual",
    "board",
    "import",
]


class StageOut(Model):
    id: str
    name: str
    name_en: str | None = None
    position: int
    category: str
    core_status: str
    sla_hours: int | None = None
    anonymous: bool = False
    kit: dict[str, Any] | None = None
    count: int = 0
    application_count: int = 0


class PipelineOut(Model):
    id: str
    name: str
    is_template: bool
    job_id: str | None
    version: int
    stages: list[StageOut]


class StageIn(Model):
    id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    name_en: str | None = None
    category: Literal["applied", "screen", "assessment", "interview", "offer", "hired", "rejected"]
    sla_hours: int | None = Field(default=None, ge=1, le=24 * 60)
    anonymous: bool | None = None
    kit: dict[str, Any] | None = None
    move_applications_to: str | None = None


class PipelineIn(Model):
    name: str | None = None
    stages: list[StageIn] = Field(min_length=3, max_length=15)


class SourceOut(Model):
    type: str
    channel: str | None = None
    posting_id: str | None = None
    referrer_user_id: str | None = None


class VoteSummary(Model):
    mine: str | None = None
    hidden: bool = True
    tally: dict[str, int] | None = None
    count: int = 0


class CardOut(Model):
    id: str
    candidate_id: str
    display_name: str
    anonymized: bool
    stage_id: str
    status: str
    band: BandT | None
    screening_status: str
    needs_review: bool
    knockout_flags: list[dict[str, Any]] = Field(default_factory=list)
    source: SourceOut
    days_in_stage: int
    sla_breached: bool
    tags: list[str]
    votes: VoteSummary
    applied_at: datetime
    stage_entered_at: datetime
    intake_status: str
    headline: str | None = None
    city: str | None = None
    rejection_send_at: datetime | None = None
    spam_suspected: bool = False
    job_id: str
    job_title: str | None = None
    owner_id: str | None = None


class AnswerOut(Model):
    question_id: str
    label: str
    value: Any
    knockout: bool = False
    flag: str | None = None


class CandidateBrief(Model):
    id: str
    display_name: str
    anonymized: bool
    name: str | None = None
    name_latin: str | None = None
    headline: str | None = None
    city: str | None = None
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    contact_hidden: bool = False
    profile: dict[str, Any] = Field(default_factory=dict)
    field_sources: dict[str, Any] = Field(default_factory=dict)
    talent_pool_opt_in: bool = False


class ResumeOut(Model):
    file_id: str | None
    name: str | None
    parse_status: str
    pages: list[str]
    anonymized: bool


class ApplicationOut(Model):
    id: str
    job_id: str
    job_title: str
    candidate: CandidateBrief
    stage: StageOut
    start_date: str | None = None
    status: str
    source: SourceOut
    extra_sources: list[dict[str, Any]] = Field(default_factory=list)
    band: BandT | None
    screening_status: str
    needs_review: bool
    knockout_flags: list[dict[str, Any]]
    answers: list[AnswerOut]
    cover_letter: str | None = None
    resume: ResumeOut
    tags: list[str]
    owner_id: str | None
    applied_at: datetime
    stage_entered_at: datetime
    days_in_stage: int
    rejection_reason_code: str | None
    rejection_send_at: datetime | None
    rejection_notified: bool = False
    hired_at: datetime | None
    undo_until: datetime | None
    votes: VoteSummary
    following: bool
    intake_status: str
    version: int
    referrer_user_id: str | None = None
    capabilities: dict[str, bool] = Field(default_factory=dict)
    offer: dict[str, Any] | None = None
    interviews: list[dict[str, Any]] = Field(default_factory=list)
    review_request: dict[str, Any] | None = None


class ApplicationCreate(Model):
    name: str = Field(min_length=2, max_length=200)
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    headline: str | None = None
    note: str | None = Field(default=None, max_length=5000)
    resume_file_id: str | None = None
    resume_name: str | None = Field(default=None, max_length=255)
    resume_type: str | None = Field(default=None, max_length=120)
    source: Literal["manual", "quick_add", "upload", "referral", "board", "email"] = "manual"
    source_channel: str | None = None
    referrer_user_id: str | None = None
    stage_id: str | None = None


class ApplicationCreated(Model):
    application_id: str
    candidate_id: str
    duplicate: bool
    existing_application_id: str | None = None


class ApplicationPatch(Model):
    tags: list[str] | None = None
    owner_id: str | None = None
    source_type: SourceType | None = None
    source_channel: str | None = None


class MoveIn(Model):
    to_stage_id: str
    note: str | None = Field(default=None, max_length=500)


class MoveOut(Model):
    application_id: str
    from_stage: str
    to_stage: str
    undo_until: datetime
    held_actions: list[dict[str, Any]] = Field(default_factory=list)


class RejectIn(Model):
    reason_code: str
    template_id: str | None = None
    send: Literal["default", "now", "scheduled", "none"] = "default"
    send_at: datetime | None = None
    channel: Literal["email", "sms", "both"] = "email"
    subject: str | None = None
    body: str | None = None


class RejectOut(Model):
    application_id: str
    status: str
    send_at: datetime | None
    message_id: str | None


class ReopenIn(Model):
    stage_id: str | None = None
    message_body: str | None = None
    template_id: str | None = None


class HireIn(Model):
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    note: str | None = None


class TransferIn(Model):
    to_job_id: str
    rescreen: bool = False


class BulkMovePreviewIn(Model):
    job_id: str = Field(min_length=1)
    application_ids: list[str] = Field(min_length=1, max_length=500)
    to_stage_id: str = Field(min_length=1)


class BulkIn(Model):
    action: Literal["move", "tag", "assign", "message", "reject", "export"]
    application_ids: list[str] = Field(min_length=1, max_length=500)
    params: dict[str, Any] = Field(default_factory=dict)
    confirm_count: int | None = None


class BulkOut(Model):
    id: str
    action: str
    status: str
    total: int
    succeeded: int
    failed: int
    results: list[dict[str, Any]]


class RevealIn(Model):
    reason: str = Field(min_length=5, max_length=500)


class ScreeningCriterionOut(Model):
    criterion_id: str
    text: str
    kind: str
    weight: int = 2
    verdict: Literal["met", "partial", "not_met", "unknown"]
    evidence: list[dict[str, Any]]


class ScreeningOut(Model):
    application_id: str
    status: str
    band: BandT | None
    match_score: float | None
    anonymized: bool
    criteria: list[ScreeningCriterionOut]
    knockouts: list[dict[str, Any]]
    review: dict[str, Any]
    model_version: str | None
    prompt_version: str | None
    criteria_version: int | None
    created_at: datetime | None


class ScreeningReviewIn(Model):
    decision: Literal["accept", "override"]
    band: BandT | None = None
    reason_code: str | None = None
    note: str | None = Field(default=None, max_length=2000)


class NoteIn(Model):
    body: str = Field(min_length=1, max_length=5000)
    mentions: list[str] = Field(default_factory=list)
    visibility: Literal["team", "private"] = "team"


class NoteOut(Model):
    id: str
    application_id: str
    author: dict[str, Any]
    body: str
    mentions: list[str]
    visibility: str
    edited: bool
    created_at: datetime
    updated_at: datetime
    mentioned_outside_team: list[str] = Field(default_factory=list)


class NotePatch(Model):
    body: str = Field(min_length=1, max_length=5000)


class VoteIn(Model):
    vote: Literal["strong_no", "no", "yes", "strong_yes"]


class VotesOut(Model):
    mine: str | None
    hidden: bool
    votes: list[dict[str, Any]]
    tally: dict[str, int] | None


class Timeline(Model):
    items: list[TimelineItem]
    next_cursor: str | None = None


class ReviewQueueItem(Model):
    application_id: str
    job_id: str
    job_title: str
    display_name: str
    band: BandT | None
    applied_at: datetime
    waiting_hours: int
    knockout_flags: list[dict[str, Any]]
    top_evidence: list[dict[str, Any]]
    source: str
    proposal: dict[str, Any] | None = None


class StreamEvent(Model):
    kind: str
    job_id: str | None = None
    application_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
