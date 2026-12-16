from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kadr_api.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class TenantMixin:
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow
    )


class VersionMixin:
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    def bump(self) -> None:
        self.version = (self.version or 0) + 1


def jsonb(default: Any = None) -> Any:
    if default is None:
        return mapped_column(JSONB, nullable=True)
    return mapped_column(JSONB, default=default, server_default=_server_default(default))


def _server_default(value: Any) -> Any:

    if isinstance(value, type) and value is list:
        return text("'[]'::jsonb")
    if isinstance(value, type) and value is dict:
        return text("'{}'::jsonb")
    return None


__all__ = ["Base", "TenantMixin", "TimestampMixin", "VersionMixin", "jsonb", "utcnow"]
