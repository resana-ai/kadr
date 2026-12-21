import asyncio
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog

from kadr_common.events import CORE_TOPICS, INTERNAL_TOPICS, CloudEvent
from kadr_common.internal import InternalApiError, InternalClient, seg
from kadr_common.platform import PlatformClient, PlatformError, PlatformUnavailableError

log = structlog.get_logger(__name__)

TOPICS = [
    INTERNAL_TOPICS["publication_commands"],
    INTERNAL_TOPICS["careers_cache"],
    "kadr.candidate",
    CORE_TOPICS["job"],
    CORE_TOPICS["companion"],
]
COMPANION = "companion"
EXTERNAL_MODES = ("resana", "own_channel", "api", COMPANION)
LIVE = ("published", "pending_review", "publishing", "queued", "scheduled", "failed")
COMPANION_EVENTS = ("core.companion.task_done", "core.companion.task_failed")
OPEN_TASKS = ("queued", "claimed", "running", "attention")
SYNC_EVERY = timedelta(hours=6)


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    moment = datetime.fromisoformat(str(value))
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _web(value: Any) -> str | None:
    text = str(value or "").strip()
    return text[:2000] if text.startswith(("https://", "http://")) else None


def channel_text(posting: dict[str, Any]) -> str:
    job = posting["job"]
    text = (posting.get("variant_text") or "").strip()
    if not text:
        lines = [f"استخدام: {job['title']}"]
        if job.get("city"):
            lines.append(f"📍 {job['city']}")
        text = "\n".join(lines)
    link = posting.get("tracking_url") or job.get("careers_url") or ""
    return f"{text}\n\n{link}".strip() if link and link not in text else text


def revalidation_signature(secret: str, timestamp: int, body: bytes) -> str:
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"t={timestamp},v1={digest.hexdigest()}"


@dataclass
class CareersCache:
    url: str | None
    secret: str
    http: httpx.AsyncClient | None = None

    async def revalidate(self, tags: list[str]) -> bool:
        if not self.url or not self.secret or not tags:
            return False
        body = json.dumps({"tags": tags}).encode()
        headers = {
            "Content-Type": "application/json",
            "Kadr-Signature": revalidation_signature(self.secret, int(time.time()), body),
        }
        try:
            if self.http is None:
                async with httpx.AsyncClient(timeout=10) as http:
                    res = await http.post(self.url, content=body, headers=headers)
            else:
                res = await self.http.post(self.url, content=body, headers=headers)
        except httpx.HTTPError as exc:
            log.warning("publisher.revalidate_failed", error=repr(exc))
            return False
        if res.status_code >= 300:
            log.warning("publisher.revalidate_rejected", status=res.status_code)
            return False
        return True


@dataclass
class Publisher:
    platform: PlatformClient
    internal: InternalClient
    attempts: int = 3
    backoff: float = 1.0
    careers: CareersCache = field(default_factory=lambda: CareersCache(None, ""))
    scheduled: dict[str, datetime] = field(default_factory=dict)

    async def __call__(self, topic: str, event: CloudEvent) -> None:
        data = event.data
        if topic == INTERNAL_TOPICS["publication_commands"]:
            await self.command(data)
        elif topic == INTERNAL_TOPICS["careers_cache"]:
            await self.revalidate_careers(str(data.get("tenant_id") or event.tenantid or ""))
        elif event.type == "kadr.candidate.hired":
            await self.on_hired(data["job_id"])
        elif event.type in ("core.job.closed", "core.job.rejected"):
            await self.on_core_closed(data["job_id"], event.type)
        elif event.type in COMPANION_EVENTS:
            await self.on_companion(str(event.tenantid or ""), data)

    async def revalidate_careers(self, tenant: str) -> bool:
        if not tenant or not self.careers.url:
            return False
        try:
            site = await self.internal.get(f"/tenants/{seg(tenant)}/careers-site")
        except InternalApiError as exc:
            if exc.status == 404:
                return False
            raise
        tags = [f"site:{site['slug']}"]
        if site.get("custom_domain"):
            tags.append(f"host:{site['custom_domain']}")
        return await self.careers.revalidate(tags)

    async def command(self, data: dict[str, Any]) -> None:
        match data.get("command"):
            case "publish":
                when = _parse_time(data.get("scheduled_at"))
                if when and when > datetime.now(UTC):
                    self.scheduled[data["publication_id"]] = when
                    return
                await self.publish(data["publication_id"])
            case "update":
                await self.update(data["publication_id"])
            case "remove":
                self.scheduled.pop(data["publication_id"], None)
                await self.remove(data["publication_id"])
            case "close_all":
                await self.close_all(data["job_id"])
            case "pause" | "resume":
                await self.pause_resume(data["job_id"], paused=data["command"] == "pause")
            case "refresh_stats":
                await self.refresh_stats()
            case "sync_applicants":
                await self.sync_applicants(data["publication_id"])
            case other:
                log.warning("publisher.unknown_command", command=other)

    async def _status(self, publication_id: str, **body: Any) -> None:
        await self.internal.post(
            f"/publications/{seg(publication_id)}/status",
            {k: v for k, v in body.items() if v is not None},
        )

    async def _with_retry(self, fn: Any) -> Any:
        for attempt in range(self.attempts):
            try:
                return await fn()
            except PlatformUnavailableError:
                if attempt == self.attempts - 1:
                    raise
                await asyncio.sleep(self.backoff * 2**attempt)
        return None

    async def _provider(self, tenant: str, connection_id: str | None, channel: str) -> str:
        if channel.startswith("own_channel") and connection_id:
            for conn in await self.platform.connections(tenant):
                if conn.id == connection_id:
                    return conn.provider
        return channel.split(":")[0]

    async def publish(self, publication_id: str) -> None:
        try:
            posting = await self.internal.get(f"/publications/{seg(publication_id)}")
        except InternalApiError as exc:
            if exc.status == 404:
                return
            raise
        if posting["mode"] not in EXTERNAL_MODES or posting["status"] in ("removed", "published"):
            return
        if posting["job"]["status"] not in ("open",):
            return
        tenant = posting["tenant_id"]
        if posting["mode"] == COMPANION:
            await self._companion_publish(posting)
            return
        await self._status(publication_id, status="publishing")
        try:
            if posting["mode"] == "resana":
                result = await self._with_retry(lambda: self._resana_upsert(tenant, posting))
                await self._status(
                    publication_id,
                    status="published" if result.get("status") == "published" else "pending_review",
                    url=result.get("url"),
                    external_ref=result.get("id"),
                    resana_job_id=result.get("id"),
                )
                return
            provider = await self._provider(
                tenant, posting.get("connection_id"), posting["channel"]
            )
            result = await self._with_retry(
                lambda: self.platform.connector(
                    tenant,
                    provider,
                    "post",
                    {
                        "text": channel_text(posting),
                        "title": posting["job"]["title"],
                        "url": posting.get("tracking_url"),
                        "connection_id": posting.get("connection_id"),
                    },
                    idempotency_key=f"post:{publication_id}",
                )
            )
            await self._status(
                publication_id,
                status="published"
                if result.get("status", "published") == "published"
                else "pending_review",
                url=result.get("url"),
                external_ref=result.get("external_ref"),
            )
        except PlatformError as exc:
            log.warning(
                "publisher.publish_failed", publication_id=publication_id, status=exc.status
            )
            await self._status(
                publication_id, status="failed", error=exc.detail or f"channel error {exc.status}"
            )

    async def _resana_upsert(self, tenant: str, posting: dict[str, Any]) -> dict[str, Any]:
        job = posting["job"]
        payload = {
            "external_id": posting["job_id"],
            "title": job["title"],
            "title_en": job.get("title_en"),
            "description_fa": job.get("description_fa") or "",
            "description_en": job.get("description_en"),
            "city": job.get("city"),
            "remote_type": job.get("remote_type"),
            "employment_type": job.get("employment_type"),
            **{k: job[k] for k in ("skills", "salary", "seniority") if k in job},
            "careers_url": job.get("careers_url"),
            "status": "paused" if job.get("status") == "paused" else "published",
        }
        if job.get("resana_job_id"):
            await self.platform.patch_resana_job(tenant, job["resana_job_id"], payload)
            return {"id": job["resana_job_id"], "status": "published"}
        return await self.platform.upsert_resana_job(tenant, payload)

    async def update(self, publication_id: str) -> None:
        posting = await self.internal.get(f"/publications/{seg(publication_id)}")
        if posting["status"] not in ("published", "pending_review") or not posting.get(
            "external_ref"
        ):
            return
        tenant = posting["tenant_id"]
        try:
            if posting["mode"] == "resana":
                await self._resana_upsert(tenant, posting)
            else:
                provider = await self._provider(
                    tenant, posting.get("connection_id"), posting["channel"]
                )
                await self.platform.connector(
                    tenant,
                    provider,
                    "update",
                    {"external_ref": posting["external_ref"], "text": channel_text(posting)},
                    idempotency_key=f"update:{publication_id}:{datetime.now(UTC):%Y%m%d%H%M}",
                )
        except PlatformError as exc:
            log.warning("publisher.update_failed", publication_id=publication_id, status=exc.status)

    async def remove(self, publication_id: str) -> None:
        posting = await self.internal.get(f"/publications/{seg(publication_id)}")
        await self._take_down(posting)

    async def _take_down(self, posting: dict[str, Any]) -> None:
        tenant = posting["tenant_id"]
        ref = posting.get("external_ref")
        if posting["mode"] == COMPANION:
            await self._companion_take_down(posting)
            return
        try:
            if ref and posting["mode"] == "resana":
                await self.platform.patch_resana_job(tenant, ref, {"status": "closed"})
            elif ref and posting["mode"] in ("own_channel", "api"):
                provider = await self._provider(
                    tenant, posting.get("connection_id"), posting["channel"]
                )
                await self.platform.connector(
                    tenant,
                    provider,
                    "remove",
                    {"external_ref": ref},
                    idempotency_key=f"remove:{posting['id']}",
                )
        except PlatformError as exc:
            if exc.status not in (404, 409):
                raise
        await self._status(posting["id"], status="removed")

    async def close_all(self, job_id: str) -> None:
        listing = await self.internal.get(f"/jobs/{seg(job_id)}/publications")
        for item in listing["items"]:
            self.scheduled.pop(item["id"], None)
            if item["mode"] in EXTERNAL_MODES and item["status"] in LIVE:
                await self._take_down(item)

    async def pause_resume(self, job_id: str, *, paused: bool) -> None:
        listing = await self.internal.get(f"/jobs/{seg(job_id)}/publications")
        for item in listing["items"]:
            if (
                item["mode"] == "resana"
                and item.get("external_ref")
                and item["status"] in ("published", "pending_review")
            ):
                try:
                    await self.platform.patch_resana_job(
                        item["tenant_id"],
                        item["external_ref"],
                        {"status": "paused" if paused else "published"},
                    )
                except PlatformError as exc:
                    log.warning(
                        "publisher.pause_failed", publication_id=item["id"], status=exc.status
                    )

    async def on_hired(self, job_id: str) -> None:
        job = await self.internal.get(f"/jobs/{seg(job_id)}")
        if job["hired_count"] >= job["headcount"]:
            await self.close_all(job_id)

    async def on_core_closed(self, resana_job_id: str, kind: str) -> None:
        try:
            found = await self.internal.get(f"/resana-jobs/{seg(resana_job_id)}")
        except InternalApiError as exc:
            if exc.status == 404:
                return
            raise
        listing = await self.internal.get(f"/jobs/{seg(found['job_id'])}/publications")
        for item in listing["items"]:
            if item["mode"] == "resana" and item["status"] in ("published", "pending_review"):
                if kind == "core.job.rejected":
                    await self._status(
                        item["id"], status="failed", error="Resana moderation rejected the posting"
                    )
                else:
                    await self._status(item["id"], status="removed")

    async def refresh_stats(self) -> int:
        listing = await self.internal.get(
            "/publications?mode=api,own_channel&status=published,pending_review"
        )
        refreshed = 0
        for item in listing["items"]:
            if not item.get("external_ref"):
                continue
            try:
                provider = await self._provider(
                    item["tenant_id"], item.get("connection_id"), item["channel"]
                )
                result = await self.platform.connector(
                    item["tenant_id"],
                    provider,
                    "status",
                    {"external_ref": item["external_ref"]},
                    idempotency_key=f"stats:{item['id']}:{datetime.now(UTC):%Y%m%d%H}",
                )
            except PlatformError as exc:
                log.info("publisher.stats_skipped", publication_id=item["id"], status=exc.status)
                continue
            status = result.get("status")
            await self._status(
                item["id"],
                status=status
                if status in ("published", "pending_review", "removed", "expired")
                else None,
                url=result.get("url"),
                stats=result.get("stats") or {},
            )
            refreshed += 1
        return refreshed

    async def run_due(self, now: datetime | None = None) -> int:
        moment = now or datetime.now(UTC)
        due = [pid for pid, when in self.scheduled.items() if when <= moment]
        for pid in due:
            self.scheduled.pop(pid, None)
            await self.publish(pid)
        return len(due)

    async def load_scheduled(self) -> None:
        listing = await self.internal.get(
            "/publications?mode=resana,api,own_channel,companion&status=scheduled,queued"
        )
        for item in listing["items"]:
            when = _parse_time(item.get("scheduled_at"))
            self.scheduled[item["id"]] = when or datetime.now(UTC)

    async def _open_tasks(self, tenant: str, publication_id: str) -> list[dict[str, Any]]:
        tasks = await self.platform.companion_tasks(tenant, ref=publication_id, open_only=True)
        return [t for t in tasks if t.get("status") in OPEN_TASKS]

    async def _companion_publish(self, posting: dict[str, Any]) -> None:
        publication_id = posting["id"]
        tenant = posting["tenant_id"]
        try:
            waiting = await self._open_tasks(tenant, publication_id)
            if any(t.get("kind") == "publish_job" for t in waiting):
                return
            board = posting.get("board") or {}
            label = posting.get("label") or posting["channel"]
            await self._with_retry(
                lambda: self.platform.companion_task(
                    tenant,
                    {
                        "provider": posting["channel"],
                        "kind": "publish_job",
                        "title": f"{posting['job']['title']} · {label}"[:200],
                        "ref": publication_id,
                        "payload": {"job": board, "publication_id": publication_id},
                        "idempotency_key": f"publish:{publication_id}:{posting.get('version', 0)}",
                    },
                )
            )
        except PlatformError as exc:
            log.warning(
                "publisher.companion_queue_failed",
                publication_id=publication_id,
                status=exc.status,
            )
            await self._status(
                publication_id,
                status="failed",
                error=exc.detail or f"the browser companion could not take the task ({exc.status})",
            )
            return
        await self._status(publication_id, status="publishing")

    async def _companion_take_down(self, posting: dict[str, Any]) -> None:
        publication_id = posting["id"]
        tenant = posting["tenant_id"]
        try:
            for task in await self._open_tasks(tenant, publication_id):
                await self.platform.companion_cancel(tenant, task["id"])
        except PlatformError as exc:
            log.info(
                "publisher.companion_cancel_skipped",
                publication_id=publication_id,
                status=exc.status,
            )
        links = posting.get("links") or {}
        manage = links.get("manage_url") or posting.get("url")
        if not manage:
            await self._status(publication_id, status="removed")
            return
        try:
            await self._with_retry(
                lambda: self.platform.companion_task(
                    tenant,
                    {
                        "provider": posting["channel"],
                        "kind": "remove_job",
                        "title": f"{posting.get('label') or posting['channel']}: close the ad"[
                            :200
                        ],
                        "ref": publication_id,
                        "payload": {
                            "url": manage,
                            "external_ref": posting.get("external_ref"),
                            "publication_id": publication_id,
                        },
                        "idempotency_key": f"remove:{publication_id}",
                    },
                )
            )
        except PlatformError as exc:
            log.warning(
                "publisher.companion_remove_failed",
                publication_id=publication_id,
                status=exc.status,
            )
            await self._status(
                publication_id,
                error=f"close the ad on {posting.get('label') or posting['channel']} yourself; "
                "the browser companion could not take the task",
            )
            return
        await self._status(
            publication_id,
            error=f"waiting for a paired browser to close the ad on "
            f"{posting.get('label') or posting['channel']}",
        )

    async def sync_applicants(self, publication_id: str, *, hour: str | None = None) -> bool:
        try:
            posting = await self.internal.get(f"/publications/{seg(publication_id)}")
        except InternalApiError as exc:
            if exc.status == 404:
                return False
            raise
        links = posting.get("links") or {}
        url = links.get("applicants_url")
        if posting["mode"] != COMPANION or posting["status"] != "published" or not url:
            return False
        tenant = posting["tenant_id"]
        key = f"sync:{publication_id}:{hour or datetime.now(UTC).strftime('%Y%m%d%H%M')}"
        try:
            waiting = await self._open_tasks(tenant, publication_id)
            if any(t.get("kind") == "sync_applicants" for t in waiting):
                return False
            await self.platform.companion_task(
                tenant,
                {
                    "provider": posting["channel"],
                    "kind": "sync_applicants",
                    "title": f"{posting['job']['title']} · {posting.get('label') or posting['channel']}: applicants"[
                        :200
                    ],
                    "ref": publication_id,
                    "payload": {"url": url, "publication_id": publication_id},
                    "idempotency_key": key,
                    "ttl_hours": 12,
                },
            )
        except PlatformError as exc:
            log.info(
                "publisher.companion_sync_skipped", publication_id=publication_id, status=exc.status
            )
            return False
        return True

    async def sync_due(self, now: datetime | None = None) -> int:
        moment = now or datetime.now(UTC)
        listing = await self.internal.get("/publications?mode=companion&status=published")
        queued = 0
        for item in listing["items"]:
            if not (item.get("links") or {}).get("applicants_url"):
                continue
            last = _parse_time(item.get("synced_at"))
            if last and moment - last < SYNC_EVERY:
                continue
            if await self.sync_applicants(item["id"], hour=moment.strftime("%Y%m%d%H")):
                queued += 1
        return queued

    async def on_companion(self, tenant: str, data: dict[str, Any]) -> None:
        if data.get("product") != "kadr" or not data.get("ref") or not tenant:
            return
        publication_id = str(data["ref"])
        try:
            task = await self.platform.companion_get(tenant, str(data["task_id"]))
        except PlatformError as exc:
            if exc.status == 404:
                return
            raise
        kind = task.get("kind")
        done = task.get("status") == "done"
        result = task.get("result") or {}
        try:
            if kind == "publish_job":
                if done:
                    url = _web(result.get("url"))
                    links = {
                        key: found
                        for key in ("manage_url", "applicants_url")
                        if (found := _web(result.get(key)))
                    }
                    await self._status(
                        publication_id,
                        status="published",
                        url=url,
                        external_ref=(str(result.get("external_ref") or "") or url or "")[:200]
                        or None,
                        links=links or None,
                    )
                else:
                    await self._status(
                        publication_id,
                        status="failed",
                        error=task.get("error") or "the browser companion could not post the ad",
                    )
            elif kind == "remove_job":
                if done:
                    await self._status(publication_id, status="removed")
                else:
                    await self._status(
                        publication_id,
                        error=task.get("error")
                        or "the board did not confirm that the ad is closed",
                    )
            elif kind == "sync_applicants" and done:
                people = [p for p in result.get("applicants") or [] if isinstance(p, dict)]
                await self.internal.post(
                    f"/publications/{seg(publication_id)}/applicants", {"applicants": people[:200]}
                )
        except InternalApiError as exc:
            if exc.status >= 500:
                raise
            log.warning(
                "publisher.companion_result_refused",
                publication_id=publication_id,
                kind=kind,
                status=exc.status,
            )
