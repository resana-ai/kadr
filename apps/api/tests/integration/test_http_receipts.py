import asyncio
import hashlib

import asyncpg
import pytest
from api_harness import Stack
from sqlalchemy.exc import DBAPIError

from kadr_api.models import IdempotencyKey

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_concurrent_job_creation_has_one_receipt(stack: Stack) -> None:
    api = await stack.as_user("sara")
    key = {"Idempotency-Key": "create-job-once"}
    job = {"title": "Backend developer", "city": "Shiraz"}
    assert (await api.post("/v1/jobs", json={}, headers=key)).status_code == 422
    results = await asyncio.gather(*(api.post("/v1/jobs", json=job, headers=key) for _ in range(5)))
    assert all(r.status_code in {201, 409} for r in results)
    [created] = [
        r for r in results if r.status_code == 201 and "idempotent-replayed" not in r.headers
    ]
    again = await api.post("/v1/jobs", json=job, headers=key)
    assert again.headers["idempotent-replayed"] == "true"
    assert again.json()["id"] == created.json()["id"]
    changed = await api.post("/v1/jobs?different=1", json=job, headers=key)
    assert changed.status_code == 422


async def test_receipt_storage_failure_is_atomic_with_job_and_outbox(
    stack: Stack, database: dict[str, str]
) -> None:
    api = await stack.as_user("sara")
    headers = {"Idempotency-Key": "receipt-storage-failure"}
    job = {"title": "Same transaction"}
    owner = await asyncpg.connect(database["owner"].replace("postgresql+asyncpg:", "postgresql:"))
    try:
        count = "SELECT count(*) FROM kadr_api.outbox WHERE tenant_id = $1"
        before = await owner.fetchval(count, stack.org)
        await owner.execute(
            """
            CREATE FUNCTION kadr_api.test_no_receipt() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'receipt write unavailable';
            END;
            $$;
            CREATE TRIGGER test_no_receipt BEFORE INSERT OR UPDATE
            ON kadr_api.idempotency_keys FOR EACH ROW WHEN (NEW.status_code = 201)
            EXECUTE FUNCTION kadr_api.test_no_receipt();
            """
        )
        try:
            with pytest.raises(DBAPIError, match="receipt write unavailable"):
                await api.post("/v1/jobs", json=job, headers=headers)
        finally:
            await owner.execute(
                "DROP TRIGGER test_no_receipt ON kadr_api.idempotency_keys;"
                "DROP FUNCTION kadr_api.test_no_receipt()"
            )
        drafts = (await api.get("/v1/jobs?status=draft")).json()["items"]
        assert not any(item["title"] == job["title"] for item in drafts)
        assert await owner.fetchval(count, stack.org) == before
        created = await api.post("/v1/jobs", json=job, headers=headers)
        assert created.status_code == 201
        assert await owner.fetchval(count, stack.org) > before
        replay = await api.post("/v1/jobs", json=job, headers=headers)
        assert replay.headers["idempotent-replayed"] == "true"
        assert replay.json()["id"] == created.json()["id"]
    finally:
        await owner.close()


async def test_failure_after_commit_returns_receipt_on_retry(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = await stack.as_user("sara")
    headers = {"Idempotency-Key": "after-commit"}
    job = {"title": "Committed before disconnect"}

    def lost_response() -> None:
        raise RuntimeError("request interrupted after commit")

    with monkeypatch.context() as patch:
        patch.setattr(stack.app.state.relay, "wake", lost_response)
        with pytest.raises(RuntimeError, match="request interrupted after commit"):
            await api.post("/v1/jobs", json=job, headers=headers)
    drafts = (await api.get("/v1/jobs?status=draft")).json()["items"]
    [stored] = [item for item in drafts if item["title"] == job["title"]]
    replay = await api.post("/v1/jobs", json=job, headers=headers)
    assert replay.status_code == 201
    assert replay.headers["idempotent-replayed"] == "true"
    assert replay.json()["id"] == stored["id"]


async def test_job_replay_survives_session_change_but_not_identity_change(
    stack: Stack,
) -> None:
    headers = {"Idempotency-Key": "one-draft-across-windows"}
    api = await stack.as_user("sara")
    payload = {"title": "Backend time-series engineer"}
    created = await api.post("/v1/jobs", json=payload, headers=headers)
    assert created.status_code == 201
    old_token = stack.tokens.pop(("sara", "user"))
    refreshed = await stack.as_user("sara")
    assert old_token != stack.tokens[("sara", "user")]
    replay = await refreshed.post("/v1/jobs", json=payload, headers=headers)
    assert replay.status_code == 201
    assert replay.headers["idempotent-replayed"] == "true"
    assert all("authority" not in header for header in replay.headers)
    assert replay.json() == created.json()
    modified = await refreshed.post("/v1/jobs", json={"title": "Different job"}, headers=headers)
    assert modified.status_code == 422
    outsider = await stack.as_user("sara", org=stack.other_org)
    assert (await outsider.post("/v1/jobs", json=payload, headers=headers)).status_code == 403
    other_user = await stack.as_user("negar")
    separate = await other_user.post("/v1/jobs", json=payload, headers=headers)
    assert separate.status_code == 201
    assert separate.json()["id"] != created.json()["id"]
    assert "idempotent-replayed" not in separate.headers
    another = await stack.create_org(stack.people["sara"], "ماهواره", "Orbital")
    org_api = await stack.as_user("sara", org=another)
    there = await org_api.post("/v1/jobs", json=payload, headers=headers)
    assert there.status_code == 201
    assert there.json()["id"] != created.json()["id"]
    assert "idempotent-replayed" not in there.headers


async def test_legacy_job_receipt_promotes_on_same_session_and_replays_after_sign_in(
    stack: Stack,
) -> None:
    api = await stack.as_user("sara")
    token = await stack.token("sara")
    key = "existing-v1-receipt"
    headers = {"Idempotency-Key": key}
    payload = {"title": "Existing receipt specialist"}
    created = await api.post("/v1/jobs", json=payload)
    assert created.status_code == 201
    legacy_key = hashlib.sha256(f"{token[-24:]}|/v1/jobs|{key}".encode()).hexdigest()[:40]
    original = IdempotencyKey(
        tenant_id=stack.org,
        key=legacy_key,
        request_hash=hashlib.sha256(created.request.content).hexdigest(),
        status_code=201,
        body=created.json(),
        headers={"etag": created.headers["etag"]},
    )
    async with stack.app.state.sessionmaker() as session, session.begin():
        session.add(original)
    for _ in range(2):
        again = await api.post("/v1/jobs", json=payload, headers=headers)
        assert again.status_code == 201
        assert again.headers["idempotent-replayed"] == "true"
        assert again.json() == created.json()
        stack.tokens.pop(("sara", "user"))
