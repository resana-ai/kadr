from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kadr_platform.db import Base, jsonb_dict, jsonb_list


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        Index("ix_approvals_org_status", "org_id", "status"),
        Index("ix_approvals_subject_status", "subject", "status"),
        UniqueConstraint("product", "idempotency_key", name="uq_approvals_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    product: Mapped[str] = mapped_column(String(40))
    agent: Mapped[str] = mapped_column(String(80))
    org_id: Mapped[str | None] = mapped_column(String(40))
    tenant: Mapped[str | None] = mapped_column(String(80))
    subject: Mapped[str | None] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(120))
    action_class: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, object]] = jsonb_dict()
    status: Mapped[str] = mapped_column(String(20), default="pending")
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_payload: Mapped[dict[str, object]] = jsonb_dict()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AgentMemory(Base):
    __tablename__ = "agent_memory"
    __table_args__ = (
        UniqueConstraint("product", "agent", "tenant", "key", name="uq_agent_memory_key"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    product: Mapped[str] = mapped_column(String(40))
    agent: Mapped[str] = mapped_column(String(80))
    tenant: Mapped[str] = mapped_column(String(80), index=True)
    key: Mapped[str] = mapped_column(String(200))
    value: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopilotRun(Base):
    __tablename__ = "copilot_runs"
    __table_args__ = (Index("ix_copilot_runs_user", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(40))
    goal: Mapped[str] = mapped_column(Text)
    locale: Mapped[str] = mapped_column(String(5), default="en")
    status: Mapped[str] = mapped_column(String(20), default="running")
    steps: Mapped[list[dict[str, object]]] = jsonb_list()
    answer: Mapped[str | None] = mapped_column(Text)
    pending_approval_id: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(120))
    automation_id: Mapped[str | None] = mapped_column(String(40))
    parent_id: Mapped[str | None] = mapped_column(String(40), index=True)
    agent: Mapped[str | None] = mapped_column(String(60))
    skills: Mapped[list[str]] = jsonb_list()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopilotAutomation(Base):
    __tablename__ = "copilot_automations"
    __table_args__ = (Index("ix_copilot_automations_trigger", "org_id", "trigger"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40))
    owner_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    trigger: Mapped[str] = mapped_column(String(120))
    instruction: Mapped[str] = mapped_column(Text)
    agent: Mapped[str | None] = mapped_column(String(60))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    last_run_id: Mapped[str | None] = mapped_column(String(40))
    last_fired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopilotSettings(Base):
    __tablename__ = "copilot_settings"

    org_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    autonomy: Mapped[str] = mapped_column(String(20), default="ask")
    products: Mapped[list[str]] = jsonb_list()
    max_steps: Mapped[int] = mapped_column(Integer, default=8)
    instructions: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(40), default="resana-chat")
    tool_rules: Mapped[dict[str, str]] = jsonb_dict()
    disabled: Mapped[dict[str, object]] = jsonb_dict()
    updated_by: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopilotSkill(Base):
    __tablename__ = "copilot_skills"
    __table_args__ = (UniqueConstraint("org_id", "slug", name="uq_copilot_skills_slug"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    slug: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text)
    tools: Mapped[list[str]] = jsonb_list()
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopilotAgent(Base):
    __tablename__ = "copilot_agents"
    __table_args__ = (UniqueConstraint("org_id", "slug", name="uq_copilot_agents_slug"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    slug: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text)
    products: Mapped[list[str]] = jsonb_list()
    tools: Mapped[list[str]] = jsonb_list()
    skills: Mapped[list[str]] = jsonb_list()
    model: Mapped[str | None] = mapped_column(String(40))
    max_steps: Mapped[int] = mapped_column(Integer, default=8)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class McpConnector(Base):
    __tablename__ = "mcp_connectors"
    __table_args__ = (UniqueConstraint("org_id", "slug", name="uq_mcp_connectors_slug"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    slug: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(500))
    header_name: Mapped[str | None] = mapped_column(String(80))
    secret: Mapped[str | None] = mapped_column(Text)
    trust: Mapped[str] = mapped_column(String(20), default="ask")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    tools: Mapped[list[dict[str, object]]] = jsonb_list()
    refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
