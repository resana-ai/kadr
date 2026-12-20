import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog
from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_common.text import normalize_fa, to_ascii_digits
from kadr_platform import outbox
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import AiCall, PromptVersion
from kadr_platform.providers.embeddings import EmbeddingUnavailableError, cosine
from kadr_platform.providers.llm import LlmRequest, LlmUnavailableError
from kadr_platform.runtime import Runtime
from kadr_platform.services import billing

log = structlog.get_logger(__name__)

_ENV = SandboxedEnvironment(
    undefined=StrictUndefined, autoescape=False, trim_blocks=True, lstrip_blocks=True
)
_ENV.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False, indent=2)
_ENV.filters["numbered"] = lambda lines, prefix="L": "\n".join(
    f"{prefix}{index}: {line}" for index, line in enumerate(lines, start=1)
)

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("IBAN", re.compile(r"\bIR\d{2}[\s-]?(?:\d{4}[\s-]?){5}\d{2}\b", re.IGNORECASE)),
    ("CARD", re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b")),
    ("PHONE", re.compile(r"(?:\+98|0098|0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}\b")),
    ("NATIONAL_ID", re.compile(r"\b\d{3}-?\d{6}-?\d\b")),
)


def _valid_national_code(digits: str) -> bool:
    if len(digits) != 10 or len(set(digits)) == 1:
        return False
    check = int(digits[9])
    total = sum(int(digits[i]) * (10 - i) for i in range(9)) % 11
    return check == total if total < 2 else check == 11 - total


@dataclass(slots=True)
class Masker:
    mapping: dict[str, str]

    @classmethod
    def new(cls) -> Masker:
        return cls({})

    def mask(self, text: str) -> str:
        reverse = {v: k for k, v in self.mapping.items()}

        def substitute(kind: str) -> Any:
            def apply(match: re.Match[str]) -> str:
                value = match.group(0)
                if kind == "NATIONAL_ID" and not _valid_national_code(re.sub(r"\D", "", value)):
                    return value
                if value in reverse:
                    return reverse[value]
                token = f"[{kind}_{len(self.mapping) + 1}]"
                self.mapping[token] = value
                reverse[value] = token
                return token

            return apply

        converted = to_ascii_digits(text)
        for kind, pattern in _PATTERNS:
            converted = pattern.sub(substitute(kind), converted)
        return converted if self.mapping else text

    def unmask(self, value: Any) -> Any:
        if not self.mapping:
            return value
        if isinstance(value, str):
            for token, original in self.mapping.items():
                value = value.replace(token, original)
            return value
        if isinstance(value, list):
            return [self.unmask(v) for v in value]
        if isinstance(value, dict):
            return {k: self.unmask(v) for k, v in value.items()}
        return value


def digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


async def register_prompt(
    session: AsyncSession, *, product: str, prompt_id: str, spec: dict[str, Any], registered_by: str
) -> PromptVersion:
    if not prompt_id.startswith(f"prompts/{product}/"):
        raise forbidden(f"{product} can only register prompts under prompts/{product}/")
    for key in ("title", "system", "user", "output_schema"):
        if key not in spec:
            raise invalid(f"prompt spec is missing {key}")
    try:
        _ENV.from_string(str(spec["user"]))
        _ENV.from_string(str(spec["system"]))
    except Exception as exc:
        raise invalid(f"template error: {exc}") from exc
    body = {
        "system": str(spec["system"]),
        "user": str(spec["user"]),
        "schema": spec["output_schema"],
        "params": spec.get("params") or {},
    }
    fingerprint = digest(body)
    existing = await session.scalar(
        select(PromptVersion).where(
            PromptVersion.prompt_id == prompt_id, PromptVersion.digest == fingerprint
        )
    )
    if existing is not None:
        return existing
    latest = await session.scalar(
        select(func.max(PromptVersion.version)).where(PromptVersion.prompt_id == prompt_id)
    )
    version = PromptVersion(
        prompt_id=prompt_id,
        version=int(latest or 0) + 1,
        product=product,
        digest=fingerprint,
        title=str(spec["title"])[:200],
        system=body["system"],
        user_template=body["user"],
        output_schema=dict(spec["output_schema"]),
        params=dict(body["params"]),
        active=True,
        created_at=datetime.now(UTC),
        registered_by=registered_by,
    )
    session.add(version)
    await session.flush()
    return version


async def active_prompt(session: AsyncSession, prompt_id: str) -> PromptVersion:
    version = await session.scalar(
        select(PromptVersion)
        .where(PromptVersion.prompt_id == prompt_id, PromptVersion.active.is_(True))
        .order_by(PromptVersion.version.desc())
        .limit(1)
    )
    if version is None:
        raise not_found(f"prompt {prompt_id}")
    return version


async def _within_budget(session: AsyncSession, org_id: str | None, product: str) -> None:
    if not org_id:
        return
    cap = await billing.limit(session, org_id, product, "ai_requests_month")
    if cap is None:
        return
    used = (await billing.usage(session, org_id, product)).get("ai_requests", 0)
    if used >= cap:
        await outbox.emit(
            session,
            "core.ai.budget_exceeded",
            key=f"{org_id}:{product}",
            org_id=org_id,
            data={"org_id": org_id, "product": product, "limit": cap},
        )
        raise ProblemError(
            429, "ai_budget_exceeded", "the monthly AI budget of this plan is used up", limit=cap
        )


async def has_budget(session: AsyncSession, org_id: str | None, product: str) -> bool:
    try:
        await _within_budget(session, org_id, product)
    except ProblemError:
        return False
    return True


def render_prompt(
    system: str, user_template: str, payload: dict[str, Any], locale: str
) -> tuple[str, str]:
    context = {
        "input": payload,
        "locale": locale,
        "language": "Persian" if locale == "fa" else "English",
    }
    try:
        return (
            _ENV.from_string(system).render(**context),
            _ENV.from_string(user_template).render(**context),
        )
    except Exception as exc:
        raise invalid(f"the input does not fit the prompt template: {exc}") from exc


async def run_prompt(
    session: AsyncSession,
    rt: Runtime,
    *,
    prompt_id: str,
    payload: dict[str, Any],
    product: str,
    org_id: str | None,
    locale: str,
) -> dict[str, Any]:
    if not rt.llm.configured:
        raise ProblemError(503, "ai_unavailable", "no language model is configured")
    version = await active_prompt(session, prompt_id)
    await _within_budget(session, org_id, product)
    system, user = render_prompt(version.system, version.user_template, payload, locale)
    masker = Masker.new()
    external = rt.llm.any_external()
    if external and rt.settings.ai_pii_masking and version.params.get("mask_pii", True):
        user = masker.mask(user)
    request = LlmRequest(
        system=system,
        user=user,
        schema=version.output_schema,
        schema_name=prompt_id.rsplit("/", 1)[-1].replace("-", "_")[:60],
        temperature=float(version.params.get("temperature", 0.0)),
        max_tokens=int(version.params.get("max_tokens", 2048)),
        prefer=version.params.get("model"),
        tags=(f"product:{product}", f"prompt:{prompt_id}", *((f"org:{org_id}",) if org_id else ())),
        end_user=org_id,
    )
    call = AiCall(
        id=new_id("aic"),
        org_id=org_id,
        product=product,
        prompt_id=prompt_id,
        prompt_version=version.version,
        provider="",
        model="",
        status="started",
        masked_entities=len(masker.mapping),
        created_at=datetime.now(UTC),
    )
    session.add(call)
    try:
        result = await rt.llm.complete(request)
    except LlmUnavailableError as exc:
        call.status = "unavailable"
        call.error = str(exc)[:2000]
        log.warning("ai.unavailable", prompt_id=prompt_id, error=str(exc)[:300])
        raise ProblemError(
            503, "ai_unavailable", "the AI service is not available right now"
        ) from exc
    call.status = "ok"
    call.provider = result.provider
    call.model = result.model
    call.input_tokens = result.input_tokens
    call.output_tokens = result.output_tokens
    call.latency_ms = result.latency_ms
    call.cost_usd = result.cost_usd
    if org_id:
        await billing.record_usage(
            session, org_id=org_id, product=product, unit="ai_requests", quantity=1, key=None
        )
        await billing.record_usage(
            session,
            org_id=org_id,
            product=product,
            unit="ai_tokens",
            quantity=result.input_tokens + result.output_tokens,
            key=None,
        )
    return {
        "output": masker.unmask(result.output),
        "model_version": f"{result.provider}/{result.model}",
        "prompt_version": f"{prompt_id}@{version.version}",
        "usage": {"input_tokens": result.input_tokens, "output_tokens": result.output_tokens},
        "call_id": call.id,
    }


_TOKEN = re.compile(r"[\w؀-ۿ+#.]+")
STOPWORDS = frozenset(
    [
        "و",
        "در",
        "به",
        "از",
        "با",
        "که",
        "را",
        "این",
        "آن",
        "برای",
        "یا",
        "تا",
        "هم",
        "بر",
        "است",
        "هست",
        "می",
        "شود",
        "کار",
        "تجربه",
        "سال",
        "سابقه",
        "دست",
        "کم",
        "حداقل",
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "in",
        "on",
        "for",
        "with",
        "to",
        "at",
        "by",
        "is",
        "are",
        "be",
        "experience",
        "years",
        "year",
        "least",
    ]
)


def _tokens(text: str) -> set[str]:
    normalized = normalize_fa(to_ascii_digits(text)).lower()
    return {t.strip(".") for t in _TOKEN.findall(normalized) if len(t) > 1 and t not in STOPWORDS}


def _chunks(text: str) -> list[str]:
    parts = [p.strip(" -•*\t") for p in re.split(r"[\n؛;]|(?<=[.!؟?])\s+", text)]
    return [p for p in parts if len(p) >= 8][:300]


async def match_score(rt: Runtime, *, criteria: list[dict[str, Any]], text: str) -> dict[str, Any]:
    if not criteria:
        return {"score": 0.0, "explanation": [], "method": "none"}
    chunks = _chunks(text)
    explanation: list[dict[str, Any]] = []
    method = "lexical"
    best: list[tuple[float, str | None]] = []
    if rt.embedder is not None and chunks:
        try:
            model, vectors = await rt.embedder.embed(
                [str(c.get("text") or "") for c in criteria] + chunks
            )
        except EmbeddingUnavailableError:
            vectors = []
        if vectors:
            method = f"embedding:{model}"
            crit_vectors, chunk_vectors = vectors[: len(criteria)], vectors[len(criteria) :]
            for vector in crit_vectors:
                scored = [
                    (cosine(vector, other), chunks[i]) for i, other in enumerate(chunk_vectors)
                ]
                similarity, quote = max(scored, key=lambda item: item[0])
                best.append((similarity, quote))
    if not best:
        words = _tokens(text)
        for criterion in criteria:
            wanted = _tokens(str(criterion.get("text") or ""))
            share = len(wanted & words) / len(wanted) if wanted else 0.0
            closest = next((c for c in chunks if _tokens(c) & wanted), None)
            best.append((share, closest))
    total = 0.0
    weights = 0.0
    for criterion, (similarity, evidence) in zip(criteria, best, strict=True):
        weight = float(criterion.get("weight") or 1)
        share = (
            max(0.0, min(1.0, (similarity - 0.2) / 0.4))
            if method.startswith("embedding")
            else similarity
        )
        total += share * weight
        weights += weight
        explanation.append(
            {
                "criterion_id": criterion.get("criterion_id"),
                "share": round(share, 3),
                "similarity": round(similarity, 3),
                "closest_text": evidence,
            }
        )
    return {
        "score": round(total / weights, 3) if weights else 0.0,
        "explanation": explanation,
        "method": method,
    }
