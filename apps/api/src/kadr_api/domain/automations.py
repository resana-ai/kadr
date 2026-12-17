from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kadr_api.domain import inclusive
from kadr_api.domain.messaging import TemplateError, check_sms_template, render

Trigger = Literal[
    "stage_entered",
    "application_received",
    "screening_done",
    "time_in_stage",
    "interview_finished",
    "offer_waiting",
]
TIMED: frozenset[str] = frozenset({"time_in_stage", "offer_waiting"})
STAGED: frozenset[str] = frozenset({"stage_entered", "time_in_stage"})
FIXED_FIELDS = ("band", "knockout", "source", "city", "tag", "locale", "reviewed", "resume")
Operator = Literal["is", "is_not", "contains", "at_least", "at_most", "empty", "not_empty"]
FIELD_OPERATORS: dict[str, frozenset[str]] = {
    "band": frozenset({"is", "is_not", "empty", "not_empty"}),
    "knockout": frozenset({"is"}),
    "source": frozenset({"is", "is_not"}),
    "city": frozenset({"is", "is_not", "empty", "not_empty"}),
    "tag": frozenset({"is", "is_not", "empty", "not_empty"}),
    "locale": frozenset({"is", "is_not"}),
    "reviewed": frozenset({"is"}),
    "resume": frozenset({"is"}),
}
YES_NO = frozenset({"knockout", "reviewed", "resume"})
MESSAGE_VARIABLES: dict[str, Any] = {
    "candidate": {"first_name": "-", "name": "-"},
    "job": {"title": "-", "title_en": "-"},
    "org": {"name": "-"},
    "portal": {"url": "-"},
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Condition(Strict):
    field: str = Field(min_length=1, max_length=80)
    op: Operator = "is"
    value: str | float | bool | list[str] | None = None

    @model_validator(mode="after")
    def check(self) -> Condition:
        custom = self.field.startswith("custom.")
        if not custom and self.field not in FIXED_FIELDS:
            raise ValueError(f"unknown field {self.field}")
        if not custom and self.op not in FIELD_OPERATORS[self.field]:
            raise ValueError(f"{self.field} cannot be compared with {self.op}")
        if self.field in YES_NO and not isinstance(self.value, bool):
            raise ValueError(f"{self.field} needs true or false")
        if self.op not in ("empty", "not_empty") and self.value in (None, "", []):
            raise ValueError(f"{self.field} needs a value")
        if self.op in ("at_least", "at_most") and not isinstance(self.value, (int, float)):
            raise ValueError(f"{self.field} needs a number")
        values = self.value if isinstance(self.value, list) else [self.value]
        if any(isinstance(v, str) and inclusive.check(v) for v in values):
            raise ValueError("a rule cannot use a protected attribute")
        return self


class SendMessage(Strict):
    type: Literal["send_message"]
    template_kind: str = Field(default="custom", max_length=20)
    template_id: str | None = None
    channels: list[Literal["email", "sms"]] = Field(default=["email"], min_length=1)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def check(self) -> SendMessage:
        if self.template_kind in ("reject", "offer"):
            raise ValueError("rejections and offers are sent by a person")
        if self.template_kind == "custom" and not (self.body or self.template_id):
            raise ValueError("a custom message needs its text or a template")
        for text in filter(None, (self.subject, self.body)):
            try:
                render(text, MESSAGE_VARIABLES)
                if "sms" in self.channels:
                    check_sms_template(text)
            except TemplateError as exc:
                raise ValueError(str(exc)) from exc
        return self


class InviteToSchedule(Strict):
    type: Literal["invite_to_schedule"]
    template_kind: str = "invite"
    template_id: str | None = None
    channels: list[Literal["email", "sms"]] = Field(default=["email"], min_length=1)


class NotifyTeam(Strict):
    type: Literal["notify_team"]
    to: Literal["owner", "team"] = "owner"
    note: str | None = Field(default=None, max_length=200)


class AddTag(Strict):
    type: Literal["add_tag"]
    tag: str = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def check(self) -> AddTag:
        self.tag = self.tag.strip()
        if not self.tag or inclusive.check(self.tag):
            raise ValueError("this tag cannot be used")
        return self


class AssignOwner(Strict):
    type: Literal["assign_owner"]
    user_id: str = Field(min_length=1, max_length=40)


class MoveToStage(Strict):
    type: Literal["move_to_stage"]
    stage_id: str = Field(min_length=1, max_length=40)


class AskReview(Strict):
    type: Literal["ask_review"]


RuleAction = Annotated[
    SendMessage | InviteToSchedule | NotifyTeam | AddTag | AssignOwner | MoveToStage | AskReview,
    Field(discriminator="type"),
]
OUTWARD = frozenset({"send_message", "invite_to_schedule"})


class RuleSpec(Strict):
    name: str = Field(default="", max_length=200)
    trigger: Trigger = "stage_entered"
    stage_id: str | None = Field(default=None, max_length=40)
    job_id: str | None = Field(default=None, max_length=40)
    after_hours: int | None = Field(default=None, ge=1, le=24 * 180)
    match: Literal["all", "any"] = "all"
    conditions: list[Condition] = Field(default_factory=list, max_length=10)
    actions: list[RuleAction] = Field(min_length=1, max_length=6)
    approval: bool = False
    include_existing: bool = False
    enabled: bool = True
    sentence: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def check(self) -> RuleSpec:
        if self.trigger in STAGED and not self.stage_id:
            raise ValueError("choose the stage this rule watches")
        if self.trigger in TIMED and not self.after_hours:
            raise ValueError("choose how long to wait")
        if self.trigger not in TIMED:
            self.after_hours = None
        if self.trigger not in STAGED:
            self.stage_id = None
        moves = [a for a in self.actions if isinstance(a, MoveToStage)]
        if len(moves) > 1:
            raise ValueError("a rule can move a candidate once")
        if moves and any(c.field == "band" for c in self.conditions):
            raise ValueError(
                "the AI reading cannot move a candidate by itself; tag them or tell the team"
            )
        if moves and self.trigger == "stage_entered" and moves[0].stage_id == self.stage_id:
            raise ValueError("the rule would move the candidate to the same stage")
        return self


@dataclass(frozen=True, slots=True)
class Checked:
    field: str
    op: str
    expected: Any
    actual: Any
    ok: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "op": self.op,
            "expected": self.expected,
            "actual": self.actual,
            "ok": self.ok,
        }


def _norm(value: Any) -> str:
    return " ".join(str(value).replace("ي", "ی").replace("ك", "ک").split()).casefold()


def _list(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    return [_norm(v) for v in (value if isinstance(value, (list, tuple)) else [value])]


def compare(op: str, expected: Any, actual: Any) -> bool:
    have = _list(actual)
    if op == "empty":
        return not have
    if op == "not_empty":
        return bool(have)
    if op in ("at_least", "at_most"):
        try:
            number, limit = float(actual), float(expected)
        except TypeError, ValueError:
            return False
        return number >= limit if op == "at_least" else number <= limit
    if isinstance(expected, bool):
        return bool(actual) is expected
    want = _list(expected)
    if op == "contains":
        return any(w in h for w in want for h in have)
    hit = any(w in have for w in want)
    return hit if op == "is" else not hit


def evaluate(
    conditions: list[Condition], facts: Mapping[str, Any], match: str = "all"
) -> tuple[bool, list[Checked]]:
    checks = [
        Checked(
            c.field, c.op, c.value, facts.get(c.field), compare(c.op, c.value, facts.get(c.field))
        )
        for c in conditions
    ]
    if not checks:
        return True, checks
    ok = any(c.ok for c in checks) if match == "any" else all(c.ok for c in checks)
    return ok, checks


@dataclass(frozen=True, slots=True)
class Visit:
    stage_id: str
    entered: datetime
    left: datetime | None


def visits(
    applied_at: datetime,
    current_stage: str,
    entered_at: datetime,
    moves: list[tuple[datetime, str | None, str]],
) -> list[Visit]:
    if not moves:
        return [Visit(current_stage, min(applied_at, entered_at), None)]
    ordered = sorted(moves, key=lambda m: m[0])
    points: list[tuple[datetime, str]] = []
    first = ordered[0][1]
    if first:
        points.append((min(applied_at, ordered[0][0]), first))
    points.extend((at, to) for at, _, to in ordered)
    return [
        Visit(stage, at, points[i + 1][0] if i + 1 < len(points) else None)
        for i, (at, stage) in enumerate(points)
    ]


def waited(visit: Visit, hours: int, now: datetime) -> datetime | None:
    due = visit.entered + timedelta(hours=hours)
    return due if due <= (visit.left or now) else None
