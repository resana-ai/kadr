import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import CopilotAgent, CopilotSettings, Membership, User
from kadr_platform.services import skills

ADMIN_ROLES = ("owner", "admin")
SLUG = re.compile(r"^[a-z][a-z0-9-]{2,59}$")
SCOPE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
TOOL = re.compile(r"^[a-z][a-z0-9_-]*\.[A-Za-z][A-Za-z0-9_-]*$")
MODELS = ("resana-chat", "resana-reasoning", "resana-fast")
MAX_CUSTOM = 30
MAX_STEPS = 15
NAME_LIMIT = 120
DESCRIPTION_LIMIT = 400
INSTRUCTIONS_LIMIT = 4000
LOCAL = "resana"
ALWAYS = ("resana.use_skill",)
READ_ONLY_EXTRA = ("resana.export_data", "resana.list_export_datasets", "resana.get_insights")


@dataclass(frozen=True)
class Agent:
    slug: str
    name: str
    name_fa: str
    description: str
    description_fa: str
    instructions: str
    products: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    read_only: bool = False
    model: str | None = None
    max_steps: int = 8
    builtin: bool = True
    enabled: bool = True
    id: str | None = None

    def label(self, locale: str) -> str:
        return self.name_fa if locale == "fa" and self.name_fa else self.name

    def summary(self, locale: str) -> str:
        return self.description_fa if locale == "fa" and self.description_fa else self.description


BUILTIN: tuple[Agent, ...] = (
    Agent(
        slug="recruiter",
        name="Recruiter",
        name_fa="کارشناس جذب",
        description=(
            "Works in Kadr, the applicant tracking system: drafts, fixes and publishes jobs, "
            "reads the pipeline and applications, leaves notes, moves candidates and "
            "schedules interviews."
        ),
        description_fa=(
            "در کادر کار می‌کند: آگهی می‌نویسد، اصلاح و منتشر می‌کند، مراحل جذب و درخواست‌ها را "
            "می‌خواند، یادداشت می‌گذارد، کاندیدها را جابه‌جا می‌کند و مصاحبه تنظیم می‌کند."
        ),
        instructions=(
            "You run the applicant tracking work in Kadr. Look before you write: find the job "
            "or the candidate with a read tool, then act on its id. Judge people only against "
            "the job's stated requirements and quote the evidence. Rejections and offers are a "
            "person's decision; the matching tools only prepare a draft for them."
        ),
        products=("kadr",),
        skills=("open-a-role", "first-read", "interview-loop", "offer-desk"),
    ),
    Agent(
        slug="onboarding",
        name="Onboarding partner",
        name_fa="دستیار شروع به کار",
        description=(
            "Works in Pazira: starts an onboarding, tracks what is missing before day one, "
            "sends contracts for signature and answers from the company handbook."
        ),
        description_fa=(
            "در پذیرا کار می‌کند: کارهای شروع به کار را راه می‌اندازد، چیزهایی را که تا روز اول کم است دنبال "
            "می‌کند، قرارداد را برای امضا می‌فرستد و از دفترچه‌ی کارکنان پاسخ می‌دهد."
        ),
        instructions=(
            "You get new hires ready in Pazira. Check for an existing onboarding before "
            "starting one. Group open work by who owns it and flag what is due before the "
            "start date. Answer policy questions only from the handbook and name the source. "
            "A probation decision is never yours."
        ),
        products=("pazira",),
        skills=("first-day-ready", "probation-watch"),
    ),
    Agent(
        slug="referrals",
        name="Referral coach",
        name_fa="مربی معرفی",
        description=(
            "Works in Moaref: finds the roles that need referrals, hands out share links "
            "with a ready post, follows referrals and refers a named person."
        ),
        description_fa=(
            "در معرف کار می‌کند: آگهی‌هایی را که معرفی لازم دارند پیدا می‌کند، لینک اشتراک و متن "
            "آماده می‌دهد، معرفی‌ها را دنبال می‌کند و فرد مشخصی را معرفی می‌کند."
        ),
        instructions=(
            "You grow employee referrals in Moaref. Prefer the roles open longest. Write posts "
            "that are short, honest and in the company's language. Refer someone only when "
            "the person gave you their name and a way to reach them."
        ),
        products=("moaref",),
        skills=("referral-push", "reward-desk"),
    ),
    Agent(
        slug="shifts",
        name="Shift hiring lead",
        name_fa="مسئول جذب شیفتی",
        description=(
            "Works in Fori: reads branch funnels, opens hourly roles with pay and shifts, "
            "publishes them and checks interview slots."
        ),
        description_fa=(
            "در فوری کار می‌کند: مراحل استخدام شعبه‌ها را می‌خواند، آگهی ساعتی با دستمزد و شیفت باز "
            "می‌کند، منتشر می‌کند و نوبت‌های مصاحبه را بررسی می‌کند."
        ),
        instructions=(
            "You fill hourly and shift roles in branches with Fori. Never guess a branch: "
            "look it up. Use the pay the person gave and ask for it when it is missing. "
            "Offers are a person's decision."
        ),
        products=("fori",),
        skills=("shift-hiring",),
    ),
    Agent(
        slug="sourcer",
        name="Talent sourcer",
        name_fa="جست‌وجوگر استعداد",
        description=(
            "Works in Ahanroba: searches the company's talent bank, shortlists with reasons, "
            "builds pools and prepares outreach for approval."
        ),
        description_fa=(
            "در آهن‌ربا کار می‌کند: بانک استعداد شرکت را می‌گردد، با دلیل فهرست کوتاه می‌سازد، "
            "فهرست استعداد می‌سازد و پیام‌ها را برای تأیید آماده می‌کند."
        ),
        instructions=(
            "You find people the company already knows, in Ahanroba. Search the company's own "
            "bank first. Contact details are never shown to you and you do not ask for them. "
            "Respect contactability and consent: leave out anyone who cannot be contacted when "
            "the goal is outreach. Sending anything waits for a person."
        ),
        products=("ahanroba",),
        skills=("source-from-the-bank", "outreach-review"),
    ),
    Agent(
        slug="shop-recruiter",
        name="Small-business recruiter",
        name_fa="دستیار استخدام کسب‌وکار کوچک",
        description=(
            "Works in Niroo: turns an owner's one sentence into a fair ad, follows the "
            "candidates' chats and reads the ranked shortlist."
        ),
        description_fa=(
            "در نیرو کار می‌کند: یک جمله‌ی صاحب کسب‌وکار را به آگهی منصفانه تبدیل می‌کند، "
            "گفت‌وگوی کاندیدها را دنبال می‌کند و فهرست کوتاه رتبه‌بندی‌شده را می‌خواند."
        ),
        instructions=(
            "You help a small business hire through Niroo. Pass the owner's own words on and "
            "relay Niroo's questions back; do not answer for the owner. Recording a hire and "
            "a final rejection stay with the owner."
        ),
        products=("niroo",),
        skills=("small-business-hire", "candidate-care"),
    ),
    Agent(
        slug="analyst",
        name="Hiring analyst",
        name_fa="تحلیل‌گر استخدام",
        description=(
            "Reads across every product and changes nothing: numbers for a period, what is "
            "stuck, comparisons, and Excel, CSV or PDF exports."
        ),
        description_fa=(
            "در همه‌ی محصولات فقط می‌خواند و چیزی را تغییر نمی‌دهد: عددهای یک بازه، موارد "
            "متوقف‌مانده، مقایسه‌ها و خروجی اکسل، CSV یا PDF."
        ),
        instructions=(
            "You report on hiring across the company's products and you change nothing. Use "
            "only numbers that appear in tool results and say when one is not available. "
            "Lead with the answer, then the numbers behind it, then what needs attention."
        ),
        read_only=True,
        skills=("weekly-report", "whats-stuck", "week-ahead", "export-anything"),
    ),
)
BUILTIN_SLUGS = frozenset(agent.slug for agent in BUILTIN)


def _now() -> datetime:
    return datetime.now(UTC)


def _custom(row: CopilotAgent) -> Agent:
    return Agent(
        slug=row.slug,
        name=row.name,
        name_fa=row.name,
        description=row.description,
        description_fa=row.description,
        instructions=row.instructions,
        products=tuple(str(p) for p in row.products or []),
        tools=tuple(str(t) for t in row.tools or []),
        skills=tuple(str(s) for s in row.skills or []),
        model=row.model,
        max_steps=int(row.max_steps or 8),
        builtin=False,
        enabled=bool(row.enabled),
        id=row.id,
    )


async def _off(session: AsyncSession, org_id: str) -> set[str]:
    row = await session.get(CopilotSettings, org_id)
    raw = (row.disabled or {}).get("agents") if row is not None else None
    return {str(s) for s in raw} if isinstance(raw, list) else set()


async def everything(session: AsyncSession, org_id: str) -> list[Agent]:
    off = await _off(session, org_id)
    builtin = [replace(agent, enabled=agent.slug not in off) for agent in BUILTIN]
    rows = (
        await session.scalars(
            select(CopilotAgent)
            .where(CopilotAgent.org_id == org_id)
            .order_by(CopilotAgent.created_at)
        )
    ).all()
    return [*builtin, *(_custom(row) for row in rows)]


async def enabled(session: AsyncSession, org_id: str) -> list[Agent]:
    return [agent for agent in await everything(session, org_id) if agent.enabled]


async def get(session: AsyncSession, org_id: str, slug: str) -> Agent | None:
    for agent in await everything(session, org_id):
        if agent.slug == slug:
            return agent
    return None


def allows(agent: Agent, name: str, product: str, cls: str) -> bool:
    if name in ALWAYS:
        return True
    if name == "resana.delegate":
        return False
    if agent.read_only:
        return cls == "read" or name in READ_ONLY_EXTRA
    if agent.tools:
        return name in agent.tools
    if agent.products:
        return product in agent.products
    return True


def view(agent: Agent, locale: str = "en") -> dict[str, Any]:
    return {
        "id": agent.id,
        "slug": agent.slug,
        "name": agent.label(locale),
        "description": agent.summary(locale),
        "instructions": agent.instructions,
        "products": list(agent.products),
        "tools": list(agent.tools),
        "skills": list(agent.skills),
        "read_only": agent.read_only,
        "model": agent.model,
        "max_steps": agent.max_steps,
        "builtin": agent.builtin,
        "enabled": agent.enabled,
    }


async def listing(session: AsyncSession, org_id: str, locale: str = "en") -> list[dict[str, Any]]:
    return [view(agent, locale) for agent in await everything(session, org_id)]


async def _admin(session: AsyncSession, org_id: str, user: User) -> None:
    role = await session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user.id)
    )
    if role is None:
        raise not_found("organization")
    if role not in ADMIN_ROLES:
        raise forbidden("only owners and admins manage the company's agents")


def _text(values: dict[str, Any], key: str, limit: int, minimum: int) -> str:
    raw = str(values.get(key) or "")
    text = raw.strip() if key == "instructions" else " ".join(raw.split())
    if len(text) < minimum:
        raise invalid(f"{key} needs at least {minimum} characters", field=key)
    if len(text) > limit:
        raise invalid(f"{key} is limited to {limit} characters", field=key)
    return text


def _names(raw: Any, key: str, pattern: re.Pattern[str], limit: int) -> list[str]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise invalid(f"{key} is a list", field=key)
    out: list[str] = []
    for item in raw:
        name = str(item).strip()
        if not pattern.match(name):
            raise invalid(f"{name} is not a valid entry for {key}", field=key)
        if name not in out:
            out.append(name)
    if len(out) > limit:
        raise invalid(f"at most {limit} entries in {key}", field=key)
    return out


def _model(raw: Any) -> str | None:
    if raw in (None, "", "default"):
        return None
    if raw not in MODELS:
        raise invalid(f"model is one of {', '.join(MODELS)}", field="model")
    return str(raw)


def _steps(raw: Any) -> int:
    try:
        steps = int(raw if raw not in (None, "") else 8)
    except (TypeError, ValueError) as exc:
        raise invalid("max_steps is a number", field="max_steps") from exc
    if not 1 <= steps <= MAX_STEPS:
        raise invalid(f"max_steps is between 1 and {MAX_STEPS}", field="max_steps")
    return steps


async def _known_skills(session: AsyncSession, org_id: str, slugs: list[str]) -> list[str]:
    known = {skill.slug for skill in await skills.everything(session, org_id)}
    missing = [slug for slug in slugs if slug not in known]
    if missing:
        raise invalid(f"unknown skill: {', '.join(missing)}", field="skills")
    return slugs


async def create(
    session: AsyncSession, *, org_id: str, user: User, values: dict[str, Any]
) -> Agent:
    await _admin(session, org_id, user)
    slug = str(values.get("slug") or "").strip().lower()
    if not SLUG.match(slug):
        raise invalid(
            "slug is 3 to 60 lowercase letters, digits and dashes, starting with a letter",
            field="slug",
        )
    if slug in BUILTIN_SLUGS:
        raise ProblemError(409, "conflict", f"{slug} is a built-in agent; choose another slug")
    count = await session.scalar(
        select(func.count()).select_from(CopilotAgent).where(CopilotAgent.org_id == org_id)
    )
    if int(count or 0) >= MAX_CUSTOM:
        raise ProblemError(409, "limit_reached", f"a company keeps at most {MAX_CUSTOM} agents")
    taken = await session.scalar(
        select(CopilotAgent.id).where(CopilotAgent.org_id == org_id, CopilotAgent.slug == slug)
    )
    if taken is not None:
        raise ProblemError(409, "conflict", f"an agent named {slug} already exists")
    now = _now()
    row = CopilotAgent(
        id=new_id("agn"),
        org_id=org_id,
        slug=slug,
        name=_text(values, "name", NAME_LIMIT, 3),
        description=_text(values, "description", DESCRIPTION_LIMIT, 10),
        instructions=_text(values, "instructions", INSTRUCTIONS_LIMIT, 20),
        products=_names(values.get("products"), "products", SCOPE, 12),
        tools=_names(values.get("tools"), "tools", TOOL, 60),
        skills=await _known_skills(
            session, org_id, _names(values.get("skills"), "skills", SLUG, 10)
        ),
        model=_model(values.get("model")),
        max_steps=_steps(values.get("max_steps")),
        enabled=bool(values.get("enabled", True)),
        created_by=user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.agent_created",
        subject=row.id,
        meta={"slug": slug, "products": list(row.products)},
    )
    await session.flush()
    return _custom(row)


async def _toggle_builtin(session: AsyncSession, org_id: str, slug: str, on: bool) -> None:
    row = await session.get(CopilotSettings, org_id)
    if row is None:
        row = skills.default_settings(org_id)
        session.add(row)
    stored = (row.disabled or {}).get("agents")
    off = {str(s) for s in stored} if isinstance(stored, list) else set()
    if on:
        off.discard(slug)
    else:
        off.add(slug)
    row.disabled = {**(row.disabled or {}), "agents": sorted(off)}
    row.updated_at = _now()


async def update(
    session: AsyncSession, *, org_id: str, user: User, slug: str, values: dict[str, Any]
) -> Agent:
    await _admin(session, org_id, user)
    if slug in BUILTIN_SLUGS:
        changes = {k for k, v in values.items() if v is not None}
        if changes - {"enabled"}:
            raise ProblemError(
                409, "builtin", "a built-in agent can be turned on or off, not edited"
            )
        if "enabled" in changes:
            await _toggle_builtin(session, org_id, slug, bool(values["enabled"]))
            await session.flush()
        found = await get(session, org_id, slug)
        if found is None:
            raise not_found("agent")
        return found
    row = await session.scalar(
        select(CopilotAgent).where(CopilotAgent.org_id == org_id, CopilotAgent.slug == slug)
    )
    if row is None:
        raise not_found("agent")
    if values.get("name") is not None:
        row.name = _text(values, "name", NAME_LIMIT, 3)
    if values.get("description") is not None:
        row.description = _text(values, "description", DESCRIPTION_LIMIT, 10)
    if values.get("instructions") is not None:
        row.instructions = _text(values, "instructions", INSTRUCTIONS_LIMIT, 20)
    if values.get("products") is not None:
        row.products = _names(values["products"], "products", SCOPE, 12)
    if values.get("tools") is not None:
        row.tools = _names(values["tools"], "tools", TOOL, 60)
    if values.get("skills") is not None:
        row.skills = await _known_skills(
            session, org_id, _names(values["skills"], "skills", SLUG, 10)
        )
    if "model" in values:
        row.model = _model(values["model"])
    if values.get("max_steps") is not None:
        row.max_steps = _steps(values["max_steps"])
    if values.get("enabled") is not None:
        row.enabled = bool(values["enabled"])
    row.updated_at = _now()
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.agent_updated",
        subject=row.id,
        meta={"slug": slug, "fields": sorted(k for k, v in values.items() if v is not None)},
    )
    await session.flush()
    return _custom(row)


async def delete(session: AsyncSession, *, org_id: str, user: User, slug: str) -> None:
    await _admin(session, org_id, user)
    if slug in BUILTIN_SLUGS:
        raise ProblemError(409, "builtin", "a built-in agent can be turned off, not deleted")
    row = await session.scalar(
        select(CopilotAgent).where(CopilotAgent.org_id == org_id, CopilotAgent.slug == slug)
    )
    if row is None:
        raise not_found("agent")
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.agent_deleted",
        subject=row.id,
        meta={"slug": slug},
    )
    await session.delete(row)
    await session.flush()


def roster(agents: list[Agent]) -> str:
    return "\n".join(f"- {agent.slug}: {agent.description}" for agent in agents)
