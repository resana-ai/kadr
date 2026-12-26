import pytest

from kadr_api.domain.permissions import (
    Action,
    Role,
    Scope,
    Subject,
    TeamRole,
    at_least,
    can,
    capabilities,
    scope_of,
)


def test_owner_and_admin_reach_everything_except_billing() -> None:
    for action in Action:
        assert can(Role.OWNER, action)
    assert not can(Role.ADMIN, Action.BILLING_MANAGE)
    assert can(Role.ADMIN, Action.SETTINGS_MANAGE)


def test_recruiter_is_scoped_to_hiring_team() -> None:
    assert scope_of(Role.RECRUITER, Action.APPLICATION_MOVE) == Scope.TEAM
    assert can(Role.RECRUITER, Action.APPLICATION_MOVE, Subject(on_team=True))
    assert not can(Role.RECRUITER, Action.APPLICATION_MOVE, Subject(on_team=False))
    assert not can(Role.RECRUITER, Action.APPLICATION_MOVE)


def test_hiring_manager_rejects_only_when_org_allows() -> None:
    team = Subject(on_team=True)
    assert not can(Role.HIRING_MANAGER, Action.APPLICATION_REJECT, team)
    assert can(Role.HIRING_MANAGER, Action.APPLICATION_REJECT, team, hm_can_reject=True)
    assert not can(Role.RECRUITER, Action.APPLICATION_REJECT, Subject(), hm_can_reject=True)


def test_interviewer_sees_only_assigned_candidates() -> None:
    assert scope_of(Role.INTERVIEWER, Action.RESUME_VIEW) == Scope.ASSIGNED
    assert can(Role.INTERVIEWER, Action.RESUME_VIEW, Subject(assigned=True))
    assert not can(Role.INTERVIEWER, Action.RESUME_VIEW, Subject())
    assert not can(Role.INTERVIEWER, Action.CONTACT_VIEW, Subject(assigned=True))


def test_viewer_and_employee_cannot_act() -> None:
    for action in (Action.APPLICATION_MOVE, Action.APPLICATION_REJECT, Action.OFFER_MANAGE):
        assert not can(Role.VIEWER, action, Subject(on_team=True, assigned=True))
    for action in Action:
        assert scope_of(Role.EMPLOYEE, action) == Scope.NONE


def test_hire_never_reaches_hiring_managers_or_interviewers() -> None:
    for role in (Role.INTERVIEWER, Role.VIEWER, Role.HIRING_MANAGER):
        assert not can(role, Action.APPLICATION_HIRE, Subject(on_team=True, assigned=True))


@pytest.mark.parametrize(
    ("role", "minimum", "expected"),
    [
        (Role.OWNER, Role.ADMIN, True),
        (Role.ADMIN, Role.ADMIN, True),
        (Role.RECRUITER, Role.ADMIN, False),
        (Role.VIEWER, Role.INTERVIEWER, False),
        (Role.EMPLOYEE, Role.VIEWER, False),
    ],
)
def test_at_least(role: Role, minimum: Role, expected: bool) -> None:
    assert at_least(role, minimum) is expected


def test_capabilities_cover_every_action() -> None:
    caps = capabilities(Role.HIRING_MANAGER)
    assert set(caps) == {a.value for a in Action}
    assert caps["application.reject"] == "none"
    assert capabilities(Role.HIRING_MANAGER, hm_can_reject=True)["application.reject"] == "team"


def test_team_roles_are_stable_strings() -> None:
    assert TeamRole.OWNER_RECRUITER == "owner_recruiter"
    assert {r.value for r in TeamRole} >= {"recruiter", "hiring_manager", "interviewer"}
