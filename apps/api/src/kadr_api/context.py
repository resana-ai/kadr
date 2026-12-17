from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.db import bind_tenant, bypass_rls
from kadr_api.domain.notifications import Text
from kadr_api.models import Activity, AuditEvent, Outbox
from kadr_api.security import Authed, Principal
from kadr_api.settings import Settings, get_settings
from kadr_common.events import CloudEvent, internal_command, public_event
from kadr_common.ids import new_id
from kadr_common.platform import PlatformClient

SOURCE = "//kadr.resana.ai/kadr-api"
NOTIFICATIONS_TOPIC = "kadr-int.notifications"


@dataclass
class Ctx:
    session: AsyncSession
    principal: Principal
    settings: Settings
    platform: PlatformClient
    request: Request | None = None
    now: datetime = field(default_factory=lambda: datetime.now(UTC))
    live: list[dict[str, Any]] = field(default_factory=list)
    cache: dict[str, Any] = field(default_factory=dict)

    @property
    def tenant(self) -> str:
        return self.principal.tenant

    @property
    def locale(self) -> str:
        if self.request is None:
            return "en"
        lang = self.request.headers.get("accept-language", "en").lower()
        return "fa" if lang.startswith("fa") else "en"

    def emit(self, event_type: str, data: dict[str, Any]) -> CloudEvent:
        topic, key, event = public_event(
            event_type, source=SOURCE, tenant_id=self.tenant, data=data
        )
        self.session.add(
            Outbox(
                id=event.id, tenant_id=self.tenant, topic=topic, key=key, payload=event.to_bytes()
            )
        )
        return event

    def command(self, kind: str, key: str, data: dict[str, Any]) -> CloudEvent:
        topic, key, event = internal_command(
            kind, source=SOURCE, tenant_id=self.tenant, key=key, data=data
        )
        self.session.add(
            Outbox(
                id=event.id, tenant_id=self.tenant, topic=topic, key=key, payload=event.to_bytes()
            )
        )
        return event

    def notify(
        self,
        user_ids: list[str],
        kind: str,
        title: Text | str,
        body: Text | str = "",
        link: str | None = None,
        *,
        interview: dict[str, str | int] | None = None,
    ) -> None:
        changes_booking = interview is not None and kind != "interview_assigned"
        targets = sorted(
            {u for u in user_ids if u and (changes_booking or u != self.principal.sub)}
        )
        if not targets:
            return
        event = CloudEvent(
            source=SOURCE,
            type=f"{NOTIFICATIONS_TOPIC}.{kind}",
            subject=kind,
            tenantid=self.tenant,
            data={
                "user_ids": targets,
                "kind": kind,
                "title": title,
                "body": {k: v[:200] for k, v in body.items()}
                if isinstance(body, dict)
                else body[:200],
                "link": link,
                **({"interview": interview} if interview else {}),
            },
        )
        self.session.add(
            Outbox(
                id=event.id,
                tenant_id=self.tenant,
                topic=NOTIFICATIONS_TOPIC,
                key=kind,
                payload=event.to_bytes(),
            )
        )

    def push_live(self, kind: str, **data: Any) -> None:
        self.live.append({"kind": kind, **data})
        if self.request is not None:
            bucket: list[dict[str, Any]] = getattr(self.request.state, "live", [])
            bucket.append({"kind": kind, **data})
            self.request.state.live = bucket

    def activity(
        self,
        kind: str,
        *,
        application_id: str | None = None,
        job_id: str | None = None,
        ref: str | None = None,
        meta: dict[str, Any] | None = None,
        actor: dict[str, str] | None = None,
    ) -> Activity:
        who = actor or self.principal.actor
        row = Activity(
            id=new_id("act"),
            tenant_id=self.tenant,
            application_id=application_id,
            job_id=job_id,
            kind=kind,
            actor_type=who["type"],
            actor_id=who["id"],
            ref=ref,
            meta=meta or {},
            at=self.now,
        )
        self.session.add(row)
        return row

    def audit(self, action: str, subject: str, meta: dict[str, Any] | None = None) -> None:
        self.session.add(
            AuditEvent(
                id=new_id("evt"),
                tenant_id=self.tenant,
                actor_type=self.principal.actor_type,
                actor_id=self.principal.agent_id or self.principal.sub,
                action=action,
                subject=subject,
                meta=meta or {},
                at=self.now,
            )
        )


def after_commit(request: Request, tenant_id: str | None) -> None:
    if tenant_id and getattr(request.state, "provisioned_org", None) == tenant_id:
        request.app.state.known_orgs.add(tenant_id)
    relay = getattr(request.app.state, "relay", None)
    if relay is not None:
        relay.wake()
    live: list[dict[str, Any]] = getattr(request.state, "live", [])
    if live and tenant_id:
        for item in live:
            request.app.state.broadcaster.publish(tenant_id, item)
        request.state.live = []


@dataclass
class ReceiptTransaction:
    session: AsyncSession
    notify: Callable[[], None] | None = None


@asynccontextmanager
async def _request_session(
    request: Request, principal: Principal | None = None
) -> AsyncIterator[AsyncSession]:
    def notify() -> None:
        tenant = principal.org_id if principal else getattr(request.state, "tenant_id", None)
        after_commit(request, tenant)

    receipt: ReceiptTransaction | None = getattr(request.state, "receipt", None)
    if receipt is None:
        async with request.app.state.sessionmaker() as session, session.begin():
            yield session
        notify()
        return

    try:
        yield receipt.session
        await receipt.session.flush()
    except BaseException:
        await receipt.session.rollback()
        raise
    receipt.notify = notify


async def _tenant_session(request: Request, principal: Authed) -> AsyncIterator[AsyncSession]:
    async with _request_session(request, principal) as session:
        if principal.org_id:
            await bind_tenant(session, principal.org_id)
        elif principal.actor_type == "service":
            await bypass_rls(session)
        yield session


TenantSession = Annotated[AsyncSession, Depends(_tenant_session, scope="function")]


async def get_ctx(request: Request, principal: Authed, session: TenantSession) -> Ctx:
    ctx = Ctx(
        session=session,
        principal=principal,
        settings=get_settings(),
        platform=request.app.state.platform,
        request=request,
    )
    known: set[str] = request.app.state.known_orgs
    if principal.org_id and principal.org_id not in known:
        from kadr_api.services.org import ensure_org

        await ensure_org(ctx)
        await session.flush()
        request.state.provisioned_org = principal.org_id
    return ctx


CtxDep = Annotated[Ctx, Depends(get_ctx)]


async def _public_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with _request_session(request) as session:
        await bypass_rls(session)
        yield session


PublicSession = Annotated[AsyncSession, Depends(_public_session, scope="function")]


def system_principal(tenant_id: str, sub: str = "kadr-api") -> Principal:
    return Principal(sub=sub, actor_type="service", scopes=frozenset(), org_id=tenant_id, token="")


async def tenant_ctx(
    request: Request | None,
    session: AsyncSession,
    tenant_id: str,
    platform: PlatformClient,
    principal: Principal | None = None,
) -> Ctx:
    await bind_tenant(session, tenant_id)
    if request is not None:
        request.state.tenant_id = tenant_id
    return Ctx(
        session=session,
        principal=principal or system_principal(tenant_id),
        settings=get_settings(),
        platform=platform,
        request=request,
    )
