import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.context import tenant_ctx
from kadr_api.domain.permissions import Action
from kadr_api.errors import ProblemError
from kadr_api.models import IdempotencyKey
from kadr_api.security import Principal, bearer, current_principal, require
from kadr_api.services import authz

AUTHORITY = "@kadr-job-authority"


def _hash(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class JobReceipt:
    principal: Principal
    key: str
    authority: str

    @classmethod
    async def resolve(cls, request: Request, key: str) -> JobReceipt:
        principal = await current_principal(
            request, await bearer(request), request.headers.get("x-resana-org")
        )
        await require("kadr.jobs:write")(principal)
        identity = _hash(
            request.method,
            request.url.path,
            principal.tenant,
            principal.sub,
            principal.actor_type,
            principal.agent_id,
            principal.client_id,
            key,
        )
        authority = _hash(principal.role, sorted(principal.scopes), principal.via_core)
        return cls(principal, "job:" + identity, authority)

    async def check_access(
        self, request: Request, session: AsyncSession, receipt: IdempotencyKey
    ) -> None:
        if receipt.key == self.key and receipt.headers.get(AUTHORITY) != self.authority:
            raise ProblemError(403, "forbidden", "Permissions changed since the original request")
        result = receipt.body
        if not isinstance(result, dict) or not isinstance(result.get("id"), str):
            raise ProblemError(409, "conflict", "Refresh your drafts to review the original job")
        ctx = await tenant_ctx(
            request, session, self.principal.tenant, request.app.state.platform, self.principal
        )
        authz.ensure_org_action(ctx, Action.JOB_CREATE_DRAFT)
        await authz.load_job(ctx, result["id"])

    async def legacy(
        self, session: AsyncSession, tenant: str, key: str, cutoff: datetime
    ) -> IdempotencyKey | None:
        legacy = await session.get(IdempotencyKey, (tenant, key), with_for_update=True)
        if legacy and legacy.created_at >= cutoff:
            return legacy
        return None
