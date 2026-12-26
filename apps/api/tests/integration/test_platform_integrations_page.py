import re

import pytest
from api_harness import Stack
from hub_harness import BOT, Desk

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

LINK = re.compile(r"/integrations/services/([a-z]+_[0-9A-Z]{26})/check")


async def test_services_are_connected_checked_and_removed_on_the_org_page(
    desk: Desk, stack: Stack
) -> None:
    owner = stack.people["negar"].browser
    page = f"/orgs/{stack.org}/integrations"
    short = await owner.get("/integrations")
    assert short.status_code == 303
    assert short.headers["location"].endswith(page)
    shown = await owner.get(page)
    assert shown.status_code == 200, shown.text[:300]
    for text in ("Connected services", "Telegram", "LinkedIn", "Slack", "Messengers"):
        assert text in shown.text, text
    assert f'action="/orgs/{stack.org}/integrations/services/telegram"' in shown.text

    wrong = await stack.form(
        owner,
        page,
        f"{page}/services/telegram",
        {"bot_token": "999:BAD", "chat_id": "@diginow_jobs"},
    )
    assert wrong.status_code == 422, wrong.text[:300]
    assert 'role="alert"' in wrong.text or "alert" in wrong.text

    made = await stack.form(
        owner, page, f"{page}/services/telegram", {**BOT, "chat_id": "@diginow_jobs"}
    )
    assert made.status_code == 303, made.text[:300]
    assert "connected=1" in made.headers["location"]
    listed = (await owner.get(page)).text
    assert "resana_telegram_bot" in listed
    assert "123:GOOD" not in listed
    found = LINK.search(listed)
    assert found, listed[:500]
    connection = found.group(1)

    checked = await stack.form(owner, page, f"{page}/services/{connection}/check", {})
    assert checked.status_code == 303
    assert "checked=active" in checked.headers["location"]
    assert "The connection works." in (await owner.get(checked.headers["location"])).text

    oauth = await stack.form(
        owner,
        page,
        f"{page}/services/linkedin",
        {"client_id": "li-client", "client_secret": "li-secret"},
    )
    assert oauth.status_code == 303, oauth.text[:300]
    assert "client_id=li-client" in oauth.headers["location"]
    assert "li-secret" not in oauth.headers["location"]

    sara = stack.people["sara"].browser
    hers = (await sara.get(page)).text
    assert "resana_telegram_bot" in hers
    assert f"{page}/services/telegram" not in hers
    refused = await stack.form(sara, page, f"{page}/services/{connection}/check", {})
    assert refused.status_code == 403

    gone = await stack.form(owner, page, f"{page}/services/{connection}/remove", {})
    assert gone.status_code == 303
    assert "resana_telegram_bot" not in (await owner.get(page)).text
