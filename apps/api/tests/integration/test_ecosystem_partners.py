from typing import Any

import httpx
import pytest
from api_harness import Factory, Stack
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _token(stack: Stack, client_id: str, scope: str) -> str:
    async with httpx.AsyncClient(base_url=stack.platform_url) as http:
        res = await http.post(
            "/oauth/token",
            data={"grant_type": "client_credentials", "scope": scope},
            auth=(client_id, f"{client_id}-dev-secret"),
        )
    assert res.status_code == 200, res.text
    return str(res.json()["access_token"])


def _transfer(job_id: str, ref: str) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "candidate": {
            "name": "Shirin Partner",
            "email": f"shirin.{ref}@example.com",
            "phone": f"+98912{sum(map(ord, ref)) * 7919 % 10_000_000:07d}",
            "city": "Tehran",
            "headline": "Senior Go developer",
        },
        "source": {"product": "ahanroba", "ref": ref},
        "consent_basis": "candidate_opt_in",
    }


async def test_partners_transfer_candidates_with_a_cross_product_scope(
    stack: Stack, factory: Factory
) -> None:
    job = await factory.open_job("sara", title="Ecosystem transfer engineer")
    token = await _token(stack, "ahanroba-api", "platform kadr.transfers:write")
    headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": stack.org}
    first = await stack.client.post(
        "/v1/transfers", json=_transfer(job["id"], "tal_1"), headers=headers
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["duplicate"] is False
    again = await stack.client.post(
        "/v1/transfers", json=_transfer(job["id"], "tal_1"), headers=headers
    )
    assert again.status_code == 201
    assert again.json()["duplicate"] is True
    assert again.json()["application_id"] == body["application_id"]

    listed = await stack.client.get("/v1/transfers/jobs", headers=headers)
    assert listed.status_code == 200, listed.text
    assert any(j["id"] == job["id"] and j["status"] == "open" for j in listed.json()["items"])

    sara = await stack.as_user("sara")
    seen = await sara.get(f"/v1/applications/{body['application_id']}")
    assert seen.status_code == 200, seen.text

    other_audience = await _token(stack, "pazira", "platform")
    refused = await stack.client.post(
        "/v1/transfers",
        json=_transfer(job["id"], "tal_2"),
        headers={"Authorization": f"Bearer {other_audience}", "X-Resana-Org": stack.org},
    )
    assert refused.status_code == 401
    no_scope = await _token(stack, "kadr-intake", "platform")
    scoped_out = await stack.client.post(
        "/v1/transfers",
        json=_transfer(job["id"], "tal_5"),
        headers={"Authorization": f"Bearer {no_scope}", "X-Resana-Org": stack.org},
    )
    assert scoped_out.status_code == 403
    person = await stack.as_user("sara")
    as_person = await person.post("/v1/transfers", json=_transfer(job["id"], "tal_3"))
    assert as_person.status_code == 403
    unknown = await stack.client.post(
        "/v1/transfers",
        json={**_transfer(job["id"], "tal_4"), "source": {"product": "nowhere", "ref": "x"}},
        headers=headers,
    )
    assert unknown.status_code == 422


async def test_a_partner_sees_only_the_status_of_people_it_sent(
    stack: Stack, factory: Factory, database: dict[str, str]
) -> None:
    job = await factory.open_job("sara", title="Status return engineer")
    token = await _token(stack, "ahanroba-api", "kadr.transfers:write")
    headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": stack.org}
    sent = await stack.client.post(
        "/v1/transfers", json=_transfer(job["id"], "tal_status"), headers=headers
    )
    assert sent.status_code == 201, sent.text
    mine = sent.json()["application_id"]
    other_job = await factory.open_job("sara", title="Direct applicant engineer")
    second = await stack.client.post(
        "/v1/transfers", json=_transfer(other_job["id"], "tal_direct"), headers=headers
    )
    direct = second.json()["application_id"]
    engine = create_async_engine(database["owner"])
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE kadr_api.applications SET source_type = 'referral',"
                " source_channel = 'moaref' WHERE id = :id"
            ),
            {"id": direct},
        )
        await conn.execute(
            text("DELETE FROM kadr_api.activities WHERE application_id = :id"), {"id": direct}
        )

    async def status() -> dict[str, dict[str, Any]]:
        res = await stack.client.get(
            "/v1/transfers/status",
            params={"application_id": [mine, direct, "app_missing"]},
            headers=headers,
        )
        assert res.status_code == 200, res.text
        return {i["application_id"]: i for i in res.json()["items"]}

    first = await status()
    assert set(first) == {mine}
    assert first[mine]["status"] == "new"
    assert first[mine]["job_title"] == "Status return engineer"
    assert set(first[mine]) == {
        "application_id",
        "job_id",
        "job_title",
        "status",
        "changed_at",
    }

    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE kadr_api.applications SET status = 'rejected' WHERE id = :id"),
            {"id": mine},
        )
        await conn.execute(
            text("UPDATE kadr_api.jobs SET confidential = true WHERE id = :id"), {"id": job["id"]}
        )
    await engine.dispose()
    closed = await status()
    assert closed[mine]["status"] == "rejected"
    assert closed[mine]["job_title"] is None

    person = await stack.as_user("sara")
    as_person = await person.get("/v1/transfers/status", params={"application_id": [mine]})
    assert as_person.status_code == 403


async def test_core_gateway_tokens_read_hires_and_nothing_else(
    stack: Stack, factory: Factory, database: dict[str, str]
) -> None:
    from kadr_platform.services import gateway

    job = await factory.open_job("sara", title="Ecosystem handoff analyst")
    partner = await _token(stack, "ahanroba-api", "kadr.transfers:write")
    created = await stack.client.post(
        "/v1/transfers",
        json=_transfer(job["id"], "tal_hire"),
        headers={"Authorization": f"Bearer {partner}", "X-Resana-Org": stack.org},
    )
    app_id = created.json()["application_id"]
    read = await gateway.gateway_token(stack.prt, "kadr", "kadr.handoffs:read")
    headers = {"Authorization": f"Bearer {read}", "X-Resana-Org": stack.org}
    pending = await stack.client.get(f"/v1/handoffs/hires/{app_id}", headers=headers)
    assert pending.status_code == 404

    engine = create_async_engine(database["owner"])
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE kadr_api.applications SET status = 'hired', start_date = '2026-12-01'"
                " WHERE id = :id"
            ),
            {"id": app_id},
        )
    await engine.dispose()

    hire = await stack.client.get(f"/v1/handoffs/hires/{app_id}", headers=headers)
    assert hire.status_code == 200, hire.text
    data = hire.json()
    assert data["name"] == "Shirin Partner"
    assert data["position_title"] == "Ecosystem handoff analyst"
    assert data["email"] == "shirin.tal_hire@example.com"
    assert data["mobile"]
    assert data["start_date"] == "2026-12-01"

    write_only = await gateway.gateway_token(stack.prt, "kadr", "kadr.handoffs:write")
    denied = await stack.client.get(
        f"/v1/handoffs/hires/{app_id}",
        headers={"Authorization": f"Bearer {write_only}", "X-Resana-Org": stack.org},
    )
    assert denied.status_code == 403
    no_org = await stack.client.get(
        f"/v1/handoffs/hires/{app_id}", headers={"Authorization": f"Bearer {read}"}
    )
    assert no_org.status_code == 400


async def test_referrals_reach_the_hiring_pipeline_through_the_core_marketplace(
    stack: Stack,
) -> None:
    kadr = await _token(stack, "kadr", "platform")
    async with httpx.AsyncClient(
        base_url=stack.platform_url,
        headers={"Authorization": f"Bearer {kadr}", "X-Resana-Org": stack.org},
    ) as http:
        posted = await http.post(
            "/platform/v1/jobs",
            json={
                "external_id": "job_ecosystem_referrals",
                "title": "Referral-friendly Python developer",
                "description_en": "Build and run the services behind our referral program end to end.",
                "city": "Tehran",
            },
        )
    assert posted.status_code == 201, posted.text
    market_job = posted.json()["id"]
    moaref = await _token(stack, "pazira", "platform")
    async with httpx.AsyncClient(
        base_url=stack.platform_url, headers={"Authorization": f"Bearer {moaref}"}
    ) as http:
        body = {
            "org_id": stack.org,
            "job_id": "job_ecosystem_referrals",
            "candidate_user_id": stack.uid("parisa"),
            "source": "moaref",
        }
        created = await http.post(
            "/platform/v1/applications", json=body, headers={"Idempotency-Key": "ref-1"}
        )
        assert created.status_code == 201, created.text
        replay = await http.post(
            "/platform/v1/applications", json=body, headers={"Idempotency-Key": "ref-1"}
        )
        assert replay.json()["id"] == created.json()["id"]
        missing = await http.post(
            "/platform/v1/applications",
            json={**body, "job_id": "job_unknown"},
            headers={"Idempotency-Key": "ref-2"},
        )
        assert missing.status_code == 404
    await stack.pump()
    events = [
        e
        for e in stack.core_events("core.application")
        if e.type == "core.application.created"
        and e.data.get("application_id") == created.json()["id"]
    ]
    assert len(events) == 1
    assert events[0].data["source"] == "moaref"
    assert events[0].data["job_id"] == market_job
