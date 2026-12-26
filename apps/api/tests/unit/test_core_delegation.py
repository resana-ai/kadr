import pytest

from kadr_api.errors import ProblemError
from kadr_api.security import ensure_human, principal_from_claims


def test_exchanged_tokens_cannot_change_org_or_act_as_humans() -> None:
    claims = {
        "sub": "u",
        "org_id": "org_1",
        "resana_actor": "user",
        "token_type": "exchanged",
        "act": {"sub": "resana-core", "agent": "copilot"},
    }
    principal = principal_from_claims(claims, "token", None)
    assert principal.agent_id == "copilot"
    assert principal.tenant == "org_1"
    with pytest.raises(ProblemError):
        ensure_human(principal)
    with pytest.raises(ProblemError):
        principal_from_claims(claims, "token", "org_2")
