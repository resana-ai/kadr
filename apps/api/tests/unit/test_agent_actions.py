from pathlib import Path

import pytest
import yaml

from kadr_api.errors import ProblemError
from kadr_api.main import app
from kadr_api.mcp import TOOL_CLASSES
from kadr_api.mcp.actions import fill, prepare, shown
from kadr_api.mcp.catalog import ACTIONS
from kadr_api.mcp.coverage import NO_TOOL, OTHER_TOOLS, covered, document
from kadr_api.mcp.rows import Rows

ROOT = Path(__file__).parents[4]
OTHER_DOORS = ("/v1/public/", "/v1/ops/", "/v1/transfers", "/v1/handoffs", "/v1/project-imports")


def page_routes() -> set[str]:
    return {
        f"{method.upper()} {path.removeprefix('/v1')}"
        for path, methods in app.openapi()["paths"].items()
        if path.startswith("/v1/") and not path.startswith(OTHER_DOORS)
        for method in methods
    }


def test_every_action_of_the_pages_has_a_tool_or_a_reason() -> None:
    routes, tools, reasons = page_routes(), set(covered()), set(NO_TOOL)
    assert routes - tools - reasons == set()
    assert (tools | reasons) - routes == set()
    assert tools & reasons == set()
    assert set(OTHER_TOOLS.values()) <= set(TOOL_CLASSES)


def test_the_table_and_the_manifest_are_up_to_date() -> None:
    assert (ROOT / "docs" / "agent-actions.md").read_text(encoding="utf-8") == document()
    product = yaml.safe_load((ROOT / "deploy" / "resana" / "product.yaml").read_text("utf-8"))
    assert product["tools"] == TOOL_CLASSES


def test_what_a_person_must_decide_is_never_done_by_the_assistant() -> None:
    for route, (tool, kind) in covered().items():
        ending = route.rsplit("/", 1)[-1]
        if ending in ("approve", "hire", "withdraw", "merge", "votes", "invitations"):
            assert kind == "critical" or route.startswith("GET"), tool
    assert ACTIONS["update_many_applications"].kind == "outward"


@pytest.mark.anyio
async def test_partial_settings_cannot_reset_retention_or_rejection_reasons() -> None:
    action = ACTIONS["change_settings"]
    retention = {"rejected_months": 15}
    with pytest.raises(ProblemError) as error:
        await prepare(action, {}, {"section": "retention", "values": retention})
    assert "pool_months" in str(error.value.detail)
    assert "hired_export_days" in str(error.value.detail)
    complete = {**retention, "pool_months": 30, "hired_export_days": 90}
    call = await prepare(action, {}, {"section": "retention", "values": complete})
    assert getattr(call, "body", None) == complete
    reason = {"code": "role", "label_fa": "نقش", "label_en": "Role"}
    with pytest.raises(ProblemError) as error:
        await prepare(action, {}, {"section": "rejection_reasons", "values": [reason]})
    assert "candidate_facing" in str(error.value.detail)
    assert "active" in str(error.value.detail)


def test_an_id_cannot_change_the_address() -> None:
    assert fill("/jobs/{job_id}/approve", {"job_id": "job_1"}) == "/jobs/job_1/approve"
    for wrong in ("../offers/off_1", "..", "job_1/approve", "job_1?x=1", "", None, "job%2F1"):
        with pytest.raises(ProblemError):
            fill("/jobs/{job_id}", {"job_id": wrong})


def test_contact_details_and_long_lists_stay_out_of_answers() -> None:
    seen = shown(
        {
            "email": "a@example.com",
            "body": "Call 09121112233 or write to a.b@example.com",
            "items": [{"id": n, "phones": ["1"]} for n in range(50)],
        },
        rows := Rows(None, 20),
    )
    assert rows.told()["rows_shown"] == {"items": "1 to 20 of 50"}
    assert "rows_from=21" in rows.told()["more"]
    rows = Rows(41, 20)
    assert shown({"items": [{"id": n} for n in range(50)]}, rows)["items"][-1] == {"id": 49}
    assert rows.told() == {"rows_shown": {"items": "41 to 50 of 50"}}
    assert "email" not in seen
    assert seen["body"] == "Call [phone] or write to [email]"
    assert len(seen["items"]) == 20
    assert seen["items"][0] == {"id": 0}
