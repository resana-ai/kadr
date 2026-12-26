from datetime import UTC, datetime
from typing import Any

import pytest

from kadr_common.events import CloudEvent
from kadr_common.ids import new_id
from kadr_common.shared_events import shared_activity

SOURCE = "https://tavan.resana.dwin.codes"
SOURCES = {"tavan": SOURCE}
TOPIC = "tavan.attempt"


def scored() -> dict[str, Any]:
    attempt = new_id("app").replace("app_", "att_")
    tenant = new_id("org")
    return {
        "specversion": "1.0",
        "type": "tavan.attempt.scored",
        "source": SOURCE,
        "id": new_id("evt"),
        "subject": attempt,
        "tenantid": tenant,
        "time": datetime.now(UTC).isoformat(),
        "data": {
            "tenant_id": tenant,
            "attempt_id": attempt,
            "mode": "employer",
            "revision": 1,
            "external_ref": f"kadr:{new_id('app')}",
            "report_url": "https://private.invalid",
        },
    }


def test_only_expected_topics_and_configured_producers() -> None:
    event = CloudEvent.model_validate(scored())
    assert shared_activity(TOPIC, event, SOURCES)
    assert shared_activity("sohbat.report", event, SOURCES) is None
    assert shared_activity(TOPIC, event, {}) is None
    assert shared_activity(TOPIC, event, {"tavan": ""}) is None


@pytest.mark.parametrize("field", ["id", "time", "subject", "tenantid", "specversion"])
def test_defaults_are_not_external_provenance(field: str) -> None:
    wire = scored()
    del wire[field]
    assert shared_activity(TOPIC, CloudEvent.model_validate(wire), SOURCES) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("type", "tavan.attempt.deleted"),
        ("source", SOURCE + ".invalid"),
        ("tenantid", "org_other"),
        ("subject", "att_unrelated"),
        ("time", "2026-12-26T11:00:00"),
        ("id", "personal-data"),
    ],
)
def test_wrong_envelope(field: str, value: str) -> None:
    wire = scored()
    wire[field] = value
    assert shared_activity(TOPIC, CloudEvent.model_validate(wire), SOURCES) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("mode", "practice"),
        ("revision", 0),
        ("revision", True),
        ("external_ref", None),
        ("external_ref", f"kadr:{new_id('app')}\n"),
        ("external_ref", f"kadr:{new_id('int')}"),
        ("external_ref", f"vaght:{new_id('app')}"),
        ("external_ref", "kadr:app_short"),
        ("external_ref", {"id": new_id("app")}),
    ],
)
def test_wrong_payload(field: str, value: Any) -> None:
    wire = scored()
    wire["data"][field] = value
    assert shared_activity(TOPIC, CloudEvent.model_validate(wire), SOURCES) is None


def invitation(product: str, status: str) -> dict[str, Any]:
    wire = scored()
    prefix, field, parent = (
        ("sinv", "interview_id", "int") if product == "sohbat" else ("inv", "assessment_id", "asm")
    )
    subject = new_id("inv").replace("inv_", prefix + "_")
    wire.update(
        type=f"{product}.invitation.status_changed",
        source=f"https://{product}.resana.dwin.codes",
        subject=subject,
        data={
            "invitation_id": subject,
            field: new_id("int").replace("int_", parent + "_"),
            "tenant_id": wire["tenantid"],
            "status": status,
            "changed_at": wire["time"],
            "external_ref": f"kadr:{new_id('app')}",
            "contact": "must-not-be-forwarded",
        },
    )
    return wire


@pytest.mark.parametrize(
    ("product", "states"),
    [
        (
            "sohbat",
            ("opened", "started", "expired", "withdrawn", "revoked", "alternative_requested"),
        ),
        ("tavan", ("opened", "started", "expired", "withdrawn", "cancelled")),
    ],
)
def test_only_product_specific_invitation_states_reach_activity(
    product: str, states: tuple[str, ...]
) -> None:
    for status in states:
        wire = invitation(product, status)
        parsed = shared_activity(
            f"{product}.invitation", CloudEvent.model_validate(wire), {product: wire["source"]}
        )
        assert parsed is not None
        assert parsed.label == f"{product}.invitation.{status}"
        assert len(parsed.label) <= 40
        assert "must-not-be-forwarded" not in parsed.model_dump_json()


@pytest.mark.parametrize(
    ("product", "field", "value"),
    [
        ("sohbat", "status", "cancelled"),
        ("tavan", "status", "revoked"),
        ("tavan", "status", "alternative_requested"),
        ("sohbat", "status", None),
        ("sohbat", "status", "started\n"),
        ("tavan", "status", ["opened"]),
        ("tavan", "assessment_id", new_id("int")),
        ("sohbat", "interview_id", new_id("inv")),
        ("sohbat", "changed_at", "2030-04-12T12:30:00"),
        ("tavan", "changed_at", "9999-12-30T12:30:00Z"),
        ("tavan", "changed_at", None),
        ("tavan", "invitation_id", new_id("inv")),
    ],
)
def test_malformed_invitation_cannot_be_projected(product: str, field: str, value: Any) -> None:
    wire = invitation(product, "opened")
    wire["data"][field] = value
    assert (
        shared_activity(
            f"{product}.invitation", CloudEvent.model_validate(wire), {product: wire["source"]}
        )
        is None
    )
