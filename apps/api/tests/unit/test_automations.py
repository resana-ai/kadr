from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from kadr_api.domain.automations import Condition, RuleSpec, evaluate, visits, waited
from kadr_api.domain.custom_fields import FieldSpec, clean_value, slug, supported
from kadr_api.domain.report_specs import ReportSpec, csv_cell

T0 = datetime(2026, 9, 1, 9, tzinfo=UTC)
TAG = {"type": "add_tag", "tag": "later"}


def rule(**extra: Any) -> dict[str, Any]:
    return {"trigger": "application_received", "actions": [TAG], **extra}


@pytest.mark.parametrize(
    "data",
    [
        rule(trigger="stage_entered"),
        rule(trigger="time_in_stage", stage_id="stg_1"),
        rule(trigger="offer_waiting"),
        rule(actions=[]),
        rule(actions=[{"type": "send_message", "template_kind": "reject"}]),
        rule(actions=[{"type": "send_message", "template_kind": "custom"}]),
        rule(actions=[{"type": "send_message", "body": "Hi {{candidate.salary}}"}]),
        rule(actions=[{"type": "reject"}]),
        rule(conditions=[{"field": "age", "op": "is", "value": "30"}]),
        rule(conditions=[{"field": "tag", "op": "is", "value": "زیر ۳۰ سال"}]),
        rule(conditions=[{"field": "custom.x", "op": "at_least", "value": "many"}]),
        rule(
            conditions=[{"field": "band", "op": "is", "value": "C"}],
            actions=[{"type": "move_to_stage", "stage_id": "stg_2"}],
        ),
        rule(surprise=True),
    ],
)
def test_rules_that_cannot_be_saved(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RuleSpec.model_validate(data)


def test_a_rule_keeps_only_what_its_trigger_uses() -> None:
    spec = RuleSpec.model_validate(rule(stage_id="stg_1", after_hours=24))
    assert spec.stage_id is None
    assert spec.after_hours is None


@pytest.mark.parametrize(
    ("condition", "fact", "ok"),
    [
        ({"field": "city", "op": "is", "value": "تهران"}, "تهران", True),
        ({"field": "city", "op": "is_not", "value": ["Tehran", "Karaj"]}, "karaj", False),
        ({"field": "tag", "op": "is", "value": "referral"}, ["Referral", "x"], True),
        ({"field": "tag", "op": "empty"}, [], True),
        ({"field": "knockout", "op": "is", "value": False}, False, True),
        ({"field": "custom.years", "op": "at_least", "value": 3}, 5, True),
        ({"field": "custom.years", "op": "at_least", "value": 3}, None, False),
        ({"field": "custom.note", "op": "contains", "value": "remote"}, "Fully Remote", True),
    ],
)
def test_conditions(condition: dict[str, Any], fact: Any, ok: bool) -> None:
    parsed = Condition.model_validate(condition)
    result, checks = evaluate([parsed], {parsed.field: fact})
    assert result is ok
    assert checks[0].ok is ok


def test_any_and_all() -> None:
    both = [
        Condition(field="locale", value="fa"),
        Condition(field="resume", value=True),
    ]
    assert evaluate(both, {"locale": "fa", "resume": False})[0] is False
    assert evaluate(both, {"locale": "fa", "resume": False}, "any")[0] is True


def test_visits_rebuild_the_past_from_moves() -> None:
    moves = [
        (T0 + timedelta(days=5), "screen", "interview"),
        (T0 + timedelta(days=1), "new", "screen"),
    ]
    seen = visits(T0, "interview", T0 + timedelta(days=5), moves)
    assert [v.stage_id for v in seen] == ["new", "screen", "interview"]
    assert seen[1].left == T0 + timedelta(days=5)
    now = T0 + timedelta(days=6)
    assert waited(seen[1], 72, now) == T0 + timedelta(days=4)
    assert waited(seen[0], 48, now) is None
    assert waited(seen[2], 48, now) is None
    assert waited(seen[2], 24, now) == now


def test_fields_refuse_protected_traits_and_check_values() -> None:
    with pytest.raises(ValidationError):
        FieldSpec(label="وضعیت تأهل")
    with pytest.raises(ValidationError):
        FieldSpec(label="Level", kind="choice", options=["one"])
    assert slug("Notice period (days)") == "notice_period_days"
    assert clean_value("number", [], "۳۰") == 30
    assert clean_value("choice", ["Good", "Fluent"], "fluent") == "Fluent"
    assert clean_value("yes_no", [], "بله") is True
    with pytest.raises(ValueError, match="number"):
        clean_value("number", [], "a month")


@pytest.mark.parametrize(
    ("kind", "value", "quote", "ok"),
    [
        ("number", 30, "Notice period: ۳۰ days", True),
        ("number", 3, "Notice period: 30 days", False),
        ("text", "Salesforce", "Worked with HubSpot", False),
        ("text", "HubSpot", "Worked with HubSpot daily", True),
        ("date", "2024-05-01", "Certified in 2023", False),
        ("yes_no", True, "Holds a class B licence", True),
    ],
)
def test_a_value_must_be_in_its_quoted_line(kind: str, value: Any, quote: str, ok: bool) -> None:
    assert supported(kind, value, quote) is ok


def test_report_specs() -> None:
    with pytest.raises(ValidationError):
        ReportSpec(group_by="gender")
    with pytest.raises(ValidationError):
        ReportSpec(measures=["hires", "applications"], split_by="source")
    with pytest.raises(ValidationError):
        ReportSpec(measures=["average_field"])
    assert ReportSpec(group_by="job", split_by="job").split_by is None
    assert csv_cell("=1+1") == "'=1+1"
