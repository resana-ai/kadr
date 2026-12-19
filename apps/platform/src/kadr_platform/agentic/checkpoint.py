import asyncio
import time
from typing import Any

import structlog
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import make_url

from kadr_platform.db import SCHEMA

log = structlog.get_logger(__name__)

POOL_SIZE = 6
CONNECT_SECONDS = 10.0
RETRY_SECONDS = 60.0


def conninfo(url: str) -> str:
    parsed = make_url(url)
    extra: dict[str, Any] = {}
    mode = parsed.query.get("sslmode") or parsed.query.get("ssl")
    if isinstance(mode, str) and mode:
        extra["sslmode"] = "require" if mode in ("true", "1") else mode
    return make_conninfo(
        host=parsed.host or "localhost",
        port=parsed.port or 5432,
        user=parsed.username or "",
        password=parsed.password or "",
        dbname=parsed.database or "",
        options=f"-c search_path={SCHEMA}",
        **extra,
    )


class Checkpoints:
    def __init__(self, url: str, kind: str = "postgres") -> None:
        self._url = url
        self.kind = kind
        self.graphs: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._pool: AsyncConnectionPool[Any] | None = None
        self._saver: BaseCheckpointSaver[str] | None = None
        self._retry_at = 0.0

    @property
    def durable(self) -> bool:
        return self._pool is not None

    def _settled(self) -> bool:
        if self._saver is None:
            return False
        return self.durable or self.kind != "postgres" or time.monotonic() < self._retry_at

    async def _postgres(self) -> tuple[AsyncConnectionPool[Any], BaseCheckpointSaver[str]]:
        pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
            conninfo(self._url),
            min_size=1,
            max_size=POOL_SIZE,
            open=False,
            timeout=CONNECT_SECONDS,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        try:
            await pool.open(wait=True, timeout=CONNECT_SECONDS)
            saver = AsyncPostgresSaver(pool)
            await saver.setup()
        except Exception:
            await pool.close()
            raise
        return pool, saver

    async def saver(self) -> BaseCheckpointSaver[str]:
        if self._saver is not None and self._settled():
            return self._saver
        async with self._lock:
            if self._saver is not None and self._settled():
                return self._saver
            if self.kind == "postgres":
                try:
                    self._pool, self._saver = await self._postgres()
                    self.graphs.clear()
                except Exception:
                    log.exception("copilot.checkpointer_unavailable", retry_in=RETRY_SECONDS)
                    self._retry_at = time.monotonic() + RETRY_SECONDS
            if self._saver is None:
                self._saver = InMemorySaver()
            return self._saver

    async def forget(self, thread: str) -> None:
        saver = await self.saver()
        await saver.adelete_thread(thread)

    async def close(self) -> None:
        pool, self._pool, self._saver = self._pool, None, None
        self.graphs.clear()
        if pool is not None:
            await pool.close()
