from typing import Any

import pytest

from kadr_common.events import CORE_TOPICS, CloudEvent
from kadr_common.internal import InternalApiError
from kadr_intake.handler import TOPICS, Intake

pytestmark = pytest.mark.anyio


class Internal:
    def __init__(self, known: str) -> None:
        self.known = known
        self.posts: list[str] = []

    async def get(self, path: str) -> dict[str, Any]:
        if path != self.known:
            raise InternalApiError(404, {})
        return {"application_id": "app_1", "tenant_id": "org_1"}

    async def post(self, path: str, json: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.posts.append(path)
        return {}


async def revoke(internal: Internal, grant: str, product: str) -> None:
    event = CloudEvent(
        source="core",
        type="core.consent.revoked",
        tenantid="org_1",
        data={"grant_id": grant, "product": product},
    )
    await Intake(None, internal, None)("core.consent", event)


async def test_a_withdrawn_consent_ends_the_application() -> None:
    assert CORE_TOPICS["consent"] in TOPICS
    internal = Internal("/applications/by-grant/grt_1")
    await revoke(internal, "grt_1", "core")
    assert internal.posts == ["/applications/app_1/withdrawn"]


async def test_other_consents_change_nothing() -> None:
    internal = Internal("/applications/by-grant/grt_1")
    await revoke(internal, "grt_2", "core")
    await revoke(internal, "grt_1", "vaght")
    assert internal.posts == []


@pytest.mark.parametrize(
    ("product", "purpose"),
    [("jooya", "application"), ("moaref", "referral"), ("moaref", "moaref.referral")],
)
async def test_partner_grant_only_withdraws_the_intended_application(
    product: str, purpose: str
) -> None:
    internal = Internal("/applications/by-grant/grt_1")
    intake = Intake(None, internal, None)
    event = CloudEvent(
        source="core",
        type="core.consent.revoked",
        tenantid="org_1",
        data={"grant_id": "grt_1", "product": product, "purpose": purpose},
    )
    await intake("core.consent", event.model_copy(update={"tenantid": "org_2"}))
    await intake("core.consent", event.model_copy(update={"tenantid": None}))
    await intake("core.application", event)
    await intake(
        "core.consent", event.model_copy(update={"data": {**event.data, "purpose": "other"}})
    )
    assert internal.posts == []
    await intake("core.consent", event)
    assert internal.posts == ["/applications/app_1/withdrawn"]


async def test_a_foreign_revocation_cannot_withdraw_another_companys_application() -> None:
    internal = Internal("/applications/by-grant/grt_1")
    event = CloudEvent(
        source="core",
        type="core.consent.revoked",
        tenantid="org_2",
        data={"grant_id": "grt_1", "product": "kadr"},
    )
    await Intake(None, internal, None)("core.consent", event)
    assert internal.posts == []


async def test_data_requests_checked_before_internal_call() -> None:
    internal = Internal("/dsr")
    intake = Intake(None, internal, None)

    async def send(**changes: Any) -> None:
        data = {
            "dsr_id": "dsrr_1",
            "kind": "delete",
            "products": ["kadr"],
            "subject": {"phones": ["+989120000001"]},
            **changes,
        }
        event = CloudEvent(source="core", type="core.dsr.requested", data=data)
        await intake(CORE_TOPICS["dsr"], event)

    for products in ([], ["other"], "kadr", ["kadr", 2], None):
        await send(products=products)
    await send(product="other")
    for bad in (None, "", 1, "../x", "a/b", "a%23", "x:x", "a" * 65):
        with pytest.raises(ValueError, match="request identifier"):
            await send(dsr_id=bad)
    with pytest.raises(ValueError, match="request contacts"):
        await send(subject={"phones": "1234"})
    with pytest.raises(ValueError, match="request kind"):
        await send(kind="other")
    assert internal.posts == []
    await send()
    await send(kind="access", dsr_id="legacy-id.2")
    assert internal.posts == ["/dsr", "/dsr"]
