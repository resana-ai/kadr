from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from api_harness import Stack
from test_copilot import _core, _rpc
from test_exports import _content, _export, _register

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _feed(stack: Stack, kind: str, *, org: str | None, when: datetime | None = None) -> str:
    from kadr_common.events import CloudEvent
    from kadr_platform.workers import events

    product = kind.split(".", 1)[0]
    event = CloudEvent(
        source=product,
        type=kind,
        tenantid=org,
        time=when or datetime.now(UTC),
        data={"id": "x"},
    )
    await events.handle(stack.prt, kind.rsplit(".", 1)[0], event)
    return event.id


async def test_insights_count_every_product_event_once_per_company(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_common.events import CloudEvent
    from kadr_platform.workers import events

    owner = await _core(stack, "negar")
    before = (await owner.get("/platform/v1/insights", params={"days": 30})).json()
    old = datetime.now(UTC) - timedelta(days=35)
    for kind in (
        "kadr.application.received",
        "kadr.application.received",
        "kadr.application.received",
        "fori.application.received",
        "kadr.interview.scheduled",
        "fori.interview.booked",
        "kadr.candidate.hired",
        "pazira.onboarding.completed",
        "moaref.referral.submitted",
        "moaref.referral.submitted",
        "kadr.job.published",
        "kadr.candidate.merged",
    ):
        await _feed(stack, kind, org=stack.org)
    await _feed(stack, "kadr.application.received", org=stack.org, when=old)
    await _feed(stack, "kadr.application.received", org=stack.other_org)
    await _feed(stack, "kadr.application.received", org=None)
    repeated = CloudEvent(source="kadr", type="kadr.candidate.hired", tenantid=stack.org)
    await events.handle(stack.prt, "kadr.candidate", repeated)
    await events.handle(stack.prt, "kadr.candidate", repeated)

    after = (await owner.get("/platform/v1/insights", params={"days": 30})).json()

    def grew(key: str) -> int:
        return int(after["metrics"][key]["total"]) - int(before["metrics"][key]["total"])

    assert grew("applications") == 4
    assert grew("interviews") == 2
    assert grew("hires") == 2
    assert grew("onboarded") == 1
    assert grew("referrals") == 2
    assert grew("jobs_published") == 1
    previous = (
        after["metrics"]["applications"]["previous"] - before["metrics"]["applications"]["previous"]
    )
    assert previous == 1
    assert after["metrics"]["applications"]["series"][-1] >= 4
    assert len(after["metrics"]["applications"]["series"]) == 30
    assert (
        after["products"]["kadr"]["applications"] - before["products"]["kadr"]["applications"] == 3
    )
    assert (
        after["products"]["fori"]["applications"] - before["products"]["fori"]["applications"] == 1
    )
    assert after["other_events"]["kadr.candidate.merged"] >= 1
    assert [f["key"] for f in after["funnel"]] == [
        "jobs_published",
        "applications",
        "interviews",
        "offers",
        "hires",
        "onboarded",
    ]
    assert after["empty"] is False
    assert (await owner.get("/platform/v1/insights", params={"days": 14})).status_code == 422
    persian = (await owner.get("/platform/v1/insights", params={"days": 7, "locale": "fa"})).json()
    assert persian["metrics"]["hires"]["label"] == "استخدام‌ها"
    assert len(persian["dates"]) == 7

    await _register(stack, platform_env)
    recruiter = await _core(stack, "sara")
    tool = await _rpc(
        recruiter, "tools/call", {"name": "resana.get_insights", "arguments": {"days": 30}}
    )
    assert tool["isError"] is False, tool
    totals = tool["structuredContent"]["result"]["totals"]
    assert totals["applications"]["total"] == after["metrics"]["applications"]["total"]
    exported = await _export(
        recruiter, dataset="resana.insights", format="json", arguments={"days": 2}
    )
    rows = (await _content(exported)).json()["rows"]
    assert any(r["event"] == "moaref.referral.submitted" and r["product"] == "moaref" for r in rows)

    page = await stack.people["negar"].browser.get("/insights?lang=en&days=7")
    assert page.status_code == 200, page.text[:300]
    assert "From job to first day" in page.text
    assert "in-spark-line" in page.text
    assert "Applications" in page.text
