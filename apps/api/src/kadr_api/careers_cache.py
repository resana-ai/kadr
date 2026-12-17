from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from kadr_api.context import SOURCE
from kadr_api.domain.lifecycle import PostingMode
from kadr_api.models import ApplicationForm, CareersSite, Job, JobPosting, Outbox
from kadr_common.events import internal_command

PUBLIC_JOB_FIELDS = (
    "title",
    "title_en",
    "slug",
    "status",
    "description_fa",
    "description_en",
    "city",
    "remote_type",
    "employment_type",
    "department_id",
    "location_id",
    "salary_min",
    "salary_max",
    "salary_visible",
    "confidential",
    "headcount",
)


class KadrSession(Session):
    pass


def _changed(obj: Any, fields: tuple[str, ...]) -> bool:
    state = inspect(obj)
    return any(state.attrs[name].history.has_changes() for name in fields)


def touched_tenants(session: Session) -> set[str]:
    tenants: set[str] = set()
    for obj in (*session.new, *session.deleted):
        if isinstance(obj, (CareersSite, Job)) or (
            isinstance(obj, JobPosting) and obj.mode == PostingMode.CAREERS
        ):
            tenants.add(obj.tenant_id)
    for obj in session.dirty:
        if (
            (isinstance(obj, (CareersSite, ApplicationForm)) and session.is_modified(obj))
            or (isinstance(obj, Job) and _changed(obj, PUBLIC_JOB_FIELDS))
            or (
                isinstance(obj, JobPosting)
                and obj.mode == PostingMode.CAREERS
                and _changed(obj, ("status",))
            )
        ):
            tenants.add(obj.tenant_id)
    return tenants


@event.listens_for(KadrSession, "before_flush")
def queue_revalidation(session: Session, flush_context: Any, instances: Any) -> None:
    queued: set[str] = session.info.setdefault("careers_revalidation", set())
    for tenant in touched_tenants(session) - queued:
        topic, key, command = internal_command(
            "careers_cache",
            source=SOURCE,
            tenant_id=tenant,
            key=tenant,
            data={"command": "revalidate", "tenant_id": tenant},
        )
        session.add(
            Outbox(
                id=command.id, tenant_id=tenant, topic=topic, key=key, payload=command.to_bytes()
            )
        )
        queued.add(tenant)


@event.listens_for(KadrSession, "after_commit")
@event.listens_for(KadrSession, "after_rollback")
def reset_queue(session: Session) -> None:
    session.info.pop("careers_revalidation", None)
