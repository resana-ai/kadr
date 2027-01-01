import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolCall,
    ToolMessage,
)
from langchain_core.messages.tool import tool_call
from langchain_core.runnables import Runnable
from langchain_core.tools import StructuredTool
from openai import OpenAIError
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform.agentic import tools as toolkit
from kadr_platform.agentic.models import StepChatModel, gateway_chat, gateway_models, text_of
from kadr_platform.agentic.prompting import (
    AGENT,
    GOAL_LIMIT,
    LEAD,
    LOAD_TOOLS,
    MAX_DELEGATIONS,
    SPECIALIST,
    SYSTEM,
    TASK_MINIMUM,
    _arguments,
    _load_tools,
    _loader,
    _native_brief,
    _prompt,
    _step_outcome,
    opened,
    shelved,
)
from kadr_platform.errors import ProblemError
from kadr_platform.models import CopilotAutomation, CopilotRun, CopilotSettings, Org, User
from kadr_platform.providers.llm import LlmUnavailableError
from kadr_platform.runtime import Runtime
from kadr_platform.services import comms, mcp_gateway, skills, team

log = structlog.get_logger(__name__)

STEP_LIMIT_ANSWER = "I reached this company's step limit; the steps above show where I stopped."
RESULT_LIMIT = 1500
Launch = Callable[[Runtime, str], Awaitable[None]]

NOTICES: dict[str, dict[str, str]] = {
    "approval_requested": {
        "en": "Resana Copilot needs your approval",
        "fa": "دستیار رسانا منتظر تأیید شماست",
    },
    "copilot_done": {
        "en": "Resana Copilot finished an automation",
        "fa": "دستیار رسانا یک خودکارسازی را انجام داد",
    },
}


def now() -> datetime:
    return datetime.now(UTC)


async def settings_for(session: AsyncSession, org_id: str) -> CopilotSettings:
    row = await session.get(CopilotSettings, org_id)
    if row is None:
        row = skills.default_settings(org_id)
    return row


def actor(run: CopilotRun) -> str:
    return f"{AGENT}:{run.agent}"[:80] if run.agent else AGENT


def taken(run: CopilotRun) -> int:
    return sum(1 for s in run.steps if not s.get("approved_retry") and not s.get("builtin"))


def result_text(step: dict[str, Any]) -> str:
    return json.dumps(step.get("result"), ensure_ascii=False, default=str)[:RESULT_LIMIT]


async def tell_owner(
    session: AsyncSession, rt: Runtime, run: CopilotRun, kind: str, detail: str
) -> None:
    if not run.automation_id:
        return
    automation = await session.get(CopilotAutomation, run.automation_id)
    name = automation.name if automation is not None else "Resana Copilot"
    try:
        await comms.notify_users(
            session,
            rt,
            org_id=run.org_id,
            product="platform",
            user_ids=[run.user_id],
            kind=kind,
            title=NOTICES[kind],
            body=f"{name}: {' '.join(detail.split())}"[:500],
            link=f"{rt.settings.issuer.rstrip('/')}/copilot?run={run.id}",
        )
    except Exception:
        log.exception("copilot.notify_failed", run_id=run.id, kind=kind)


def child_summary(child: CopilotRun) -> dict[str, Any]:
    return {
        "agent": child.agent,
        "run_id": child.id,
        "status": child.status,
        "answer": child.answer,
        "steps": [
            {"tool": s.get("tool"), "status": s.get("status")}
            for s in child.steps
            if not (s.get("status") == "pending_approval" and s.get("decision") == "approved")
        ][:20],
    }


def child_status(child: CopilotRun) -> str:
    if child.status == "waiting_approval":
        return "pending_approval"
    return "ok" if child.status == "done" else "error"


async def report_to_parent(session: AsyncSession, run: CopilotRun) -> str | None:
    if not run.parent_id:
        return None
    parent = await session.get(CopilotRun, run.parent_id)
    if parent is None or parent.status != "waiting_approval":
        return None
    steps = [dict(s) for s in parent.steps]
    step = next((s for s in reversed(steps) if s.get("child_run_id") == run.id), None)
    if step is None:
        return None
    step["status"] = child_status(run)
    step["result"] = child_summary(run)
    if run.status == "waiting_approval":
        step["approval_id"] = run.pending_approval_id
    parent.steps = steps
    parent.updated_at = now()
    if run.status == "waiting_approval":
        parent.pending_approval_id = run.pending_approval_id
        return None
    parent.status = "running"
    parent.pending_approval_id = None
    return parent.id


async def running_as(session: AsyncSession, run: CopilotRun) -> team.Agent | None:
    if not run.agent:
        return None
    specialist = await team.get(session, run.org_id, run.agent)
    if specialist is None or not specialist.enabled:
        raise ProblemError(409, "agent_off", "that specialist is no longer available")
    return specialist


def transcript(steps: list[dict[str, Any]]) -> list[AnyMessage]:
    messages: list[AnyMessage] = []
    for step in steps:
        call_id = f"step_{step.get('n')}"
        name = toolkit.safe_name(str(step.get("tool") or "tool"))
        messages.append(
            AIMessage(
                content=str(step.get("thought") or ""),
                tool_calls=[
                    tool_call(name=name, args=dict(step.get("arguments") or {}), id=call_id)
                ],
            )
        )
        messages.append(
            ToolMessage(
                f"{_step_outcome(step)}: {result_text(step)}", tool_call_id=call_id, name=name
            )
        )
    return messages


def refusal(error: str) -> dict[str, Any]:
    return {"status": "error", "class": "read", "data": {"error": error}}


@dataclass
class Bench:
    rt: Runtime
    session: AsyncSession
    run: CopilotRun
    user: User
    org: Org
    config: CopilotSettings
    launch: Launch
    ready: bool = False
    note: str | None = None
    approval_detail: str | None = None
    specialist: team.Agent | None = None
    tools: list[mcp_gateway.Tool] = field(default_factory=list)
    by_name: dict[str, mcp_gateway.Tool] = field(default_factory=dict)
    alias: dict[str, str] = field(default_factory=dict)
    playbooks: list[skills.Skill] = field(default_factory=list)
    specialists: list[team.Agent] = field(default_factory=list)
    toolbox: dict[str, StructuredTool] = field(default_factory=dict)
    system: str = ""
    limit: int = 8
    model: str | None = None
    tags: tuple[str, ...] = ()

    async def prepare(self, *, lead: str = LEAD) -> None:
        if self.ready:
            return
        session, run, config = self.session, self.run, self.config
        specialist = await running_as(session, run)
        tools = await mcp_gateway.catalog(
            session,
            self.rt,
            user=self.user,
            org_id=run.org_id,
            only=list(config.products or []) or None,
        )
        if specialist is not None:
            tools = [t for t in tools if team.allows(specialist, t.name, t.product, t.cls)]
        elif run.parent_id:
            tools = [t for t in tools if t.name != mcp_gateway.DELEGATE]
        if shelved(tools):
            tools = [*tools, _loader()]
        by_name = {t.name: t for t in tools}
        reachable = {t.product for t in tools}
        playbooks = [
            p
            for p in await skills.enabled(session, run.org_id)
            if not p.tools or any(name in by_name for name in p.tools)
        ]
        if specialist is not None:
            preset = [
                slug
                for slug in specialist.skills
                if any(p.slug == slug for p in playbooks) and slug not in (run.skills or [])
            ]
            if preset and not run.steps:
                run.skills = [*(run.skills or []), *preset]
                await session.commit()
        specialists = (
            [
                a
                for a in await team.enabled(session, run.org_id)
                if a.read_only or not a.products or set(a.products) & reachable
            ]
            if mcp_gateway.DELEGATE in by_name
            else []
        )
        language = "Persian" if run.locale == "fa" else "English"
        extra = f" Company instructions: {config.instructions}" if config.instructions else ""
        who = {"name": self.user.name or self.user.email, "org": self.org.name_en or self.org.name}
        if specialist is not None:
            self.system = SPECIALIST.format(
                agent=specialist.name,
                role=specialist.instructions,
                language=language,
                instructions=extra,
                **who,
            )
        else:
            self.system = SYSTEM.format(
                language=language,
                instructions=extra,
                team=lead if specialists else "",
                **who,
            )
        tag = f"agent:{specialist.slug}" if specialist is not None else "agent:copilot"
        self.specialist = specialist
        self.tools = tools
        self.by_name = by_name
        self.alias = {toolkit.safe_name(name): name for name in by_name}
        self.playbooks = playbooks
        self.specialists = specialists
        self.limit = min(config.max_steps, specialist.max_steps) if specialist else config.max_steps
        self.model = (specialist.model if specialist else None) or config.model or None
        self.tags = ("product:resana", "feature:copilot", f"org:{run.org_id}", tag)
        self.toolbox = {tool.name: toolkit.as_tool(tool, self.execute) for tool in tools}
        self.ready = True

    def ready_names(self) -> set[str]:
        if LOAD_TOOLS in self.by_name:
            return opened(self.run, self.tools, self.playbooks)
        return set(self.by_name)

    def steps_model(self) -> StepChatModel:
        return StepChatModel(
            llm=self.rt.llm, prefer=self.model, labels=self.tags, end_user=self.run.org_id
        )

    def native_models(self) -> list[BaseChatModel]:
        if self.rt.settings.copilot_engine != "native":
            return []
        provider, models = gateway_models(self.rt.llm, self.model)
        if provider is None:
            return []
        return [
            gateway_chat(
                provider, model, http=self.rt.http, tags=self.tags, end_user=self.run.org_id
            )
            for model in models
        ]

    def native_model(self) -> Runnable[LanguageModelInput, AIMessage] | None:
        chats = self.native_models()
        if not chats:
            return None
        offered = [self.toolbox[name] for name in sorted(self.ready_names())]
        bound: list[Runnable[LanguageModelInput, AIMessage]] = [
            chat.bind_tools(offered) if offered else chat for chat in chats
        ]
        return bound[0].with_fallbacks(bound[1:]) if len(bound) > 1 else bound[0]

    def conversation(self) -> list[AnyMessage]:
        brief = _native_brief(self.run, self.tools, self.playbooks, self.specialists)
        return [
            SystemMessage(f"{self.system}\n\n{brief}"),
            HumanMessage(self.run.goal),
            *transcript(self.run.steps),
        ]

    def named(self, reply: AIMessage) -> AIMessage:
        said = text_of(reply)
        reason = ""
        calls: list[ToolCall] = []
        for call in reply.tool_calls[:1]:
            name = str(call["name"])
            gateway = self.alias.get(name, name)
            arguments, reason = toolkit.split(self.toolbox.get(gateway), dict(call["args"]))
            calls.append(tool_call(name=gateway, args=arguments, id=call["id"] or new_id("call")))
        for broken in reply.invalid_tool_calls[: 0 if calls else 1]:
            name = str(broken["name"] or "")
            calls.append(
                tool_call(
                    name=self.alias.get(name, name),
                    args=_arguments(broken["args"]),
                    id=broken["id"] or new_id("call"),
                )
            )
        return AIMessage(
            content=said,
            tool_calls=calls,
            additional_kwargs={"thought": said or reason},
            response_metadata={"model_name": reply.response_metadata.get("model_name")},
        )

    async def decide(self) -> AIMessage:
        native = self.native_model()
        if native is not None:
            try:
                return self.named(await native.ainvoke(self.conversation()))
            except OpenAIError as exc:
                log.warning("copilot.native_model_failed", run_id=self.run.id, error=str(exc)[:300])
        prompt = _prompt(self.run, self.tools, self.playbooks, self.specialists)
        reply = await self.steps_model().ainvoke([SystemMessage(self.system), HumanMessage(prompt)])
        if not isinstance(reply, AIMessage):
            raise LlmUnavailableError("the model did not answer")
        return reply

    async def gateway(self, name: str, arguments: dict[str, Any], summary: str | None) -> Any:
        return await mcp_gateway.call(
            self.session,
            self.rt,
            user=self.user,
            org_id=self.run.org_id,
            name=name,
            arguments=arguments,
            summary=summary,
            agent=actor(self.run),
            reference=self.run.id,
        )

    async def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == LOAD_TOOLS:
            return _load_tools(self.tools, arguments)
        if name == mcp_gateway.USE_SKILL:
            return await load_skill(
                self.session, self.run, self.playbooks, str(arguments.get("skill") or "")
            )
        if name == mcp_gateway.DELEGATE:
            return await delegate(self, arguments)
        outcome: dict[str, Any] = await self.gateway(name, arguments, self.note or None)
        return outcome


async def load_skill(
    session: AsyncSession, run: CopilotRun, playbooks: list[skills.Skill], slug: str
) -> dict[str, Any]:
    playbook = next((p for p in playbooks if p.slug == slug), None)
    if playbook is None:
        return refusal(f"{slug} is not a skill")
    if slug not in (run.skills or []):
        run.skills = [*(run.skills or []), slug]
    await session.flush()
    return {
        "status": "ok",
        "class": "read",
        "data": {"skill": slug, "name": playbook.name, "note": "loaded; follow it"},
    }


def why_not(bench: Bench, slug: str, task: str) -> str | None:
    if not any(a.slug == slug for a in bench.specialists):
        return f"{slug} is not a specialist"
    if len(task) < TASK_MINIMUM:
        return "describe the task for the specialist in a full sentence"
    handed = sum(1 for s in bench.run.steps if s.get("child_run_id"))
    if handed >= MAX_DELEGATIONS:
        return f"at most {MAX_DELEGATIONS} hand-overs in one run; finish with what you have"
    return None


def child_of(run: CopilotRun, slug: str, task: str) -> CopilotRun:
    moment = now()
    return CopilotRun(
        id=new_id("cop"),
        org_id=run.org_id,
        user_id=run.user_id,
        goal=task[:GOAL_LIMIT],
        locale=run.locale,
        status="running",
        steps=[],
        parent_id=run.id,
        agent=slug,
        skills=[],
        created_at=moment,
        updated_at=moment,
    )


async def delegate(bench: Bench, arguments: dict[str, Any]) -> dict[str, Any]:
    session, run = bench.session, bench.run
    slug = str(arguments.get("agent") or "")
    task = str(arguments.get("task") or "").strip()
    error = why_not(bench, slug, task)
    if error is not None:
        return refusal(error)
    child = child_of(run, slug, task)
    session.add(child)
    await session.commit()
    await bench.launch(bench.rt, child.id)
    await session.refresh(child)
    return {
        "status": child_status(child),
        "class": "read",
        "data": child_summary(child),
        "approval_id": child.pending_approval_id,
        "child_run_id": child.id,
    }


async def replay_approved(bench: Bench) -> dict[str, Any] | None:
    run = bench.run
    steps = [dict(s) for s in run.steps]
    pending = None
    for step in steps:
        if step.get("decision") == "approved" and not step.get("replayed"):
            step["replayed"] = True
            outcome = await bench.gateway(
                str(step["tool"]), _arguments(json.dumps(step.get("arguments") or {})), None
            )
            steps.append(
                {
                    "n": len(steps) + 1,
                    "thought": "",
                    "tool": step["tool"],
                    "arguments": step.get("arguments"),
                    "class": outcome["class"],
                    "status": outcome["status"],
                    "result": outcome.get("data"),
                    "approval_id": outcome.get("approval_id"),
                    "approved_retry": True,
                    **({"call_id": step["call_id"]} if step.get("call_id") else {}),
                    "at": now().isoformat(),
                }
            )
            if outcome["status"] == "pending_approval":
                pending = steps[-1]
                break
    run.steps = steps
    return pending
