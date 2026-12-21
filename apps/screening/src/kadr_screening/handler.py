import asyncio
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from kadr_common.events import CORE_TOPICS, INTERNAL_TOPICS, CloudEvent
from kadr_common.internal import InternalApiError, InternalClient, seg
from kadr_common.platform import Entitlements, PlatformClient, PlatformError
from kadr_screening.logic import (
    band_for,
    minimize,
    numbered_lines,
    quota_left,
    resolve_lines,
    verify_quotes,
)

log = structlog.get_logger(__name__)

TOPICS = ["kadr.application", INTERNAL_TOPICS["screening_requests"], CORE_TOPICS["entitlement"]]
EVIDENCE_PROMPT = "prompts/kadr/evidence_extractor"


@dataclass
class Pending:
    tenant: str
    first_seen: datetime
    attempts: int = 0
    next_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class Screening:
    platform: PlatformClient
    internal: InternalClient
    retry_interval: timedelta = timedelta(minutes=5)
    retry_window: timedelta = timedelta(hours=24)
    rescreen_per_minute: int = 60
    entitlement_ttl: float = 60.0
    _entitlements: dict[str, tuple[float, Entitlements]] = field(default_factory=dict)
    _reserved: dict[str, int] = field(default_factory=dict)
    pending_ai: dict[str, Pending] = field(default_factory=dict)
    _rescreen_window: dict[str, list[float]] = field(default_factory=dict)

    async def __call__(self, topic: str, event: CloudEvent) -> None:
        data = event.data
        if event.type == "kadr.application.received":
            await self.screen(data["application_id"], reason="new")
        elif topic == INTERNAL_TOPICS["screening_requests"] and data.get("command") == "screen":
            await self._throttle(event.tenantid or "")
            await self.screen(data["application_id"], reason=str(data.get("reason") or "rescreen"))
        elif event.type == "core.entitlement.changed" and event.tenantid:
            self._entitlements.pop(event.tenantid, None)
            await self.release_quota(event.tenantid)

    async def _throttle(self, tenant: str) -> None:
        window = self._rescreen_window.setdefault(tenant, [])
        now = time.monotonic()
        window[:] = [t for t in window if now - t < 60]
        if len(window) >= self.rescreen_per_minute:
            await asyncio.sleep(60 - (now - window[0]))
        window.append(time.monotonic())

    async def entitlements(self, tenant: str) -> Entitlements | None:
        hit = self._entitlements.get(tenant)
        if hit and time.monotonic() - hit[0] < self.entitlement_ttl:
            return hit[1]
        try:
            ent = await self.platform.entitlements(tenant)
        except PlatformError:
            return None
        self._entitlements[tenant] = (time.monotonic(), ent)
        self._reserved[tenant] = 0
        return ent

    async def release_quota(self, tenant: str) -> None:
        body = await self.internal.get(
            f"/tenants/{seg(tenant)}/pending-screening?status=pending_quota"
        )
        for app_id in body.get("items", []):
            outcome = await self.screen(app_id, reason="quota_released")
            if outcome == "pending_quota":
                break

    async def _post(self, app_id: str, payload: dict[str, Any]) -> None:
        await self.internal.post(f"/applications/{seg(app_id)}/screening-result", payload)

    async def screen(self, app_id: str, *, reason: str) -> str:
        try:
            data = await self.internal.get(f"/applications/{seg(app_id)}/screening-input")
        except InternalApiError as exc:
            if exc.status == 404:
                return "missing"
            raise
        tenant = data["tenant_id"]
        knockouts = data.get("knockout_flags") or []
        if reason == "new" and not data.get("auto_screen", True):
            await self._post(app_id, {"status": "skipped", "knockout_flags": knockouts})
            return "skipped"
        if not data.get("criteria_confirmed") or not data.get("criteria"):
            await self._post(app_id, {"status": "awaiting_criteria", "knockout_flags": knockouts})
            return "awaiting_criteria"
        if data.get("parse_status") == "pending":
            return "waiting_for_parse"
        ent = await self.entitlements(tenant)
        use_core = ent is None or ent.reserved is not None
        if ent is not None and not use_core:
            left = quota_left(ent.limits, ent.usage, self._reserved.get(tenant, 0))
            if left is not None and left <= 0:
                await self._post(app_id, {"status": "pending_quota", "knockout_flags": knockouts})
                return "pending_quota"
        pages = [str(p) for p in data.get("resume_pages") or []]
        minimized = minimize(pages, data.get("known_personal_values") or [])
        text = "\n".join(minimized)
        lines = numbered_lines(minimized)
        criteria = data["criteria"]
        reservation_id = None
        try:
            if use_core:
                reservation_id = await self.platform.reserve_screening(
                    tenant, key=f"screen:{app_id}:{data['criteria_version']}:{uuid.uuid4().hex}"
                )
            match = await self.platform.match_score(
                criteria=[
                    {"criterion_id": c["criterion_id"], "text": c["text"], "weight": c["weight"]}
                    for c in criteria
                ],
                text=text,
                org_id=tenant,
            )
            evidence = await self.platform.ai(
                EVIDENCE_PROMPT,
                {
                    "criteria": [
                        {"criterion_id": c["criterion_id"], "text": c["text"], "kind": c["kind"]}
                        for c in criteria
                    ],
                    "lines": lines,
                },
                org_id=tenant,
                locale=str(data.get("locale") or "en"),
            )
        except PlatformError as exc:
            if reservation_id:
                try:
                    await self.platform.release_screening(tenant, reservation_id)
                except PlatformError:
                    log.warning("screening.release_pending_expiry", application_id=app_id)
            elif exc.status == 402 and use_core:
                self.pending_ai.pop(app_id, None)
                await self._post(app_id, {"status": "pending_quota", "knockout_flags": knockouts})
                return "pending_quota"
            log.warning("screening.ai_unavailable", application_id=app_id, status=exc.status)
            self._schedule_retry(app_id, tenant)
            await self._post(app_id, {"status": "pending_ai", "knockout_flags": knockouts})
            return "pending_ai"
        resolved, unresolved = resolve_lines(evidence.output, lines)
        verified, unverified = verify_quotes(resolved, minimized)
        dropped = unresolved + unverified
        by_id = {item.get("criterion_id"): item for item in verified.get("criteria", [])}
        rows = []
        for c in criteria:
            item = by_id.get(c["criterion_id"], {})
            rows.append(
                {
                    "criterion_id": c["criterion_id"],
                    "text": c["text"],
                    "kind": c["kind"],
                    "weight": c["weight"],
                    "verdict": item.get("verdict", "unknown"),
                    "evidence": item.get("evidence", []),
                    "reasoning": item.get("reasoning"),
                }
            )
        scored = band_for(rows, len(text.strip()))
        await self._post(
            app_id,
            {
                "status": "done",
                **({"reservation_id": reservation_id} if reservation_id else {}),
                "criteria_version": data["criteria_version"],
                "criteria": rows,
                "knockouts": knockouts,
                "match_score": match.score,
                "band": scored.band,
                "model_version": evidence.model_version,
                "prompt_version": evidence.prompt_version,
                "dropped_quotes": dropped,
            },
        )
        self.pending_ai.pop(app_id, None)
        if not use_core:
            self._reserved[tenant] = self._reserved.get(tenant, 0) + 1
        return scored.band

    async def recover(self) -> int:
        body = await self.internal.get("/pending-screening?status=pending_ai")
        now = datetime.now(UTC)
        found = 0
        for item in body.get("items", []):
            if item["application_id"] not in self.pending_ai:
                self.pending_ai[item["application_id"]] = Pending(
                    tenant=item["tenant_id"], first_seen=now, next_at=now
                )
                found += 1
        if found:
            log.info("screening.recovered", count=found)
        return found

    def _schedule_retry(self, app_id: str, tenant: str) -> None:
        now = datetime.now(UTC)
        entry = self.pending_ai.get(app_id) or Pending(tenant=tenant, first_seen=now)
        entry.attempts += 1
        delay = min(self.retry_interval * (2 ** (entry.attempts - 1)), timedelta(hours=4))
        entry.next_at = now + delay
        self.pending_ai[app_id] = entry

    async def retry_pending(self, now: datetime | None = None) -> int:
        moment = now or datetime.now(UTC)
        done = 0
        for app_id, entry in list(self.pending_ai.items()):
            if entry.next_at > moment:
                continue
            if moment - entry.first_seen > self.retry_window:
                self.pending_ai.pop(app_id, None)
                log.warning("screening.gave_up", application_id=app_id)
                continue
            outcome = await self.screen(app_id, reason="retry")
            if outcome != "pending_ai":
                done += 1
        return done
