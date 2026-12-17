from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kadr_api.domain.automations import Condition

Measure = Literal[
    "applications",
    "active",
    "interviewed",
    "offers",
    "hires",
    "rejected",
    "withdrawn",
    "interview_rate",
    "offer_rate",
    "hire_rate",
    "days_to_hire",
    "hours_to_first_review",
    "days_in_stage",
    "average_field",
]
FIXED_GROUPS = (
    "job",
    "department",
    "location",
    "source",
    "channel",
    "stage",
    "status",
    "owner",
    "band",
    "tag",
    "rejection_reason",
    "city",
    "week",
    "month",
    "seniority",
)
RATES = frozenset({"interview_rate", "offer_rate", "hire_rate"})
AVERAGES = frozenset({"days_to_hire", "hours_to_first_review", "days_in_stage", "average_field"})
TIME_GROUPS = frozenset({"week", "month"})


class ReportSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measures: list[Measure] = Field(default=["applications"], min_length=1, max_length=4)
    group_by: str = Field(default="job", max_length=80)
    split_by: str | None = Field(default=None, max_length=80)
    filters: list[Condition] = Field(default_factory=list, max_length=10)
    match: Literal["all", "any"] = "all"
    job_ids: list[str] = Field(default_factory=list, max_length=50)
    days: int = Field(default=90, ge=7, le=1095)
    chart: Literal["table", "bars"] = "bars"
    field: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def check(self) -> ReportSpec:
        for name in filter(None, (self.group_by, self.split_by)):
            if name not in FIXED_GROUPS and not name.startswith("custom."):
                raise ValueError(f"unknown group {name}")
        if self.split_by == self.group_by:
            self.split_by = None
        self.measures = list(dict.fromkeys(self.measures))
        if self.split_by and len(self.measures) > 1:
            raise ValueError("a report split in two has one measure")
        if "average_field" in self.measures and not (self.field or "").startswith("custom."):
            raise ValueError("choose the number field to average")
        if "average_field" not in self.measures:
            self.field = None
        return self


def csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
