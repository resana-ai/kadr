from datetime import datetime
from typing import Any, Literal

from pydantic import Field, field_validator

from kadr_api.schemas.common import Model, Money

RemoteType = Literal["onsite", "hybrid", "remote"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship"]
SalaryPeriod = Literal["monthly", "hourly", "project"]
JobStatusT = Literal["draft", "pending_approval", "open", "paused", "closed", "filled", "archived"]


class Salary(Model):
    min: Money | None = None
    max: Money | None = None
    period: SalaryPeriod = "monthly"
    visible: bool = True


class CriterionIn(Model):
    id: str | None = None
    text: str = Field(min_length=2, max_length=500)
    kind: Literal["must", "nice"] = "must"
    weight: int = Field(default=2, ge=1, le=3)
    skill_ref: str | None = None


class CriterionOut(CriterionIn):
    id: str
    suggested: bool = False


class KnockoutIn(Model):
    id: str | None = None
    question: str = Field(min_length=3, max_length=500)
    answer_type: Literal["yes_no", "number", "choice"] = "yes_no"
    expected: Any = None
    justification: str = Field(min_length=5, max_length=1000)


class KnockoutOut(KnockoutIn):
    id: str


class InclusiveFlag(Model):
    span: list[int]
    text: str
    category: str
    suggestion: str
    source: str = "rule"


class InclusiveOverride(Model):
    category: str
    text: str
    justification: str = Field(min_length=10)
    by: str | None = None
    at: datetime | None = None


class TeamMemberOut(Model):
    user_id: str
    name: str
    role_in_job: str
    email: str | None = None


class JobCounts(Model):
    total: int = 0
    new: int = 0
    needs_review: int = 0
    active: int = 0
    hired: int = 0


class ChannelSummary(Model):
    id: str
    channel: str
    label: str
    mode: str
    status: str
    applies: int = 0


class JobCreate(Model):
    title: str = Field(min_length=2, max_length=200)
    title_en: str | None = Field(default=None, max_length=200)
    raw_text: str | None = Field(default=None, max_length=10_000)
    template_id: str | None = None
    copy_from_job_id: str | None = None
    department_id: str | None = None
    location_id: str | None = None
    city: str | None = None
    remote_type: RemoteType = "onsite"
    employment_type: EmploymentType = "full_time"
    seniority: str | None = None
    salary: Salary | None = None
    headcount: int = Field(default=1, ge=1, le=500)
    description_fa: str | None = None
    description_en: str | None = None
    languages: list[Literal["fa", "en"]] = Field(default=["en"])


class JobPatch(Model):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    title_en: str | None = None
    department_id: str | None = None
    location_id: str | None = None
    city: str | None = None
    remote_type: RemoteType | None = None
    employment_type: EmploymentType | None = None
    seniority: str | None = None
    salary: Salary | None = None
    headcount: int | None = Field(default=None, ge=1, le=500)
    description_fa: str | None = None
    description_en: str | None = None
    criteria: list[CriterionIn] | None = Field(default=None, max_length=15)
    knockouts: list[KnockoutIn] | None = Field(default=None, max_length=5)
    inclusive_overrides: list[InclusiveOverride] | None = None
    auto_screen: bool | None = None
    auto_ack: bool | None = None
    typo_only: bool = False


class JobOut(Model):
    id: str
    slug: str
    title: str
    title_en: str | None
    status: JobStatusT
    department_id: str | None
    department: str | None = None
    location_id: str | None
    location: str | None = None
    city: str | None
    remote_type: str
    employment_type: str
    seniority: str | None
    salary: Salary
    salary_in_words: dict[str, str] | None = None
    salary_warning: Literal["too_low", "too_high"] | None = None
    headcount: int
    hired_count: int
    description_fa: str
    description_en: str | None
    pipeline_id: str | None
    owner_id: str
    criteria: list[CriterionOut] = Field(default_factory=list)
    knockouts: list[KnockoutOut] = Field(default_factory=list)
    criteria_version: int
    criteria_confirmed_by: str | None
    criteria_confirmed_at: datetime | None
    inclusive_flags: list[InclusiveFlag]
    unresolved_flags: list[InclusiveFlag] = Field(default_factory=list)
    inclusive_overrides: list[InclusiveOverride]
    team: list[TeamMemberOut] = Field(default_factory=list)
    counts: JobCounts = Field(default_factory=JobCounts)
    channels: list[ChannelSummary] = Field(default_factory=list)
    approval: dict[str, Any] | None = None
    careers_url: str | None = None
    ai_meta: dict[str, Any] = Field(default_factory=dict)
    draft: DraftState | None = None
    draft_comparison: DraftComparison | None = None
    auto_screen: bool
    auto_ack: bool
    content_version: int
    approved_version: int | None
    version: int
    published_at: datetime | None
    closed_at: datetime | None
    closed_reason: str | None
    created_at: datetime
    updated_at: datetime
    my_team_role: str | None = None
    capabilities: dict[str, bool] = Field(default_factory=dict)
    inbound_address: str | None = None


class JobListItem(Model):
    id: str
    title: str
    status: JobStatusT
    department: str | None = None
    location: str | None = None
    city: str | None
    remote_type: str
    employment_type: str
    headcount: int
    hired_count: int
    counts: JobCounts
    channels: list[ChannelSummary] = Field(default_factory=list)
    owner_id: str
    updated_at: datetime
    created_at: datetime
    published_at: datetime | None


class AiDraftIn(Model):
    raw_text: str | None = Field(default=None, max_length=10_000)
    languages: list[Literal["fa", "en"]] = Field(default=["en"])


class PrepareIn(Model):
    raw_text: str | None = Field(default=None, max_length=10_000)
    languages: list[Literal["fa", "en"]] | None = Field(default=None, min_length=1)


class DraftState(Model):
    state: Literal["preparing", "ready", "failed"]
    asked_at: datetime
    missing: list[str] = Field(default_factory=list)
    kept: list[str] = Field(default_factory=list)


class AiDraftOut(Model):
    available: bool
    title: str | None = None
    description_fa: str | None = None
    description_en: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    inclusive_flags: list[InclusiveFlag] = Field(default_factory=list)
    suggested_criteria: list[CriterionIn] = Field(default_factory=list)
    suggested_knockouts: list[KnockoutIn] = Field(default_factory=list)
    prompt_version: str | None = None
    missing: list[str] = Field(default_factory=list)


class DraftComparison(Model):
    based_on_title: str
    original_text: str
    suggestion: AiDraftOut


class InclusiveCheckOut(Model):
    flags: list[InclusiveFlag]
    unresolved: list[InclusiveFlag]
    ai_available: bool


class ChannelChoice(Model):
    channel: str
    connection_id: str | None = None
    mode: (
        Literal["resana", "careers", "api", "own_channel", "guided_manual", "feed", "companion"]
        | None
    ) = None
    scheduled_at: datetime | None = None


class SubmitIn(Model):
    channels: list[ChannelChoice] = Field(default_factory=list)
    scheduled_at: datetime | None = None


class DecisionIn(Model):
    comment: str | None = Field(default=None, max_length=2000)
    channels: list[ChannelChoice] | None = None


class CloseIn(Model):
    reason: Literal["filled", "cancelled", "expired"] = "cancelled"
    notify_open_applications: bool = False


class ReopenIn(Model):
    headcount: int | None = Field(default=None, ge=1)


class TeamIn(Model):
    members: list[dict[str, str]]

    @field_validator("members")
    @classmethod
    def _shape(cls, value: list[dict[str, str]]) -> list[dict[str, str]]:
        allowed = {
            "owner_recruiter",
            "recruiter",
            "hiring_manager",
            "interviewer",
            "coordinator",
            "approver",
            "viewer",
        }
        for item in value:
            if "user_id" not in item or item.get("role_in_job") not in allowed:
                raise ValueError("each member needs user_id and a valid role_in_job")
        if sum(1 for m in value if m["role_in_job"] == "owner_recruiter") > 1:
            raise ValueError("a job has exactly one owner recruiter")
        return value


class FormQuestion(Model):
    id: str | None = None
    type: Literal["text", "choice", "yes_no", "number", "file"]
    label_fa: str
    label_en: str | None = None
    options: list[str] = Field(default_factory=list)
    required: bool = False
    knockout_ref: str | None = None


class FormField(Model):
    key: Literal[
        "name", "phone", "email", "resume", "cover_letter", "city", "linkedin", "portfolio"
    ]
    required: bool = False


class ApplicationFormIO(Model):
    fields: list[FormField]
    questions: list[FormQuestion] = Field(default_factory=list, max_length=20)
    self_id_enabled: bool = True
    version: int | None = None


class RescreenIn(Model):
    dry_run: bool = True
    scope: Literal["all", "active", "needs_review"] = "active"


class RescreenOut(Model):
    applications: int
    quota_needed: int
    quota_remaining: int | None
    queued: bool


class JobTemplateIO(Model):
    id: str | None = None
    name: str
    title: str = ""
    department_id: str | None = None
    description_fa: str = ""
    description_en: str | None = None
    criteria: list[CriterionIn] = Field(default_factory=list)
    knockouts: list[KnockoutIn] = Field(default_factory=list)
    employment_type: EmploymentType = "full_time"
    remote_type: RemoteType = "onsite"
    pipeline_id: str | None = None
    default_team: list[dict[str, str]] = Field(default_factory=list)


class DepartmentIO(Model):
    id: str | None = None
    name: str
    parent_id: str | None = None
    active: bool = True


class LocationIO(Model):
    id: str | None = None
    name: str
    city: str
    address: str | None = None
    map_url: str | None = None
    timezone: str = "Asia/Tehran"
    active: bool = True
