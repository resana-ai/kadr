from typing import Any

import httpx
import pytest
from api_harness import CSRF, Stack
from test_copilot import _core
from test_exports import _export, _register

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_a_company_brands_every_product_and_sets_its_formats(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    owner = await _core(stack, "negar")
    recruiter = await _core(stack, "sara")
    public = httpx.AsyncClient(base_url=stack.platform_url)
    plain = await public.get(f"/platform/v1/public/orgs/{stack.org}/appearance")
    assert plain.status_code == 200
    assert plain.headers["cache-control"] == "public, max-age=300"
    try:
        refused = await recruiter.put(
            f"/platform/v1/orgs/{stack.org}/workspace", json={"apply_brand": True}
        )
        assert refused.status_code == 403
        bad = await owner.put(
            f"/platform/v1/orgs/{stack.org}/workspace", json={"brand_color": "teal"}
        )
        assert bad.status_code == 422
        odd = await owner.put(
            f"/platform/v1/orgs/{stack.org}/workspace", json={"week_start": "friday"}
        )
        assert odd.status_code == 422
        saved = await owner.put(
            f"/platform/v1/orgs/{stack.org}/workspace",
            json={"brand_color": "#0f766e", "apply_brand": True, "calendar": "gregorian"},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["preferences"]["calendar"] == "gregorian"
        look = (await public.get(f"/platform/v1/public/orgs/{stack.org}/appearance")).json()
        assert look["brand_color"] == "#0F766E"
        assert look["apply_brand"] is True
        assert look["tokens"]["light"]["accent_strong"] == "#0F766E"
        assert look["tokens"]["dark"]["accent_fg"].startswith("#")
        assert look["preferences"]["calendar"] == "gregorian"
        seen = (await recruiter.get(f"/platform/v1/orgs/{stack.org}/workspace")).json()
        assert seen["preferences"]["apply_brand"] is True
        assert "#0F766E" in seen["presets"]

        await _register(stack, platform_env)
        job = await _export(recruiter, dataset="fori.list_jobs", format="csv", locale="fa")
        assert job["options"] == {"locale": "fa", "calendar": "gregorian"}

        missing = await public.get("/platform/v1/public/orgs/org_missing/appearance")
        assert missing.status_code == 404
    finally:
        await owner.put(
            f"/platform/v1/orgs/{stack.org}/workspace",
            json={"apply_brand": False, "calendar": "jalali"},
        )
        await public.aclose()


async def test_owners_change_the_workspace_on_its_page(stack: Stack) -> None:
    browser = stack.people["negar"].browser
    page = await browser.get(f"/orgs/{stack.org}/workspace?lang=en")
    assert page.status_code == 200, page.text[:300]
    assert "Use our brand color in every product" in page.text
    csrf = CSRF.search(page.text)
    assert csrf
    saved = await browser.post(
        f"/orgs/{stack.org}/workspace",
        data={
            "csrf": csrf.group(1),
            "brand_color": "#B45309",
            "apply_brand": "1",
            "locale": "fa",
            "calendar": "jalali",
            "week_start": "saturday",
            "digits": "persian",
            "density": "compact",
        },
    )
    assert saved.status_code in (302, 303), saved.text[:300]
    again = await browser.get(f"/orgs/{stack.org}/workspace?lang=en")
    assert 'value="#B45309"' in again.text
    assert 'value="compact" selected' in again.text
    wrong = await browser.post(
        f"/orgs/{stack.org}/workspace",
        data={"csrf": CSRF.search(again.text).group(1), "brand_color": "nope", "apply_brand": "1"},
    )
    assert wrong.status_code == 422
    async with httpx.AsyncClient(base_url=stack.platform_url) as public:
        look = (await public.get(f"/platform/v1/public/orgs/{stack.org}/appearance")).json()
    assert look["tokens"]["light"]["accent"] is not None
    assert look["preferences"]["density"] == "compact"
    reset = await browser.post(
        f"/orgs/{stack.org}/workspace",
        data={
            "csrf": CSRF.search(again.text).group(1),
            "brand_color": "",
            "density": "comfortable",
        },
    )
    assert reset.status_code in (302, 303)
