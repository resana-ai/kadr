from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select

from kadr_platform import audit
from kadr_platform.errors import ProblemError
from kadr_platform.integrations import hub
from kadr_platform.models import (
    AuditEvent,
    Org,
    Payment,
    Product,
    VerificationRequest,
    WebhookSubscription,
)
from kadr_platform.services import billing, connectors, orgs, workspace
from kadr_platform.services.orgs import MANAGERS, ROLES
from kadr_platform.web.core import Visit, Visitor, check_csrf, redirect, render
from kadr_platform.web.routes_account import save_upload

router = APIRouter(include_in_schema=False)
Text = Annotated[str, Form()]
OptText = Annotated[str, Form()]


def _error_text(v: Visitor, exc: ProblemError) -> str:
    key = f"errors.{exc.code}"
    return v.t(key) if v.t.has(key) else exc.detail


async def _load(v: Visitor, org_id: str) -> tuple[Org, str] | Response:
    if v.user is None:
        query = v.request.url.path
        return redirect(v, f"/signin?{urlencode({'next': query})}")
    role = await orgs.role_of(v.session, org_id, v.me.id)
    if role is None:
        return render(
            v,
            "error.html",
            status=404,
            title=v.t("errors.not_found_title"),
            message=v.t("errors.org_not_found"),
        )
    return await orgs.get_org(v.session, org_id), role


async def _context(v: Visitor, org: Org, role: str) -> dict[str, Any]:
    product_rows = (await v.session.scalars(select(Product))).all()
    return {"org": org, "role": role, "manager": role in MANAGERS, "products": product_rows}


@router.get("/orgs/{org_id}", response_model=None)
async def overview(
    org_id: str, v: Visit, created: str = "", joined: str = "", saved: str = ""
) -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    ctx = await _context(v, org, role)
    members = await orgs.members(v.session, org.id, include_invited=False)
    subscriptions = []
    for product in ctx["products"]:
        sub, plan = await billing.subscription(v.session, org.id, product.id)
        if sub and plan:
            subscriptions.append(
                (product, plan, sub, await billing.usage(v.session, org.id, product.id))
            )
    notice = None
    if created:
        notice = v.t("org.created_notice")
    elif joined:
        notice = v.t("org.joined_notice")
    elif saved:
        notice = v.t("account.saved")
    return render(
        v,
        "orgs/overview.html",
        section="overview",
        members_count=len(members),
        subscriptions=subscriptions,
        notice=notice,
        **ctx,
    )


@router.post("/orgs/{org_id}", response_model=None)
async def save(org_id: str, v: Visit) -> Response:
    form = await v.request.form()
    check_csrf(v, str(form.get("csrf") or ""))
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    if role not in MANAGERS:
        return redirect(v, f"/orgs/{org_id}")
    changes = {
        k: str(form.get(k) or "")
        for k in (
            "name",
            "name_en",
            "website",
            "industry",
            "size",
            "city",
            "about_fa",
            "about_en",
            "brand_color",
        )
    }
    logo = form.get("logo")
    try:
        if isinstance(logo, UploadFile) and logo.filename:
            changes["logo_file_id"] = await _store_logo(v, org, logo)
        await orgs.update_org(v.session, org, v.me, changes)
    except ProblemError as exc:
        ctx = await _context(v, org, role)
        return render(
            v,
            "orgs/overview.html",
            status=exc.status,
            section="overview",
            members_count=0,
            subscriptions=[],
            error=_error_text(v, exc),
            **ctx,
        )
    return redirect(v, f"/orgs/{org_id}?saved=1")


async def _store_logo(v: Visitor, org: Org, logo: UploadFile) -> str:
    data = await logo.read(v.rt.settings.max_upload_bytes + 1)
    stored = await save_upload(v, data, logo.filename or "logo", logo.content_type or "image/png")
    if not stored.content_type.startswith("image/"):
        raise ProblemError(415, "unsupported_media_type", "the logo must be an image")
    stored.org_id = org.id
    return stored.id


@router.get("/orgs/{org_id}/members", response_model=None)
async def members(org_id: str, v: Visit, invited: str = "") -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    ctx = await _context(v, org, role)
    seats = await billing.seat_limit(v.session, org.id)
    return render(
        v,
        "orgs/members.html",
        section="members",
        people=await orgs.members(v.session, org.id),
        roles=ROLES,
        seats=seats,
        notice=v.t("org.invited_notice") if invited else None,
        **ctx,
    )


@router.post("/orgs/{org_id}/members/invite", response_model=None)
async def invite(
    org_id: str, v: Visit, email: Text, role: Text, csrf: Text, name: OptText = ""
) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, my_role = loaded
    try:
        await orgs.invite(
            v.session, v.rt, org_id=org.id, actor=v.me, email=email, role=role, name=name or None
        )
    except ProblemError as exc:
        await v.rollback(org)
        ctx = await _context(v, org, my_role)
        return render(
            v,
            "orgs/members.html",
            status=exc.status,
            section="members",
            people=await orgs.members(v.session, org.id),
            roles=ROLES,
            seats=await billing.seat_limit(v.session, org.id),
            error=_error_text(v, exc),
            **ctx,
        )
    return redirect(v, f"/orgs/{org_id}/members?invited=1")


@router.post("/orgs/{org_id}/members/{user_id}/role", response_model=None)
async def change_role(org_id: str, user_id: str, v: Visit, role: Text, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, my_role = loaded
    try:
        await orgs.change_role(v.session, org_id=org.id, actor=v.me, user_id=user_id, role=role)
    except ProblemError as exc:
        await v.rollback(org)
        ctx = await _context(v, org, my_role)
        return render(
            v,
            "orgs/members.html",
            status=exc.status,
            section="members",
            people=await orgs.members(v.session, org.id),
            roles=ROLES,
            seats=None,
            error=_error_text(v, exc),
            **ctx,
        )
    return redirect(v, f"/orgs/{org_id}/members")


@router.post("/orgs/{org_id}/members/{user_id}/remove", response_model=None)
async def remove(org_id: str, user_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, my_role = loaded
    try:
        await orgs.remove_member(v.session, org_id=org.id, actor=v.me, user_id=user_id)
    except ProblemError as exc:
        await v.rollback(org)
        ctx = await _context(v, org, my_role)
        return render(
            v,
            "orgs/members.html",
            status=exc.status,
            section="members",
            people=await orgs.members(v.session, org.id),
            roles=ROLES,
            seats=None,
            error=_error_text(v, exc),
            **ctx,
        )
    if user_id == v.me.id:
        return redirect(v, "/account")
    return redirect(v, f"/orgs/{org_id}/members")


@router.post("/orgs/{org_id}/invitations/{invitation_id}/revoke", response_model=None)
async def revoke_invite(org_id: str, invitation_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    await orgs.revoke_invitation(v.session, org_id=org_id, actor=v.me, invitation_id=invitation_id)
    return redirect(v, f"/orgs/{org_id}/members")


@router.get("/orgs/{org_id}/billing", response_model=None)
async def billing_page(
    org_id: str, v: Visit, product: str = "", paid: str = "", failed: str = ""
) -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    ctx = await _context(v, org, role)
    product = await billing.resolve_product(v.session, product or None)
    catalog = (await v.session.scalars(select(Product).order_by(Product.created_at))).all()
    sub, plan = await billing.subscription(v.session, org.id, product)
    payments = (
        await v.session.scalars(
            select(Payment)
            .where(Payment.org_id == org.id)
            .order_by(Payment.created_at.desc())
            .limit(20)
        )
    ).all()
    notice = v.t("billing.paid_notice") if paid else None
    error = v.t("billing.failed_notice") if failed else None
    return render(
        v,
        "orgs/billing.html",
        section="billing",
        product=product,
        limit_info=next((p.limits for p in catalog if p.id == product), {}),
        plans=await billing.plans(v.session, product),
        current_plan=plan,
        subscription=sub,
        usage=await billing.usage(v.session, org.id, product),
        payments=payments,
        payments_enabled=v.rt.payments is not None,
        notice=notice,
        error=error,
        **{**ctx, "products": catalog},
    )


@router.post("/orgs/{org_id}/billing/checkout", response_model=None)
async def checkout(
    org_id: str, v: Visit, plan_id: Text, period: Text, csrf: Text, product: OptText = ""
) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    if role not in ("owner", "admin"):
        return redirect(v, f"/orgs/{org_id}/billing")
    try:
        product = await billing.resolve_product(v.session, product or None)
        url = await billing.start_checkout(
            v.session,
            v.rt,
            org_id=org.id,
            product=product,
            plan_id=plan_id,
            period=period,
            user=v.me,
        )
    except ProblemError as exc:
        await v.session.commit()
        return redirect(v, f"/orgs/{org_id}/billing?failed={exc.code}")
    return redirect(v, url)


@router.get("/billing/callback/{payment_id}", response_model=None)
async def callback(
    payment_id: str,
    v: Visit,
    authority: Annotated[str, Query(alias="Authority")] = "",
    status: Annotated[str, Query(alias="Status")] = "",
) -> Response:
    try:
        payment = await billing.finish_checkout(
            v.session, v.rt, payment_id=payment_id, authority=authority, status=status
        )
    except ProblemError:
        return render(
            v,
            "error.html",
            status=400,
            title=v.t("billing.failed_title"),
            message=v.t("billing.failed_notice"),
        )
    flag = "paid=1" if payment.status == "paid" else "failed=1"
    return redirect(v, f"/orgs/{payment.org_id}/billing?{flag}")


async def _services(v: Visitor, org: Org) -> dict[str, Any]:
    rows = await hub.listing(v.session, org.id, user_id=v.me.id)
    linked: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.kind == hub.KIND and row.user_id is None:
            shown = hub.view(v.rt, row)
            linked.setdefault(shown["provider"], []).append(shown)
    services = hub.catalogue(v.rt)
    categories = list(dict.fromkeys(s["category"] for s in services))
    return {"services": services, "linked": linked, "categories": categories}


def _service_notice(v: Visitor, connected: str, checked: str, status: str) -> str | None:
    if status == "connected" or connected:
        return str(v.t("integrations.connected"))
    if checked == "active":
        return str(v.t("integrations.checked_ok"))
    return None


def _service_error(v: Visitor, checked: str, status: str) -> str | None:
    if status == "error":
        return str(v.t("integrations.signin_failed"))
    if checked and checked != "active":
        return str(v.t("integrations.checked_failed"))
    return None


async def _integrations_page(
    v: Visitor,
    org: Org,
    role: str,
    *,
    status_code: int = 200,
    notice: str | None = None,
    error: str | None = None,
) -> Response:
    ctx = await _context(v, org, role)
    hooks = (
        await v.session.scalars(
            select(WebhookSubscription).where(
                WebhookSubscription.org_id == org.id, WebhookSubscription.status != "deleted"
            )
        )
    ).all()
    return render(
        v,
        "orgs/integrations.html",
        status=status_code,
        section="integrations",
        connections=[
            c
            for c in await connectors.list_connections(v.session, org.id)
            if c.kind != hub.KIND and c.provider in connectors.MESSENGERS
        ],
        providers=connectors.MESSENGERS,
        hooks=hooks,
        notice=notice,
        error=error,
        **await _services(v, org),
        **ctx,
    )


@router.get("/orgs/{org_id}/integrations", response_model=None)
async def integrations(
    org_id: str, v: Visit, connected: str = "", checked: str = "", status: str = ""
) -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    return await _integrations_page(
        v,
        org,
        role,
        notice=_service_notice(v, connected, checked, status),
        error=_service_error(v, checked, status),
    )


@router.get("/integrations", response_model=None)
async def my_integrations(v: Visit) -> Response:
    if v.user is None:
        return redirect(v, f"/signin?{urlencode({'next': '/integrations'})}")
    mine = [m for m in await orgs.my_orgs(v.session, v.me.id) if m.get("role")]
    managed = [m for m in mine if m["role"] in MANAGERS]
    chosen = next(iter(managed or mine), None)
    if chosen is None:
        return redirect(v, "/account")
    return redirect(v, f"/orgs/{chosen['id']}/integrations")


def _home(v: Visitor, org_id: str) -> str:
    return f"{v.rt.settings.public_url.rstrip('/')}/orgs/{org_id}/integrations"


@router.post("/orgs/{org_id}/integrations/services/{provider}", response_model=None)
async def connect_service(org_id: str, provider: str, v: Visit) -> Response:
    form = await v.request.form()
    check_csrf(v, str(form.get("csrf") or ""))
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    driver = hub.DRIVERS.get(provider)
    if driver is None:
        return await _integrations_page(
            v, org, role, status_code=404, error=v.t("integrations.unknown_service")
        )
    given = {f.name: str(form.get(f.name) or "").strip() for f in driver.provider.fields}
    try:
        _, url = await hub.create(
            v.session,
            v.rt,
            org_id=org.id,
            actor=v.me,
            provider=provider,
            credentials={
                f.name: given[f.name] for f in driver.provider.fields if f.secret and given[f.name]
            },
            config={
                f.name: given[f.name]
                for f in driver.provider.fields
                if not f.secret and given[f.name]
            },
            personal=False,
            return_to=_home(v, org.id),
            scopes=None,
        )
    except ProblemError as exc:
        await v.rollback(org)
        return await _integrations_page(
            v, org, role, status_code=exc.status, error=_error_text(v, exc)
        )
    if url:
        return RedirectResponse(url, status_code=303)
    return redirect(v, f"/orgs/{org_id}/integrations?connected=1")


@router.post("/orgs/{org_id}/integrations/services/{connection_id}/check", response_model=None)
async def check_service(org_id: str, connection_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    if role not in MANAGERS:
        return await _integrations_page(
            v, org, role, status_code=403, error=v.t("errors.forbidden")
        )
    try:
        connection = await hub.get(v.session, org.id, connection_id, user_id=v.me.id)
    except ProblemError as exc:
        return await _integrations_page(
            v, org, role, status_code=exc.status, error=_error_text(v, exc)
        )
    seen = await hub.check(v.session, v.rt, connection)
    return redirect(v, f"/orgs/{org_id}/integrations?{urlencode({'checked': seen['status']})}")


@router.post(
    "/orgs/{org_id}/integrations/services/{connection_id}/reauthorize", response_model=None
)
async def reauthorize_service(org_id: str, connection_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    try:
        url = await hub.reauthorize(
            v.session,
            v.rt,
            org_id=org.id,
            actor=v.me,
            connection_id=connection_id,
            return_to=_home(v, org.id),
        )
    except ProblemError as exc:
        return await _integrations_page(
            v, org, role, status_code=exc.status, error=_error_text(v, exc)
        )
    return RedirectResponse(url, status_code=303)


@router.post("/orgs/{org_id}/integrations/services/{connection_id}/remove", response_model=None)
async def remove_service(org_id: str, connection_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    try:
        await hub.revoke(v.session, org_id=org.id, actor=v.me, connection_id=connection_id)
    except ProblemError as exc:
        return await _integrations_page(
            v, org, role, status_code=exc.status, error=_error_text(v, exc)
        )
    return redirect(v, f"/orgs/{org_id}/integrations")


@router.post("/orgs/{org_id}/integrations", response_model=None)
async def connect(
    org_id: str, v: Visit, provider: Text, bot_token: Text, channel: Text, csrf: Text
) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    try:
        await connectors.connect_messenger(
            v.session,
            v.rt,
            org_id=org.id,
            actor=v.me,
            provider=provider,
            token=bot_token,
            channel=channel,
        )
    except ProblemError as exc:
        await v.rollback(org)
        return await _integrations_page(
            v, org, role, status_code=exc.status, error=_error_text(v, exc)
        )
    return redirect(v, f"/orgs/{org_id}/integrations?connected=1")


@router.post("/orgs/{org_id}/integrations/{connection_id}/remove", response_model=None)
async def disconnect(org_id: str, connection_id: str, v: Visit, csrf: Text) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    await connectors.revoke(v.session, org_id=org_id, actor=v.me, connection_id=connection_id)
    return redirect(v, f"/orgs/{org_id}/integrations")


@router.get("/orgs/{org_id}/verification", response_model=None)
async def verification(org_id: str, v: Visit, submitted: str = "") -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    ctx = await _context(v, org, role)
    requests = (
        await v.session.scalars(
            select(VerificationRequest)
            .where(VerificationRequest.org_id == org.id)
            .order_by(VerificationRequest.submitted_at.desc())
        )
    ).all()
    return render(
        v,
        "orgs/verification.html",
        section="verification",
        requests=requests,
        form={},
        notice=v.t("verification.submitted") if submitted else None,
        **ctx,
    )


@router.post("/orgs/{org_id}/verification", response_model=None)
async def submit_verification(
    org_id: str,
    v: Visit,
    legal_name: Text,
    national_id: Text,
    csrf: Text,
    registration_number: OptText = "",
    website: OptText = "",
    domain_email: OptText = "",
    document: Annotated[UploadFile | None, File()] = None,
) -> Response:
    check_csrf(v, csrf)
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    try:
        file_ids: list[str] = []
        if document is not None and document.filename:
            stored = await save_upload(
                v,
                await document.read(v.rt.settings.max_upload_bytes + 1),
                document.filename,
                document.content_type or "application/pdf",
            )
            stored.org_id = org.id
            file_ids.append(stored.id)
        await orgs.request_verification(
            v.session,
            org_id=org.id,
            actor=v.me,
            legal_name=legal_name,
            national_id=national_id,
            registration_number=registration_number,
            website=website,
            domain_email=domain_email,
            document_file_ids=file_ids,
        )
    except ProblemError as exc:
        await v.rollback(org)
        ctx = await _context(v, org, role)
        return render(
            v,
            "orgs/verification.html",
            status=exc.status,
            section="verification",
            requests=[],
            form={
                "legal_name": legal_name,
                "national_id": national_id,
                "registration_number": registration_number,
                "website": website,
                "domain_email": domain_email,
            },
            error=_error_text(v, exc),
            **ctx,
        )
    return redirect(v, f"/orgs/{org_id}/verification?submitted=1")


@router.get("/orgs/{org_id}/audit", response_model=None)
async def audit_page(org_id: str, v: Visit, product: str = "") -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    ctx = await _context(v, org, role)
    if role not in MANAGERS:
        return redirect(v, f"/orgs/{org_id}")
    query = select(AuditEvent).where(AuditEvent.org_id == org.id)
    if product:
        query = query.where(AuditEvent.product == product)
    events = (await v.session.scalars(query.order_by(AuditEvent.id.desc()).limit(200))).all()
    intact, count = await audit.verify_chain(v.session, org.id)
    return render(
        v,
        "orgs/audit.html",
        section="audit",
        events=events,
        intact=intact,
        count=count,
        product_filter=product,
        **ctx,
    )


async def _workspace_page(
    v: Visitor, org: Org, role: str, *, status: int = 200, **extra: Any
) -> Response:
    ctx = await _context(v, org, role)
    return render(
        v,
        "orgs/workspace.html",
        status=status,
        section="workspace",
        prefs=workspace.preferences(org),
        choices=workspace.CHOICES,
        presets=workspace.PRESETS,
        **extra,
        **ctx,
    )


@router.get("/orgs/{org_id}/workspace", response_model=None)
async def workspace_page(org_id: str, v: Visit, saved: str = "") -> Response:
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    return await _workspace_page(v, org, role, notice=v.t("account.saved") if saved else None)


@router.post("/orgs/{org_id}/workspace", response_model=None)
async def workspace_save(org_id: str, v: Visit) -> Response:
    form = await v.request.form()
    check_csrf(v, str(form.get("csrf") or ""))
    loaded = await _load(v, org_id)
    if isinstance(loaded, Response):
        return loaded
    org, role = loaded
    if role not in MANAGERS:
        return redirect(v, f"/orgs/{org_id}/workspace")
    values: dict[str, Any] = {
        key: str(form.get(key) or "") or None
        for key in ("locale", "calendar", "week_start", "digits", "density")
    }
    values["apply_brand"] = form.get("apply_brand") == "1"
    values["brand_color"] = str(form.get("brand_color") or "")
    try:
        await workspace.save(v.session, org, v.me, values)
    except ProblemError as exc:
        await v.rollback(org)
        return await _workspace_page(v, org, role, status=exc.status, error=_error_text(v, exc))
    await v.session.commit()
    return redirect(v, f"/orgs/{org_id}/workspace?saved=1")
