import secrets

import httpx
import pytest
from api_harness import DOCX, Stack, make_resume

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

DESCRIPTION = "Own the warehouse analytics stack and help teams decide with data every week."


async def product(stack: Stack, org: str) -> httpx.AsyncClient:
    token = await stack.service_token("kadr")
    return httpx.AsyncClient(
        base_url=stack.platform_url,
        timeout=60,
        headers={"Authorization": f"Bearer {token}", "X-Resana-Org": org},
    )


async def test_products_list_jobs_with_validation(stack: Stack) -> None:
    external = f"ext_{secrets.token_hex(4)}"
    async with await product(stack, stack.org) as http:
        assert (await http.post("/platform/v1/jobs", json={"title": "No id"})).status_code == 422
        short = await http.post(
            "/platform/v1/jobs",
            json={"external_id": external, "title": "Analyst", "description": "Too short"},
        )
        assert short.status_code == 422
        odd = await http.post(
            "/platform/v1/jobs",
            json={
                "external_id": external,
                "title": "Analyst",
                "description": DESCRIPTION,
                "status": "archived",
            },
        )
        assert odd.status_code == 422
        body = {
            "external_id": external,
            "title": "Data Analyst",
            "title_en": "Data Analyst",
            "description": DESCRIPTION,
            "city": "Shiraz",
            "remote_type": "remote",
            "salary": {"min": 500_000_000, "max": 700_000_000, "visible": True},
            "skills": ["SQL", "dbt", "Looker"],
            "questions": [{"text": "Which BI tool do you prefer?"}, "not a question"],
        }
        res = await http.post("/platform/v1/jobs", json=body)
        assert res.status_code == 201, res.text
        job = res.json()
        assert job["status"] == "published"
        again = await http.post("/platform/v1/jobs", json={**body, "title": "Senior Data Analyst"})
        assert again.json()["id"] == job["id"]

        assert (
            await http.patch("/platform/v1/jobs/mjob_missing", json={"status": "paused"})
        ).status_code == 404
        assert (
            await http.patch(f"/platform/v1/jobs/{job['id']}", json={"status": "deleted"})
        ).status_code == 422
        paused = await http.patch(f"/platform/v1/jobs/{job['id']}", json={"status": "paused"})
        assert paused.json()["status"] == "paused"
        assert (
            await http.patch(f"/platform/v1/jobs/{job['id']}", json={"status": "published"})
        ).json()["status"] == "published"

        seeker = await stack.signup(
            "seeker", "Sima Seeker", email_address=f"sima.{stack.run_id}@candidate.example"
        )
        board = await seeker.browser.get(
            "/jobs", params={"q": "Senior Data", "remote": "remote", "city": "Shiraz"}
        )
        assert job["id"] in board.text
        assert (
            job["id"] not in (await seeker.browser.get("/jobs", params={"q": "Zebra keeper"})).text
        )
        page = await seeker.browser.get(f"/jobs/{job['id']}")
        assert "Which BI tool do you prefer?" in page.text
        assert "not a question" not in page.text
        assert (await seeker.browser.get("/jobs/mjob_missing")).status_code == 404

        csrf = await stack.page(seeker.browser, f"/jobs/{job['id']}")
        resume = make_resume("Sima Seeker", seeker.email, "09125550101", skills=("SQL", "dbt"))
        no_consent = await seeker.browser.post(
            f"/jobs/{job['id']}/apply",
            data={"csrf": csrf},
            files={"resume": ("sima.docx", resume, DOCX)},
        )
        assert no_consent.status_code == 422
        res = await seeker.browser.post(
            f"/jobs/{job['id']}/apply",
            data={"csrf": csrf, "consent": "yes", "q_0": "Looker"},
            files={"resume": ("sima.docx", resume, DOCX)},
        )
        assert res.status_code == 303, res.text[:300]
        twice = await seeker.browser.post(
            f"/jobs/{job['id']}/apply", data={"csrf": csrf, "consent": "yes", "use_saved": "yes"}
        )
        assert twice.status_code == 409

        closed = await http.patch(f"/platform/v1/jobs/{job['id']}", json={"status": "closed"})
        assert closed.json()["status"] == "closed"
        reopen = await http.patch(f"/platform/v1/jobs/{job['id']}", json={"status": "published"})
        assert reopen.status_code == 409
        late = await stack.signup(
            "late", "Late Seeker", email_address=f"late.{stack.run_id}@candidate.example"
        )
        csrf = await stack.page(late.browser, f"/jobs/{job['id']}")
        res = await late.browser.post(
            f"/jobs/{job['id']}/apply",
            data={"csrf": csrf, "consent": "yes"},
            files={
                "resume": ("late.docx", make_resume("Late Seeker", late.email, "09125550102"), DOCX)
            },
        )
        assert res.status_code == 409

        assert (await http.get("/platform/v1/applications/mapp_missing")).status_code == 404
        res = await http.post(
            "/platform/v1/applications/mapp_missing/status", json={"status": "interview"}
        )
        assert res.json() == {"changed": False}

    async with await product(stack, stack.other_org) as other:
        res = await other.post(
            "/platform/v1/jobs", json={**body, "external_id": f"ext_{secrets.token_hex(4)}"}
        )
        assert res.status_code == 403
        assert res.json()["code"] == "CORE_COMPANY_NOT_VERIFIED"
