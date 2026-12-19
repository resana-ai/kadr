from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Path, Query, Response, UploadFile
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import select

from kadr_platform import audit
from kadr_platform.deps import (
    Authed,
    Caller,
    Db,
    IdemHeader,
    OrgHeader,
    Rt,
    ServiceCaller,
    idempotent,
    org_scope,
    pick_org,
)
from kadr_platform.errors import ProblemError, forbidden, not_found
from kadr_platform.models import Grant, MarketJob, User, WebhookSubscription
from kadr_platform.providers.llm import LlmRequest, LlmUnavailableError
from kadr_platform.services import (
    agents,
    billing,
    consent,
    files,
    gateway,
    marketplace,
    vectors,
    webhooks,
)

router = APIRouter(prefix="/platform/v1", tags=["ecosystem"])


class PolicyIn(BaseModel):
    agent: str = ""
    action: str
    action_class: str | None = Field(
        default=None, validation_alias=AliasChoices("class", "action_class")
    )
    profile: str | None = None
    subject: str | None = Field(
        default=None, validation_alias=AliasChoices("subject", "on_behalf_of")
    )
    org_id: str | None = None
    tenant: str | None = None


class ApprovalIn(PolicyIn):
    summary: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class DecisionIn(BaseModel):
    decision: str
    decided_by: str | None = None
    payload: dict[str, Any] | None = None
    note: str | None = None


class MemoryIn(BaseModel):
    agent: str
    tenant: str
    key: str = Field(min_length=1, max_length=200)
    value: str = Field(max_length=8000)


class HandoffIn(BaseModel):
    model_config = {"extra": "allow"}

    user_id: str | None = None
    file_id: str | None = None
    purpose: str | None = None


class TextCompletionIn(BaseModel):
    prompt: str = Field(max_length=200)
    input: dict[str, Any] = Field(default_factory=dict)
    locale: str = "fa"


class ApplicationIn(BaseModel):
    org_id: str | None = None
    job_id: str
    candidate_user_id: str
    grant_id: str | None = None
    source: str | None = Field(default=None, max_length=40)
    answers: list[dict[str, Any]] = Field(default_factory=list, max_length=50)


class AliasWebhookIn(BaseModel):
    org_id: str | None = None
    url: str
    events: list[str]
    description: str | None = None


def _product(who: Caller) -> str:
    if not who.product:
        raise forbidden("this endpoint is for product services")
    return who.product


@router.post("/policies/check")
async def check_policy(body: PolicyIn, who: ServiceCaller, session: Db) -> dict[str, Any]:
    return await agents.check_policy(
        session,
        product=_product(who),
        agent=body.agent or _product(who),
        action=body.action,
        declared_class=body.action_class,
        profile=body.profile,
        org_id=pick_org(
            body.org_id, body.tenant if (body.tenant or "").startswith("org_") else None
        ),
        subject=body.subject,
    )


@router.post("/approvals", status_code=201)
async def request_approval(
    body: ApprovalIn, who: ServiceCaller, session: Db, org: OrgHeader = None, key: IdemHeader = None
) -> dict[str, Any]:
    product = _product(who)
    candidate = pick_org(
        org, body.org_id, body.tenant if (body.tenant or "").startswith("org_") else None
    )
    org_id = await org_scope(session, who, candidate) if candidate else None
    row, _ = await agents.request_approval(
        session,
        product=product,
        agent=body.agent or product,
        org_id=org_id,
        tenant=body.tenant or org_id,
        subject=body.subject,
        action=body.action,
        declared_class=body.action_class,
        summary=body.summary,
        payload=body.payload,
        idempotency_key=key,
    )
    return agents.view(row)


@router.get("/approvals")
async def list_approvals(
    who: Authed,
    session: Db,
    org: OrgHeader = None,
    status: str | None = None,
    agent: str | None = None,
    subject: str | None = None,
    tenant: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    if who.user is not None:
        rows = await agents.list_for_user(
            session, who.user.id, status=status, agent=agent, limit=limit
        )
    else:
        rows = await agents.list_for_product(
            session,
            _product(who),
            org_id=pick_org(org),
            tenant=tenant,
            status=status,
            subject=subject,
            limit=limit,
        )
    return {"items": [agents.view(r) for r in rows]}


@router.get("/approvals/{approval_id}")
async def get_approval(approval_id: str, who: Authed, session: Db) -> dict[str, Any]:
    row = await agents.get_approval(session, approval_id)
    if who.user is not None:
        if not await agents.can_decide(session, row, who.user.id):
            raise not_found("approval")
    elif row.product != who.product:
        raise not_found("approval")
    return agents.view(row)


@router.post("/approvals/{approval_id}/decision")
async def decide(approval_id: str, body: DecisionIn, who: Authed, session: Db) -> dict[str, Any]:
    row = await agents.get_approval(session, approval_id)
    if who.user is not None:
        if not await agents.can_decide(session, row, who.user.id):
            raise forbidden("only the person this approval is for, or an org admin, can decide")
        decided_by = who.user.id
    else:
        if row.product != who.product:
            raise not_found("approval")
        decided_by = body.decided_by or who.client_id
    row = await agents.decide_approval(
        session,
        row,
        decision=body.decision,
        decided_by=decided_by,
        payload=body.payload or ({"note": body.note} if body.note else None),
        actor=who.actor,
    )
    return agents.view(row)


@router.get("/agents/memory")
async def get_memory(who: ServiceCaller, session: Db, agent: str, tenant: str) -> dict[str, Any]:
    rows = await agents.memory(session, _product(who), agent, tenant)
    return {"items": [agents.memory_view(r) for r in rows]}


@router.put("/agents/memory")
async def put_memory(body: MemoryIn, who: ServiceCaller, session: Db) -> dict[str, Any]:
    row = await agents.remember(
        session, _product(who), body.agent, body.tenant, body.key, body.value
    )
    return agents.memory_view(row)


@router.delete("/agents/memory/{item_id}", status_code=204)
async def delete_memory(item_id: str, who: ServiceCaller, session: Db) -> Response:
    await agents.forget(session, _product(who), item_id)
    return Response(status_code=204)


@router.get("/products/{product}/hires/{ref_id}")
async def product_hire(
    product: str, ref_id: str, who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, pick_org(org))
    hire = await gateway.fetch_hire(session, rt, product=product, ref_id=ref_id, org_id=org_id)
    if hire is None:
        raise not_found("hire")
    await audit.record(
        session,
        org_id=org_id,
        product=_product(who),
        actor=who.actor,
        action="gateway.hire_read",
        subject=f"{product}:{ref_id}",
    )
    return hire


@router.post("/products/{product}/handoffs", status_code=201)
async def product_handoff(
    product: str, body: HandoffIn, who: ServiceCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, pick_org(org)) if pick_org(org) else None
    result = await gateway.handoff(
        session,
        rt,
        product=product,
        payload={**body.model_dump(exclude_none=True), "from_product": _product(who)},
        org_id=org_id,
    )
    await audit.record(
        session,
        org_id=org_id,
        product=_product(who),
        actor=who.actor,
        action="gateway.handoff",
        subject=product,
    )
    return result


@router.get("/reference/labor-law/packs")
async def labor_law_current(
    who: Authed, as_of: date | None = None, year: int | None = None
) -> dict[str, Any]:
    pack = gateway.labor_law_pack(as_of=as_of, year=year)
    if pack is None:
        raise not_found("labor law pack")
    return pack


@router.get("/reference/labor-law/packs/{version}")
async def labor_law_version(version: str, who: Authed) -> dict[str, Any]:
    year = version.split(".", 1)[0]
    pack = gateway.labor_law_pack(year=int(year)) if year.isdigit() else None
    if pack is None or ("." in version and pack["version"] != version):
        raise not_found("labor law pack")
    return pack


@router.post("/files/direct", status_code=201)
async def upload_direct(
    who: Authed,
    session: Db,
    rt: Rt,
    file: Annotated[UploadFile, File()],
    org: OrgHeader = None,
    purpose: Annotated[str, Form()] = "",
    org_id: Annotated[str, Form()] = "",
) -> dict[str, Any]:
    candidate = pick_org(org, org_id)
    scoped = await org_scope(session, who, candidate) if candidate else None
    data = await file.read(rt.settings.max_upload_bytes + 1)
    if len(data) > rt.settings.max_upload_bytes:
        raise ProblemError(413, "too_large", "the file is larger than the upload limit")
    stored = await files.store_bytes(
        session,
        rt,
        org_id=scoped,
        product=who.product_or_platform,
        name=file.filename or purpose or "upload",
        content_type=file.content_type or "application/octet-stream",
        data=data,
        owner_user_id=who.user.id if who.user else None,
    )
    scan = {"clean": "clean", "infected": "infected"}.get(stored.scan_status, "pending")
    return {"file_id": stored.id, "scan": scan, **files.info(stored)}


@router.delete("/grants/{grant_id}", status_code=204)
async def revoke_grant(grant_id: str, who: ServiceCaller, session: Db) -> Response:
    grant = await session.get(Grant, grant_id)
    if grant is None or grant.product != who.product:
        raise not_found("grant")
    await consent.revoke(session, grant)
    return Response(status_code=204)


@router.post("/ai/completions")
async def text_completion(body: TextCompletionIn, who: ServiceCaller, rt: Rt) -> dict[str, Any]:
    if not rt.llm.configured:
        raise ProblemError(503, "ai_unavailable", "no language model is configured")
    text = str(body.input.get("text") or "")[:6000]
    fields = {k: v for k, v in (body.input.get("fields") or {}).items() if isinstance(v, str | int)}
    request = LlmRequest(
        system=(
            f"You are the writing assistant of the {who.product} product on Resana. "
            f"Task: {body.prompt}. Keep every fact from the input, add none, keep it respectful "
            "and inclusive, and answer in the language of the input "
            f"(default {'Persian' if body.locale == 'fa' else 'English'})."
        ),
        user=f"Text:\n{text}\n\nKnown fields: {fields}",
        schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["output"],
            "properties": {"output": {"type": "string"}},
        },
        schema_name="text_completion",
        temperature=0.2,
        max_tokens=1200,
        tags=(f"product:{who.product}", "prompt:text_completion"),
    )
    try:
        result = await rt.llm.complete(request)
    except LlmUnavailableError as exc:
        raise ProblemError(503, "ai_unavailable", "the language model is not available") from exc
    return {"output": str(result.output.get("output", "")), "model": result.model}


async def _alias_org(session: Db, who: Caller, org: str | None, org_id: str | None) -> str:
    return await org_scope(session, who, pick_org(org, org_id))


@router.get("/webhooks")
async def alias_list_webhooks(
    who: Authed, session: Db, org: OrgHeader = None, org_id: str | None = None
) -> dict[str, Any]:
    scoped = await _alias_org(session, who, org, org_id)
    product = await billing.resolve_product(session, None, who.product)
    rows = (
        await session.scalars(
            select(WebhookSubscription)
            .where(
                WebhookSubscription.org_id == scoped,
                WebhookSubscription.product == product,
                WebhookSubscription.status != "deleted",
            )
            .order_by(WebhookSubscription.created_at)
        )
    ).all()
    return {"items": [webhooks.view(r) for r in rows]}


@router.post("/webhooks", status_code=201)
async def alias_create_webhook(
    body: AliasWebhookIn, who: Authed, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    scoped = await _alias_org(session, who, org, body.org_id)
    sub, secret = await webhooks.create(
        session,
        rt,
        org_id=scoped,
        product=await billing.resolve_product(session, None, who.product),
        url=body.url,
        events=body.events,
        actor=who.actor,
        description=body.description,
    )
    return webhooks.view(sub, secret=secret)


@router.delete("/webhooks/{sub_id}", status_code=204)
async def alias_delete_webhook(
    sub_id: str, who: Authed, session: Db, org: OrgHeader = None, org_id: str | None = None
) -> Response:
    scoped = await _alias_org(session, who, org, org_id)
    sub = await webhooks.get(session, scoped, sub_id)
    sub.status = "deleted"
    return Response(status_code=204)


@router.post("/webhooks/{sub_id}/test")
async def alias_test_webhook(
    sub_id: str,
    who: Authed,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    scoped = await _alias_org(session, who, org, str((body or {}).get("org_id") or "") or None)
    sub = await webhooks.get(session, scoped, sub_id)
    return webhooks.delivery_view(await webhooks.send_test(session, rt, sub))


@router.post("/applications", status_code=201)
async def apply_on_behalf(
    body: ApplicationIn,
    who: ServiceCaller,
    session: Db,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> Any:
    org_id = await org_scope(session, who, pick_org(org, body.org_id))
    job = await session.get(MarketJob, body.job_id)
    if job is None:
        job = await session.scalar(
            select(MarketJob).where(
                MarketJob.org_id == org_id, MarketJob.external_id == body.job_id
            )
        )
    if job is None or job.org_id != org_id:
        raise not_found("job")
    user = await session.get(User, body.candidate_user_id)
    if user is None or user.disabled_at is not None:
        raise not_found("candidate")
    found_job, candidate = job, user

    async def compute() -> dict[str, Any]:
        application = await marketplace.apply_for(
            session,
            job=found_job,
            user=candidate,
            grant_id=body.grant_id,
            source=body.source or _product(who),
            answers=body.answers,
        )
        return {
            "id": application.id,
            "application_id": application.id,
            "job_id": found_job.id,
            "status": application.status,
        }

    return await idempotent(
        session,
        scope=f"applications:{_product(who)}:{org_id}",
        key=key,
        status_code=201,
        compute=compute,
    )


Meta = dict[str, str | int | float | bool]
DocId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_.:-]{1,120}$")]


class VectorDocumentIn(BaseModel):
    text: str = Field(min_length=1, max_length=60_000)
    title: str = Field(default="", max_length=300)
    metadata: Meta = Field(default_factory=dict, max_length=20)


class VectorSearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)
    metadata: Meta = Field(default_factory=dict, max_length=10)


async def _vector_scope(
    session: Db, who: Caller, collection: str, org: str | None, org_id: str | None
) -> vectors.Scope:
    candidate = pick_org(org, org_id)
    if not candidate:
        raise ProblemError(400, "org-required", "X-Resana-Org names the organisation")
    if not who.product:
        raise forbidden("vectors belong to a product")
    scoped = await org_scope(session, who, candidate)
    return vectors.Scope(who.product, scoped, vectors.check_collection(collection))


@router.put("/vectors/{collection}/documents/{doc_id}")
async def put_vector_document(
    collection: str,
    doc_id: DocId,
    body: VectorDocumentIn,
    who: ServiceCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    org_id: str | None = None,
) -> dict[str, Any]:
    scope = await _vector_scope(session, who, collection, org, org_id)
    return await vectors.index(
        session,
        rt,
        scope,
        doc_id=doc_id,
        text=body.text,
        title=body.title,
        metadata=dict(body.metadata),
    )


@router.delete("/vectors/{collection}/documents/{doc_id}", status_code=204)
async def delete_vector_document(
    collection: str,
    doc_id: DocId,
    who: ServiceCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    org_id: str | None = None,
) -> Response:
    scope = await _vector_scope(session, who, collection, org, org_id)
    await vectors.remove(session, rt, scope, doc_id)
    return Response(status_code=204)


@router.post("/vectors/{collection}/search")
async def search_vectors(
    collection: str,
    body: VectorSearchIn,
    who: ServiceCaller,
    session: Db,
    rt: Rt,
    org: OrgHeader = None,
    org_id: str | None = None,
) -> dict[str, Any]:
    scope = await _vector_scope(session, who, collection, org, org_id)
    return await vectors.search(
        session, rt, scope, query=body.query, limit=body.limit, metadata=dict(body.metadata)
    )
