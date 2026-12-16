from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kadr_platform.db import Base, jsonb_dict, jsonb_list


class Grant(Base):
    __tablename__ = "grants"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[str | None] = mapped_column(String(40), index=True)
    contact_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    product: Mapped[str] = mapped_column(String(40))
    purpose: Mapped[str] = mapped_column(String(40))
    resource: Mapped[str | None] = mapped_column(String(80))
    scope: Mapped[list[str]] = jsonb_list()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DsrRequest(Base):
    __tablename__ = "dsr_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[str | None] = mapped_column(String(40), index=True)
    contact_hash: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[dict[str, Any]] = jsonb_dict()
    status: Mapped[str] = mapped_column(String(20), default="open")
    expected_products: Mapped[list[str]] = jsonb_list()
    results: Mapped[dict[str, Any]] = jsonb_dict()
    export_file_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
