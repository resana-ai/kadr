import asyncio
import calendar as calendar_lib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.jalali import TEHRAN
from kadr_platform import audit
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import (
    Approval,
    AuditEvent,
    CopilotRun,
    ExportJob,
    ExportSchedule,
    Membership,
    Org,
    Product,
    StoredFile,
    User,
)
from kadr_platform.providers.mail import Attachment
from kadr_platform.runtime import Runtime
from kadr_platform.services import (
    agents,
    comms,
    export_formats,
    files,
    insights,
    mcp_gateway,
    workspace,
)
from kadr_platform.templating import EmailContent

log = structlog.get_logger(__name__)

EXPORT_AGENT = "resana-exports"
ADMIN_ROLES = ("owner", "admin")
MAX_ROWS = 50_000
MAX_BYTES = 40 * 1024 * 1024
MAX_PAGES = 200
PAGE_SIZE = 200
RETAIN_DAYS = 7
ATTACH_LIMIT = 4 * 1024 * 1024
EXPORTS_HOURLY = 60
SCHEDULES_PER_ORG = 50
STUCK = timedelta(minutes=15)
CADENCES = ("daily", "weekly", "monthly")
ARGUMENT_KEY = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
DATASET_ID = re.compile(r"^[a-z][a-z0-9_-]*\.[a-z][a-z0-9_]*$")
_tasks: set[asyncio.Task[None]] = set()

NATIVE: dict[str, dict[str, Any]] = {
    "resana.members": {
        "title": ("Company members", "اعضای شرکت"),
        "description": (
            "Everyone in the company with their role and when they joined.",
            "همه‌ی اعضای شرکت با نقش و تاریخ پیوستن.",
        ),
        "admin": False,
        "fields": {},
    },
    "resana.copilot_runs": {
        "title": ("Copilot activity", "فعالیت دستیار"),
        "description": (
            "What Resana Copilot was asked, the tools it used and how each run ended.",
            "درخواست‌های دستیار رسانا، ابزارهایی که به کار برد و نتیجه‌ی هر اجرا.",
        ),
        "admin": False,
        "fields": {"days": {"type": "integer", "minimum": 1, "maximum": 365}},
    },
    "resana.approvals": {
        "title": ("Approvals", "تأییدها"),
        "description": (
            "Every action agents asked a person to approve, and the decision.",
            "هر کاری که دستیار هوشمند برایش تأیید خواست و تصمیمی که گرفته شد.",
        ),
        "admin": True,
        "fields": {"days": {"type": "integer", "minimum": 1, "maximum": 365}},
    },
    "resana.insights": {
        "title": ("Hiring activity by day", "فعالیت استخدام روزبه‌روز"),
        "description": (
            "How many applications, interviews, hires, referrals and onboardings each product "
            "recorded per day.",
            "تعداد درخواست‌ها، مصاحبه‌ها، استخدام‌ها، معرفی‌ها و شروع به کارهای هر محصول در هر روز.",
        ),
        "admin": False,
        "fields": {"days": {"type": "integer", "minimum": 1, "maximum": 365}},
    },
    "resana.audit": {
        "title": ("Audit log", "گزارش فعالیت‌ها"),
        "description": (
            "The tamper-evident record of what people and agents did across the products.",
            "همه‌ی کارهای آدم‌ها و دستیار هوشمند در همه‌ی محصولات؛ کسی نمی‌تواند این سابقه را تغییر بدهد.",
        ),
        "admin": True,
        "fields": {
            "days": {"type": "integer", "minimum": 1, "maximum": 365},
            "product": {"type": "string"},
        },
    },
}


TITLES: dict[str, tuple[str, str]] = {
    "kadr.list_jobs": ("Jobs", "آگهی‌ها"),
    "kadr.list_candidates": ("Candidates of a job", "کاندیدهای یک آگهی"),
    "kadr.get_application": ("One application", "یک درخواست"),
    "kadr.get_pipeline_report": ("Pipeline report", "گزارش فرایند استخدام"),
    "pazira.get_onboarding_status": ("Onboarding status", "وضعیت شروع به کار"),
    "pazira.list_onboarding_tasks": ("Onboarding tasks", "کارهای شروع به کار"),
    "pazira.ask_handbook": ("Handbook answer", "پاسخ دفترچه‌ی کارکنان"),
    "moaref.list_referable_jobs": ("Jobs open for referrals", "آگهی‌های قابل معرفی"),
    "moaref.get_my_referrals": ("My referrals", "معرفی‌های من"),
    "moaref.list_referrals": ("Referrals", "معرفی‌ها"),
    "fori.list_branches": ("Branches", "شعبه‌ها"),
    "fori.list_branch_openings": ("Openings by branch", "آگهی‌های باز شعبه‌ها"),
    "fori.get_branch_funnel": ("Branch funnel", "مراحل استخدام شعبه"),
    "fori.list_slots": ("Interview slots", "نوبت‌های مصاحبه"),
    "fori.list_jobs": ("Openings", "آگهی‌ها"),
    "fori.list_applicants": ("Applicants", "کاندیدها"),
}


def _now() -> datetime:
    return datetime.now(UTC)


async def role_in(session: AsyncSession, org_id: str, user_id: str) -> str | None:
    role = await session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user_id)
    )
    return str(role) if role else None


async def _member(session: AsyncSession, org_id: str, user: User) -> str:
    role = await role_in(session, org_id, user.id)
    if role is None:
        raise not_found("organization")
    return role


def _words(tool: str) -> str:
    text = tool.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _simple_fields(schema: dict[str, Any], locale: str = "en") -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, spec in (schema.get("properties") or {}).items():
        if not isinstance(spec, dict) or key in ("limit", "cursor", "page", "offset"):
            continue
        kind = spec.get("type")
        if kind in ("string", "integer", "number", "boolean"):
            field: dict[str, Any] = {"type": kind, "label": export_formats.label_for(key, locale)}
            if isinstance(spec.get("enum"), list):
                field["enum"] = [str(v) for v in spec["enum"]][:30]
            if spec.get("description"):
                field["description"] = str(spec["description"])[:200]
            fields[str(key)] = field
    return fields


async def catalog(
    session: AsyncSession, rt: Runtime, *, user: User, org_id: str, locale: str = "en"
) -> list[dict[str, Any]]:
    role = await _member(session, org_id, user)
    fa = locale == "fa"
    items: list[dict[str, Any]] = [
        {
            "id": key,
            "product": "resana",
            "product_name": "رسانا" if fa else "Resana",
            "title": spec["title"][1 if fa else 0],
            "description": spec["description"][1 if fa else 0],
            "fields": {
                key: {**field, "label": export_formats.label_for(key, locale)}
                for key, field in spec["fields"].items()
            },
            "required": [],
        }
        for key, spec in NATIVE.items()
        if role in ADMIN_ROLES or not spec["admin"]
    ]
    names = {
        p.id: (p.name_fa if fa else p.name_en)
        for p in (await session.scalars(select(Product))).all()
    }
    for tool in await mcp_gateway.catalog(session, rt, user=user, org_id=org_id):
        if tool.cls != "read" or tool.product == mcp_gateway.LOCAL:
            continue
        required = [str(r) for r in (tool.input_schema or {}).get("required") or []]
        fields = _simple_fields(tool.input_schema or {}, locale)
        if any(r not in fields for r in required):
            continue
        items.append(
            {
                "id": tool.name,
                "product": tool.product,
                "product_name": names.get(tool.product, tool.product),
                "title": TITLES[tool.name][1 if fa else 0]
                if tool.name in TITLES
                else _words(tool.tool),
                "description": tool.description[:240],
                "fields": fields,
                "required": required,
            }
        )
    return items


def _clean_arguments(arguments: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    if len(arguments) > 20:
        raise invalid("too many filters", field="arguments")
    clean: dict[str, Any] = {}
    for key, value in arguments.items():
        if not ARGUMENT_KEY.match(str(key)):
            raise invalid(f"{key} is not a filter name", field="arguments")
        if value is None or value == "":
            continue
        if key not in fields:
            raise invalid(f"{key} is not a filter of this dataset", field="arguments")
        if isinstance(value, (dict, list)):
            raise invalid(f"{key} takes a single value", field="arguments")
        if isinstance(value, str) and len(value) > 300:
            raise invalid(f"{key} is too long", field="arguments")
        clean[str(key)] = value
    return clean


def _clean_options(
    options: dict[str, Any], user: User, defaults: dict[str, Any] | None = None
) -> dict[str, Any]:
    company = defaults or {}
    locale = str(options.get("locale") or user.locale or company.get("locale") or "en")
    locale = "fa" if locale == "fa" else "en"
    calendar = str(
        options.get("calendar")
        or company.get("calendar")
        or ("jalali" if locale == "fa" else "gregorian")
    )
    if calendar not in export_formats.CALENDARS:
        raise invalid("calendar is jalali or gregorian", field="calendar")
    columns = options.get("columns") or []
    if not isinstance(columns, list) or len(columns) > 60:
        raise invalid("columns is a list of up to 60 field names", field="columns")
    out: dict[str, Any] = {"locale": locale, "calendar": calendar}
    if columns:
        out["columns"] = [str(c)[:120] for c in columns]
    return out


async def _dataset(
    session: AsyncSession, rt: Runtime, *, user: User, org_id: str, dataset: str
) -> dict[str, Any]:
    if not DATASET_ID.match(dataset):
        raise invalid("dataset is a name such as kadr.list_jobs", field="dataset")
    found = {
        item["id"]: item
        for item in await catalog(session, rt, user=user, org_id=org_id, locale=user.locale)
    }
    item = found.get(dataset)
    if item is None:
        raise ProblemError(
            404, "unknown_dataset", f"{dataset} is not something you can export here"
        )
    return item


async def create_job(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    dataset: str,
    fmt: str,
    arguments: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
    title: str | None = None,
    via: str = "web",
    schedule_id: str | None = None,
    start: bool = True,
) -> ExportJob:
    if fmt not in export_formats.FORMATS:
        raise invalid("format is xlsx, csv, pdf or json", field="format")
    item = await _dataset(session, rt, user=user, org_id=org_id, dataset=dataset)
    clean = _clean_arguments(dict(arguments or {}), item["fields"])
    missing = [r for r in item["required"] if r not in clean]
    if missing:
        raise invalid(f"{', '.join(missing)} is required", field="arguments")
    if schedule_id is None:
        allowed, retry = await rt.limiter.hit(
            f"exports:{user.id}", limit=EXPORTS_HOURLY, window_seconds=3600
        )
        if not allowed:
            raise ProblemError(
                429, "rate_limited", f"too many exports; try again in {retry} seconds"
            )
    org = await session.get(Org, org_id)
    opts = _clean_options(
        dict(options or {}), user, workspace.preferences(org) if org is not None else None
    )
    heading = (title or "").strip()[:200] or f"{item['product_name']} · {item['title']}"
    job = ExportJob(
        id=new_id("exp"),
        org_id=org_id,
        user_id=user.id,
        schedule_id=schedule_id,
        dataset=dataset,
        title=heading,
        format=fmt,
        arguments=clean,
        options=opts,
        via=via[:80],
        status="queued",
        created_at=_now(),
    )
    session.add(job)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id, "via": via[:80]},
        action="export.requested",
        subject=job.id,
        meta={"dataset": dataset, "format": fmt},
    )
    await session.commit()
    if start:
        launch(rt, job.id)
    return job


def launch(rt: Runtime, job_id: str) -> None:
    task = asyncio.create_task(run_job(rt, job_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _claim(session: AsyncSession, job_id: str) -> bool:
    claimed = await session.scalar(
        update(ExportJob)
        .where(ExportJob.id == job_id, ExportJob.status == "queued")
        .values(status="running", started_at=_now())
        .returning(ExportJob.id)
    )
    await session.commit()
    return claimed is not None


async def _product_rows(
    session: AsyncSession, rt: Runtime, *, user: User, job: ExportJob
) -> tuple[list[Any], str]:
    product_id, _, tool_name = job.dataset.partition(".")
    product = await session.get(Product, product_id)
    if product is None or not (product.gateway or {}).get("base_url"):
        raise ProblemError(404, "unknown_dataset", f"{job.dataset} is no longer available")
    if str((product.actions or {}).get(tool_name)) != "read":
        raise ProblemError(403, "not_exportable", f"{job.dataset} is not a read tool")
    rule = (await agents.tool_rules(session, job.org_id)).get(job.dataset)
    if rule in ("off", "ask"):
        raise ProblemError(
            403, "tool_off", f"this company's agent rules do not allow reading {job.dataset}"
        )
    tools = await mcp_gateway.catalog(session, rt, user=user, org_id=job.org_id, only=[product_id])
    tool = next((t for t in tools if t.name == job.dataset), None)
    if tool is None:
        raise ProblemError(404, "unknown_dataset", f"{job.dataset} is no longer available")
    props = (tool.input_schema or {}).get("properties") or {}
    arguments: dict[str, Any] = dict(job.arguments or {})
    raw_limit = props.get("limit")
    limit_spec: dict[str, Any] = raw_limit if isinstance(raw_limit, dict) else {}
    if isinstance(limit_spec.get("maximum"), int):
        arguments["limit"] = min(int(limit_spec["maximum"]), PAGE_SIZE)
    items: list[Any] = []
    page = 1
    for _ in range(MAX_PAGES):
        data = await mcp_gateway.fetch(
            rt,
            product=product,
            user=user,
            org_id=job.org_id,
            tool=tool_name,
            arguments=arguments,
            agent=EXPORT_AGENT,
        )
        rows = export_formats.find_rows(data)
        items.extend(rows)
        if len(items) >= MAX_ROWS:
            items = items[:MAX_ROWS]
            break
        cursor = None
        if isinstance(data, dict):
            cursor = data.get("next_cursor") or data.get("nextCursor")
        if cursor and "cursor" in props:
            arguments["cursor"] = cursor
            continue
        limit = arguments.get("limit") or limit_spec.get("default")
        if "page" in props and isinstance(limit, int) and len(rows) >= limit:
            page += 1
            arguments["page"] = page
            continue
        break
    name = product.name_fa if job.options.get("locale") == "fa" else product.name_en
    return items, f"{name} · {tool_name}"


async def _names(session: AsyncSession, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = (await session.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()
    return {str(i): str(n) for i, n in rows}


async def _native_rows(
    session: AsyncSession, *, user: User, role: str, job: ExportJob
) -> tuple[list[Any], str]:
    days = int(job.arguments.get("days") or 30)
    since = _now() - timedelta(days=days)
    source = "Resana Core"
    if job.dataset == "resana.members":
        rows = (
            await session.execute(
                select(
                    User.name,
                    User.email,
                    Membership.role,
                    Membership.title,
                    Membership.created_at,
                    User.last_login_at,
                )
                .join(User, User.id == Membership.user_id)
                .where(Membership.org_id == job.org_id)
                .order_by(Membership.created_at)
            )
        ).all()
        return [
            {
                "name": n,
                "email": e,
                "role": r,
                "title": t or "",
                "joined_at": j,
                "last_login_at": last,
            }
            for n, e, r, t, j, last in rows
        ], source
    if job.dataset == "resana.copilot_runs":
        query = select(CopilotRun).where(
            CopilotRun.org_id == job.org_id, CopilotRun.created_at >= since
        )
        if role not in ADMIN_ROLES:
            query = query.where(CopilotRun.user_id == user.id)
        runs = (
            await session.scalars(query.order_by(CopilotRun.created_at.desc()).limit(MAX_ROWS))
        ).all()
        people = await _names(session, {r.user_id for r in runs})
        return [
            {
                "created_at": r.created_at,
                "user": people.get(r.user_id, r.user_id),
                "goal": r.goal,
                "status": r.status,
                "steps": len(r.steps or []),
                "tools": sorted({str(s.get("tool")) for s in r.steps or [] if s.get("tool")}),
                "automation": r.automation_id or "",
                "model": r.model or "",
                "answer": (r.answer or "")[:1000],
            }
            for r in runs
        ], source
    if job.dataset == "resana.insights":
        activity = await insights.daily_rows(session, org_id=job.org_id, days=days)
        return list(activity), source
    if role not in ADMIN_ROLES:
        raise forbidden("only owners and admins export this")
    if job.dataset == "resana.approvals":
        approvals = (
            await session.scalars(
                select(Approval)
                .where(Approval.org_id == job.org_id, Approval.created_at >= since)
                .order_by(Approval.created_at.desc())
                .limit(MAX_ROWS)
            )
        ).all()
        people = await _names(
            session,
            {a.subject for a in approvals if a.subject}
            | {a.decided_by for a in approvals if a.decided_by},
        )
        return [
            {
                "created_at": a.created_at,
                "product": a.product,
                "agent": a.agent,
                "action": a.action,
                "class": a.action_class,
                "status": a.status,
                "summary": a.summary or "",
                "user": people.get(a.subject or "", a.subject or ""),
                "decided_by": people.get(a.decided_by or "", a.decided_by or ""),
                "decided_at": a.decided_at,
            }
            for a in approvals
        ], source
    trail = select(AuditEvent).where(AuditEvent.org_id == job.org_id, AuditEvent.at >= since)
    if job.arguments.get("product"):
        trail = trail.where(AuditEvent.product == str(job.arguments["product"]))
    events = (await session.scalars(trail.order_by(AuditEvent.id.desc()).limit(MAX_ROWS))).all()
    actors = {
        str(e.actor.get("id"))
        for e in events
        if isinstance(e.actor, dict) and e.actor.get("type") == "user"
    }
    people = await _names(session, actors)
    return [
        {
            "at": e.at,
            "product": e.product,
            "actor": _actor(e.actor, people),
            "action": e.action,
            "subject": e.subject or "",
            "details": json.dumps(e.meta, ensure_ascii=False, sort_keys=True) if e.meta else "",
            "hash": e.hash[:16],
        }
        for e in events
    ], source


def _actor(actor: Any, people: dict[str, str]) -> str:
    if not isinstance(actor, dict):
        return ""
    kind = str(actor.get("type") or "")
    ident = str(actor.get("id") or "")
    if kind == "user":
        return people.get(ident, ident)
    behalf = actor.get("on_behalf_of")
    return f"{ident} → {people.get(str(behalf), str(behalf))}" if behalf else ident


def _filename(job: ExportJob) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", job.dataset.lower()).strip("-") or "export"
    return f"resana-{base}-{job.created_at:%Y%m%d-%H%M}.{job.format}"


async def _produce(session: AsyncSession, rt: Runtime, job: ExportJob) -> tuple[User, bytes]:
    user = await session.get(User, job.user_id)
    org = await session.get(Org, job.org_id)
    if user is None or user.disabled_at is not None or org is None:
        raise ProblemError(403, "forbidden", "the person who asked can no longer export")
    role = await _member(session, job.org_id, user)
    if job.dataset in NATIVE:
        items, source = await _native_rows(session, user=user, role=role, job=job)
    else:
        items, source = await _product_rows(session, rt, user=user, job=job)
    locale = str(job.options.get("locale") or "en")
    table = export_formats.build_table(
        items,
        title=job.title,
        locale=locale,
        calendar=str(job.options.get("calendar") or "gregorian"),
        columns=list(job.options.get("columns") or []) or None,
        company=(org.name if locale == "fa" else (org.name_en or org.name)),
        source=source,
        filters=dict(job.arguments or {}),
    )
    if job.format == "pdf" and len(table.rows) > export_formats.PDF_ROW_LIMIT:
        raise ProblemError(
            422,
            "too_many_rows",
            f"a PDF holds up to {export_formats.PDF_ROW_LIMIT} rows; choose Excel or CSV",
        )
    data = await asyncio.to_thread(export_formats.render, table, job.format)
    if len(data) > MAX_BYTES:
        raise ProblemError(413, "too_large", "the export is too large; add a filter")
    stored = await files.store_bytes(
        session,
        rt,
        org_id=job.org_id,
        product="platform",
        name=_filename(job),
        content_type=export_formats.CONTENT_TYPES[job.format],
        data=data,
        owner_user_id=user.id,
        retain_days=RETAIN_DAYS,
    )
    job.status = "done"
    job.file_id = stored.id
    job.size = len(data)
    job.row_count = len(table.rows)
    job.finished_at = _now()
    job.expires_at = job.finished_at + timedelta(days=RETAIN_DAYS)
    await audit.record(
        session,
        org_id=job.org_id,
        product="platform",
        actor={"type": "user", "id": user.id, "via": job.via},
        action="export.completed",
        subject=job.id,
        meta={"dataset": job.dataset, "format": job.format, "rows": job.row_count},
    )
    await session.commit()
    return user, data


async def run_job(rt: Runtime, job_id: str) -> None:
    async with rt.sessionmaker() as session:
        if not await _claim(session, job_id):
            return
        job = await session.get(ExportJob, job_id)
        if job is None:
            return
        started = _now()
        try:
            user, data = await _produce(session, rt, job)
        except ProblemError as exc:
            await session.rollback()
            await _fail(session, job_id, exc.detail or exc.code)
            return
        except Exception:
            log.exception("exports.failed", job_id=job_id)
            await session.rollback()
            await _fail(session, job_id, "the export failed; try again in a moment")
            return
        try:
            await _deliver(session, rt, job=job, user=user, data=data, slow=_now() - started)
        except Exception:
            log.exception("exports.delivery_failed", job_id=job_id)
            await session.rollback()


async def _fail(session: AsyncSession, job_id: str, error: str) -> None:
    await session.execute(
        update(ExportJob)
        .where(ExportJob.id == job_id)
        .values(status="failed", error=error[:500], finished_at=_now())
    )
    await session.commit()


def _page(rt: Runtime, job: ExportJob) -> str:
    return f"{rt.settings.public_url.rstrip('/')}/exports?job={job.id}"


async def _deliver(
    session: AsyncSession,
    rt: Runtime,
    *,
    job: ExportJob,
    user: User,
    data: bytes,
    slow: timedelta,
) -> None:
    if job.schedule_id is None:
        if job.via == "web" and slow < timedelta(seconds=15):
            return
        await comms.notify_users(
            session,
            rt,
            org_id=job.org_id,
            product="platform",
            user_ids=[user.id],
            kind="export.ready",
            title={
                "en": f"Your export is ready: {job.title}",
                "fa": f"خروجی شما آماده است: {job.title}",
            },
            body={
                "en": f"{job.row_count} rows as {job.format.upper()}, available for {RETAIN_DAYS} days.",
                "fa": f"{job.row_count} ردیف در قالب {job.format.upper()}، تا {RETAIN_DAYS} روز در دسترس است.",
            },
            link=_page(rt, job),
        )
        await session.commit()
        return
    schedule = await session.get(ExportSchedule, job.schedule_id)
    if schedule is None:
        return
    people = (
        await session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.org_id == job.org_id,
                User.id.in_(schedule.recipients or [schedule.user_id]),
                User.disabled_at.is_(None),
            )
        )
    ).all()
    if job.file_id is None:
        return
    link = files.signed_url(rt, job.file_id, RETAIN_DAYS * 86400, download=True)
    for person in people:
        fa = person.locale == "fa"
        attachments = (
            [
                Attachment(
                    filename=_filename(job),
                    content_type=export_formats.CONTENT_TYPES[job.format],
                    data=data,
                )
            ]
            if len(data) <= ATTACH_LIMIT
            else None
        )
        await comms.send_platform_email(
            session,
            rt,
            to=person.email,
            name=person.name,
            locale=person.locale,
            org_id=job.org_id,
            attachments=attachments,
            content=EmailContent(
                subject=f"{schedule.name} · {job.finished_at:%Y-%m-%d}"
                if job.finished_at
                else schedule.name,
                heading=schedule.name,
                paragraphs=[
                    (
                        f"خروجی زمان‌بندی‌شده‌ی شما آماده است: {job.row_count} ردیف در قالب {job.format.upper()}."
                        if fa
                        else f"Your scheduled export is ready: {job.row_count} rows as {job.format.upper()}."
                    )
                ],
                button=("دانلود" if fa else "Download", link),
                footnote=(
                    f"لینک تا {RETAIN_DAYS} روز کار می‌کند. زمان‌بندی را در صفحه‌ی خروجی‌ها تغییر دهید."
                    if fa
                    else f"The link works for {RETAIN_DAYS} days. Change the schedule on the Exports page."
                ),
            ),
        )
    await session.commit()


def view(rt: Runtime, job: ExportJob, *, with_link: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": job.id,
        "org_id": job.org_id,
        "dataset": job.dataset,
        "title": job.title,
        "format": job.format,
        "arguments": job.arguments or {},
        "options": job.options or {},
        "via": job.via,
        "status": job.status,
        "rows": job.row_count,
        "size": job.size,
        "error": job.error,
        "schedule_id": job.schedule_id,
        "created_at": job.created_at.isoformat(),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "download_url": None,
    }
    if with_link and job.status == "done" and job.file_id:
        out["download_url"] = files.signed_url(rt, job.file_id, 900, download=True)
    return out


async def load(session: AsyncSession, *, user: User, job_id: str) -> ExportJob:
    job = await session.get(ExportJob, job_id)
    if job is None:
        raise not_found("export")
    role = await role_in(session, job.org_id, user.id)
    if role is None or (job.user_id != user.id and role not in ADMIN_ROLES):
        raise not_found("export")
    return job


async def listing(
    session: AsyncSession, *, user: User, org_id: str, everyone: bool = False, limit: int = 50
) -> list[ExportJob]:
    role = await _member(session, org_id, user)
    query = select(ExportJob).where(ExportJob.org_id == org_id)
    if not (everyone and role in ADMIN_ROLES):
        query = query.where(ExportJob.user_id == user.id)
    return list(
        (await session.scalars(query.order_by(ExportJob.created_at.desc()).limit(limit))).all()
    )


async def delete(session: AsyncSession, rt: Runtime, *, user: User, job_id: str) -> None:
    job = await load(session, user=user, job_id=job_id)
    if job.file_id:
        stored = await session.get(StoredFile, job.file_id)
        if stored is not None:
            await files.delete(session, rt, stored)
    await audit.record(
        session,
        org_id=job.org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="export.deleted",
        subject=job.id,
    )
    await session.delete(job)
    await session.commit()


def next_run(after: datetime, *, cadence: str, weekday: int, day: int, hour: int) -> datetime:
    local = after.astimezone(TEHRAN)
    candidate = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if cadence == "daily":
        if candidate <= local:
            candidate += timedelta(days=1)
    elif cadence == "weekly":
        candidate += timedelta(days=(weekday - candidate.weekday()) % 7)
        if candidate <= local:
            candidate += timedelta(days=7)
    else:
        year, month = candidate.year, candidate.month
        for _ in range(3):
            last = calendar_lib.monthrange(year, month)[1]
            candidate = candidate.replace(year=year, month=month, day=min(day, last))
            if candidate > local:
                break
            month += 1
            if month > 12:
                year, month = year + 1, 1
    return candidate.astimezone(UTC)


async def _schedule_values(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    values: dict[str, Any],
    current: ExportSchedule | None = None,
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    if current is not None:
        merged = {
            "name": current.name,
            "dataset": current.dataset,
            "format": current.format,
            "arguments": current.arguments,
            "options": current.options,
            "cadence": current.cadence,
            "weekday": current.weekday,
            "day": current.day,
            "hour": current.hour,
            "recipients": current.recipients,
            "enabled": current.enabled,
        }
    merged.update({k: v for k, v in values.items() if v is not None})
    if merged.get("cadence") not in CADENCES:
        raise invalid("cadence is daily, weekly or monthly", field="cadence")
    if merged.get("format") not in export_formats.FORMATS:
        raise invalid("format is xlsx, csv, pdf or json", field="format")
    if not 0 <= int(merged.get("weekday", 0)) <= 6:
        raise invalid("weekday is 0 (Monday) to 6 (Sunday)", field="weekday")
    if not 1 <= int(merged.get("day", 1)) <= 31:
        raise invalid("day is 1 to 31", field="day")
    if not 0 <= int(merged.get("hour", 8)) <= 23:
        raise invalid("hour is 0 to 23, Tehran time", field="hour")
    item = await _dataset(session, rt, user=user, org_id=org_id, dataset=str(merged["dataset"]))
    merged["arguments"] = _clean_arguments(dict(merged.get("arguments") or {}), item["fields"])
    org = await session.get(Org, org_id)
    merged["options"] = _clean_options(
        dict(merged.get("options") or {}),
        user,
        workspace.preferences(org) if org is not None else None,
    )
    recipients = [str(r) for r in merged.get("recipients") or [user.id]][:20]
    members = set(
        (
            await session.scalars(
                select(Membership.user_id).where(
                    Membership.org_id == org_id, Membership.user_id.in_(recipients)
                )
            )
        ).all()
    )
    if any(r not in members for r in recipients):
        raise invalid("recipients must be members of the company", field="recipients")
    merged["recipients"] = recipients
    name = str(merged.get("name") or "").strip()
    merged["name"] = name[:120] or f"{item['product_name']} · {item['title']}"
    return merged


async def create_schedule(
    session: AsyncSession, rt: Runtime, *, user: User, org_id: str, values: dict[str, Any]
) -> ExportSchedule:
    await _member(session, org_id, user)
    count = len(
        (
            await session.scalars(select(ExportSchedule.id).where(ExportSchedule.org_id == org_id))
        ).all()
    )
    if count >= SCHEDULES_PER_ORG:
        raise ProblemError(
            409, "limit_reached", f"a company keeps up to {SCHEDULES_PER_ORG} schedules"
        )
    clean = await _schedule_values(session, rt, user=user, org_id=org_id, values=values)
    now = _now()
    row = ExportSchedule(
        id=new_id("exs"),
        org_id=org_id,
        user_id=user.id,
        name=clean["name"],
        dataset=clean["dataset"],
        format=clean["format"],
        arguments=clean["arguments"],
        options=clean["options"],
        cadence=clean["cadence"],
        weekday=int(clean.get("weekday", 0)),
        day=int(clean.get("day", 1)),
        hour=int(clean.get("hour", 8)),
        recipients=clean["recipients"],
        enabled=bool(clean.get("enabled", True)),
        runs=0,
        next_run_at=next_run(
            now,
            cadence=clean["cadence"],
            weekday=int(clean.get("weekday", 0)),
            day=int(clean.get("day", 1)),
            hour=int(clean.get("hour", 8)),
        ),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="export.schedule_created",
        subject=row.id,
        meta={"dataset": row.dataset, "cadence": row.cadence},
    )
    await session.commit()
    return row


async def load_schedule(
    session: AsyncSession, *, user: User, org_id: str, schedule_id: str
) -> ExportSchedule:
    row = await session.get(ExportSchedule, schedule_id)
    if row is None or row.org_id != org_id:
        raise not_found("schedule")
    role = await _member(session, org_id, user)
    if row.user_id != user.id and role not in ADMIN_ROLES:
        raise not_found("schedule")
    return row


async def update_schedule(
    session: AsyncSession,
    rt: Runtime,
    *,
    user: User,
    org_id: str,
    schedule_id: str,
    values: dict[str, Any],
) -> ExportSchedule:
    row = await load_schedule(session, user=user, org_id=org_id, schedule_id=schedule_id)
    clean = await _schedule_values(
        session, rt, user=user, org_id=org_id, values=values, current=row
    )
    for key in ("name", "dataset", "format", "arguments", "options", "cadence", "recipients"):
        setattr(row, key, clean[key])
    row.weekday = int(clean.get("weekday", 0))
    row.day = int(clean.get("day", 1))
    row.hour = int(clean.get("hour", 8))
    row.enabled = bool(clean.get("enabled", True))
    row.next_run_at = next_run(
        _now(), cadence=row.cadence, weekday=row.weekday, day=row.day, hour=row.hour
    )
    row.updated_at = _now()
    await session.commit()
    return row


async def delete_schedule(
    session: AsyncSession, *, user: User, org_id: str, schedule_id: str
) -> None:
    row = await load_schedule(session, user=user, org_id=org_id, schedule_id=schedule_id)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="export.schedule_deleted",
        subject=row.id,
    )
    await session.delete(row)
    await session.commit()


async def schedules(session: AsyncSession, *, user: User, org_id: str) -> list[ExportSchedule]:
    role = await _member(session, org_id, user)
    query = select(ExportSchedule).where(ExportSchedule.org_id == org_id)
    if role not in ADMIN_ROLES:
        query = query.where(ExportSchedule.user_id == user.id)
    return list((await session.scalars(query.order_by(ExportSchedule.created_at))).all())


def schedule_view(row: ExportSchedule) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "dataset": row.dataset,
        "format": row.format,
        "arguments": row.arguments or {},
        "options": row.options or {},
        "cadence": row.cadence,
        "weekday": row.weekday,
        "day": row.day,
        "hour": row.hour,
        "recipients": row.recipients or [],
        "enabled": row.enabled,
        "runs": row.runs,
        "next_run_at": row.next_run_at.isoformat(),
        "last_run_at": row.last_run_at.isoformat() if row.last_run_at else None,
        "last_job_id": row.last_job_id,
        "owner_id": row.user_id,
    }


async def run_schedule_now(
    session: AsyncSession, rt: Runtime, *, user: User, org_id: str, schedule_id: str
) -> ExportJob:
    row = await load_schedule(session, user=user, org_id=org_id, schedule_id=schedule_id)
    return await _fire(session, rt, row, advance=False)


async def _fire(
    session: AsyncSession, rt: Runtime, row: ExportSchedule, *, advance: bool
) -> ExportJob:
    owner = await session.get(User, row.user_id)
    if owner is None:
        raise not_found("schedule owner")
    row.runs += 1
    row.last_run_at = _now()
    if advance:
        row.next_run_at = next_run(
            _now(), cadence=row.cadence, weekday=row.weekday, day=row.day, hour=row.hour
        )
    job = await create_job(
        session,
        rt,
        user=owner,
        org_id=row.org_id,
        dataset=row.dataset,
        fmt=row.format,
        arguments=row.arguments,
        options=row.options,
        title=row.name,
        via="schedule",
        schedule_id=row.id,
        start=False,
    )
    row.last_job_id = job.id
    await session.commit()
    launch(rt, job.id)
    return job


async def fire_due(rt: Runtime, *, limit: int = 10) -> int:
    fired = 0
    async with rt.sessionmaker() as session:
        due = (
            await session.scalars(
                select(ExportSchedule)
                .where(ExportSchedule.enabled.is_(True), ExportSchedule.next_run_at <= _now())
                .order_by(ExportSchedule.next_run_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for row in due:
            try:
                await _fire(session, rt, row, advance=True)
                fired += 1
            except ProblemError as exc:
                log.warning("exports.schedule_failed", schedule_id=row.id, error=exc.detail)
                row.next_run_at = next_run(
                    _now(), cadence=row.cadence, weekday=row.weekday, day=row.day, hour=row.hour
                )
                await session.commit()
    return fired


async def run_queued(rt: Runtime, *, limit: int = 5) -> int:
    async with rt.sessionmaker() as session:
        await session.execute(
            update(ExportJob)
            .where(ExportJob.status == "running", ExportJob.started_at < _now() - STUCK)
            .values(status="failed", error="the export took too long", finished_at=_now())
        )
        await session.commit()
        ids = (
            await session.scalars(
                select(ExportJob.id)
                .where(
                    ExportJob.status == "queued",
                    ExportJob.created_at < _now() - timedelta(seconds=10),
                )
                .order_by(ExportJob.created_at)
                .limit(limit)
            )
        ).all()
    for job_id in ids:
        await run_job(rt, job_id)
    return len(ids)


async def expire(rt: Runtime, *, limit: int = 50) -> int:
    async with rt.sessionmaker() as session:
        old = (
            await session.scalars(
                select(ExportJob)
                .where(ExportJob.status == "done", ExportJob.expires_at < _now())
                .limit(limit)
            )
        ).all()
        for job in old:
            if job.file_id:
                stored = await session.get(StoredFile, job.file_id)
                if stored is not None:
                    await files.delete(session, rt, stored)
            job.status = "expired"
            job.file_id = None
        await session.commit()
    return len(old)


async def wait(session: AsyncSession, job_id: str, *, seconds: float) -> ExportJob | None:
    deadline = asyncio.get_running_loop().time() + seconds
    while True:
        session.expire_all()
        job = await session.get(ExportJob, job_id)
        if job is None or job.status in ("done", "failed"):
            return job
        if asyncio.get_running_loop().time() >= deadline:
            return job
        await asyncio.sleep(0.3)
