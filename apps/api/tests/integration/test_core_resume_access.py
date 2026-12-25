import secrets

import pytest
from api_harness import Factory, Stack

from kadr_common.platform import PlatformError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_personal_resume_rechecks_exact_scope_and_ignores_stale_writes(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = await stack.as_service("kadr-intake")
    recruiter = await stack.as_user("sara")
    job = await factory.open_job(title="Consent and review")
    suffix = secrets.token_hex(4)
    old, new = f"mapp_first_{suffix}", f"mapp_second_{suffix}"
    file_id = f"fil_{suffix}"

    def submission(ref: str) -> dict[str, str]:
        return {
            "tenant_id": stack.org,
            "job_id": job["id"],
            "source_type": "resana",
            "external_id": ref,
            "resana_application_id": ref,
            "resana_user_id": f"usr_{suffix}",
            "name": "Returning Applicant",
            "grant_id": f"grant_{ref}",
            "core_file_id": file_id,
        }

    calls = []

    async def issue(
        core_file_id: str, *, ttl_seconds: int, org_id: str, application_id: str
    ) -> str:
        assert core_file_id == file_id
        assert ttl_seconds == 300
        assert org_id == stack.org
        calls.append(application_id)
        if application_id == old:
            raise PlatformError(404, "revoked")
        return "https://core.test/content"

    monkeypatch.setattr(stack.app.state.platform, "file_url", issue)
    intake = "/internal/v1/intake/applications"
    first = await service.post(intake, json=submission(old))
    assert first.status_code == 200, first.text
    previous = first.json()
    local = previous["application_id"]
    resume = f"/v1/applications/{local}/resume"
    withdraw = f"/internal/v1/applications/{local}/withdrawn"
    original = f"/internal/v1/files/{previous['file_id']}"
    assert (await service.get(original)).json()["resana_application_id"] == old
    assert (await recruiter.get(resume)).status_code == 404
    assert calls == [old]
    replay = await service.post(intake, json=submission(old))
    assert replay.json()["file_id"] == previous["file_id"]
    await service.post(withdraw, json={"resana_application_id": old})
    assert (await recruiter.get(resume)).status_code == 404
    assert calls == [old]
    assert (await service.get(original)).status_code == 404
    late = {"status": "parsed", "resana_application_id": old, "pages": ["No longer authorized"]}
    assert (await service.post(original + "/parsed", json=late)).json()["ignored"]

    again = await service.post(intake, json=submission(new))
    assert again.status_code == 200, again.text
    assert again.json()["application_id"] == local
    current = f"/internal/v1/files/{again.json()['file_id']}"
    assert (await service.get(current)).json()["resana_application_id"] == new
    assert (await service.get(original)).status_code == 404
    assert (await service.post(original + "/parsed", json=late)).json()["ignored"]
    assert (await service.post(current + "/parsed", json=late)).json()["ignored"]
    for stale in ({"resana_application_id": old}, {"grant_id": f"grant_{old}"}):
        result = await service.post(withdraw, json=stale)
        assert result.json()["status"] == "active"
    accepted = await recruiter.get(resume)
    assert accepted.status_code == 200, accepted.text
    assert calls == [old, new]
    assert (await service.get(f"/internal/v1/applications/by-grant/grant_{old}")).status_code == 404
    await service.post(withdraw, json={"grant_id": f"grant_{new}"})
    assert (await recruiter.get(resume)).status_code == 404
    assert calls == [old, new]


async def test_replacement_before_withdrawal_keeps_each_role_bound_to_its_grant(
    stack: Stack, factory: Factory
) -> None:
    service = await stack.as_service("kadr-intake")
    one = await factory.open_job(title="First role")
    two = await factory.open_job(title="Second role")
    suffix = secrets.token_hex(4)

    async def apply(job_id: str, ref: str) -> dict[str, str]:
        result = await service.post(
            "/internal/v1/intake/applications",
            json={
                "tenant_id": stack.org,
                "job_id": job_id,
                "source_type": "resana",
                "external_id": ref,
                "resana_application_id": ref,
                "resana_user_id": f"usr_{suffix}",
                "name": "Two Roles",
                "grant_id": f"grant_{ref}",
                "core_file_id": f"fil_{suffix}",
            },
        )
        assert result.status_code == 200, result.text
        return result.json()

    first = await apply(one["id"], f"old_{suffix}")
    parallel = await apply(two["id"], f"other_{suffix}")
    fresh = await apply(one["id"], f"new_{suffix}")
    assert first["application_id"] == fresh["application_id"] != parallel["application_id"]
    assert first["candidate_id"] == fresh["candidate_id"] == parallel["candidate_id"]
    stale = await service.post(
        f"/internal/v1/applications/{first['application_id']}/withdrawn",
        json={"grant_id": f"grant_old_{suffix}"},
    )
    assert stale.json()["status"] == "active"
    files = "/internal/v1/files/"
    assert (await service.get(files + first["file_id"])).status_code == 404
    for receipt, ref in [(fresh, "new"), (parallel, "other")]:
        file = await service.get(files + receipt["file_id"])
        assert file.json()["resana_application_id"] == f"{ref}_{suffix}"
