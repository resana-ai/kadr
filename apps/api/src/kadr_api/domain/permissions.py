from dataclasses import dataclass
from enum import IntEnum, StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    RECRUITER = "recruiter"
    HIRING_MANAGER = "hiring_manager"
    INTERVIEWER = "interviewer"
    VIEWER = "viewer"
    EMPLOYEE = "employee"


class Scope(IntEnum):
    NONE = 0
    ASSIGNED = 1
    TEAM = 2
    ALL = 3


class Action(StrEnum):
    SETTINGS_MANAGE = "settings.manage"
    BILLING_MANAGE = "billing.manage"
    JOB_VIEW = "job.view"
    CONTACT_VIEW = "candidate.contact.view"
    RESUME_VIEW = "candidate.resume.view"
    JOB_CREATE_DRAFT = "job.create_draft"
    JOB_MANAGE = "job.manage"
    APPLICATION_MOVE = "application.move"
    APPLICATION_REJECT = "application.reject"
    APPLICATION_HIRE = "application.hire"
    COLLABORATE = "application.collaborate"
    OFFER_MANAGE = "offer.manage"
    OFFER_AMOUNT_VIEW = "offer.amount.view"
    CANDIDATES_MERGE_IMPORT = "candidates.merge_import"
    IDENTITY_REVEAL = "identity.reveal"
    REPORTS_VIEW = "reports.view"
    REPORTS_FAIRNESS = "reports.fairness"
    EXPORT_CANDIDATES = "export.candidates"
    CAREERS_DRAFT = "careers.draft"
    CAREERS_PUBLISH = "careers.publish"
    PRIVACY_MANAGE = "privacy.manage"
    MESSAGE_SEND = "message.send"


A, T, S, N = Scope.ALL, Scope.TEAM, Scope.ASSIGNED, Scope.NONE

_MATRIX: dict[Action, tuple[Scope, Scope, Scope, Scope, Scope, Scope]] = {
    Action.SETTINGS_MANAGE: (A, A, N, N, N, N),
    Action.BILLING_MANAGE: (A, N, N, N, N, N),
    Action.JOB_VIEW: (A, A, T, T, S, T),
    Action.CONTACT_VIEW: (A, A, T, T, N, N),
    Action.RESUME_VIEW: (A, A, T, T, S, N),
    Action.JOB_CREATE_DRAFT: (A, A, A, A, N, N),
    Action.JOB_MANAGE: (A, A, T, N, N, N),
    Action.APPLICATION_MOVE: (A, A, T, T, N, N),
    Action.APPLICATION_REJECT: (A, A, T, N, N, N),
    Action.APPLICATION_HIRE: (A, A, T, N, N, N),
    Action.COLLABORATE: (A, A, T, T, S, N),
    Action.OFFER_MANAGE: (A, A, T, N, N, N),
    Action.OFFER_AMOUNT_VIEW: (A, A, T, N, N, N),
    Action.CANDIDATES_MERGE_IMPORT: (A, A, A, N, N, N),
    Action.IDENTITY_REVEAL: (A, A, T, T, N, N),
    Action.REPORTS_VIEW: (A, A, T, T, N, T),
    Action.REPORTS_FAIRNESS: (A, A, N, N, N, N),
    Action.EXPORT_CANDIDATES: (A, A, T, N, N, N),
    Action.CAREERS_DRAFT: (A, A, A, N, N, N),
    Action.CAREERS_PUBLISH: (A, A, N, N, N, N),
    Action.PRIVACY_MANAGE: (A, A, N, N, N, N),
    Action.MESSAGE_SEND: (A, A, T, N, N, N),
}

_ORDER = (
    Role.OWNER,
    Role.ADMIN,
    Role.RECRUITER,
    Role.HIRING_MANAGER,
    Role.INTERVIEWER,
    Role.VIEWER,
)


def scope_of(role: Role, action: Action, *, hm_can_reject: bool = False) -> Scope:
    if role == Role.EMPLOYEE:
        return Scope.NONE
    if action == Action.APPLICATION_REJECT and role == Role.HIRING_MANAGER and hm_can_reject:
        return Scope.TEAM
    return _MATRIX[action][_ORDER.index(role)]


@dataclass(frozen=True, slots=True)
class Subject:
    on_team: bool = False
    assigned: bool = False


def can(
    role: Role, action: Action, subject: Subject | None = None, *, hm_can_reject: bool = False
) -> bool:
    scope = scope_of(role, action, hm_can_reject=hm_can_reject)
    if scope == Scope.ALL:
        return True
    if scope == Scope.NONE or subject is None:
        return False
    if scope == Scope.TEAM:
        return subject.on_team
    return subject.assigned or subject.on_team


def at_least(role: Role, minimum: Role) -> bool:
    if role == Role.EMPLOYEE:
        return False
    return _ORDER.index(role) <= _ORDER.index(minimum)


def capabilities(role: Role, *, hm_can_reject: bool = False) -> dict[str, str]:
    return {a.value: scope_of(role, a, hm_can_reject=hm_can_reject).name.lower() for a in Action}


class TeamRole(StrEnum):
    OWNER_RECRUITER = "owner_recruiter"
    RECRUITER = "recruiter"
    HIRING_MANAGER = "hiring_manager"
    INTERVIEWER = "interviewer"
    COORDINATOR = "coordinator"
    APPROVER = "approver"
    VIEWER = "viewer"
