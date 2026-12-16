from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kadr_platform.db import Base, jsonb_dict, jsonb_list


class ExportJob(Base):
    __tablename__ = "export_jobs"
    __table_args__ = (
        Index("ix_export_jobs_org_created", "org_id", "created_at"),
        Index("ix_export_jobs_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40))
    user_id: Mapped[str] = mapped_column(String(40))
    schedule_id: Mapped[str | None] = mapped_column(String(40))
    dataset: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(8))
    arguments: Mapped[dict[str, Any]] = jsonb_dict()
    options: Mapped[dict[str, Any]] = jsonb_dict()
    via: Mapped[str] = mapped_column(String(80), default="web")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    file_id: Mapped[str | None] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExportSchedule(Base):
    __tablename__ = "export_schedules"
    __table_args__ = (Index("ix_export_schedules_due", "enabled", "next_run_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    dataset: Mapped[str] = mapped_column(String(120))
    format: Mapped[str] = mapped_column(String(8))
    arguments: Mapped[dict[str, Any]] = jsonb_dict()
    options: Mapped[dict[str, Any]] = jsonb_dict()
    cadence: Mapped[str] = mapped_column(String(10))
    weekday: Mapped[int] = mapped_column(Integer, default=0)
    day: Mapped[int] = mapped_column(Integer, default=1)
    hour: Mapped[int] = mapped_column(Integer, default=8)
    recipients: Mapped[list[str]] = jsonb_list()
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_job_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
