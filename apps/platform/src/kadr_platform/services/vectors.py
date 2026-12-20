import contextlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx
import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_platform.errors import ProblemError
from kadr_platform.models import VectorChunk
from kadr_platform.providers.embeddings import (
    EmbeddingUnavailableError,
    HashingEmbedder,
    cosine,
)
from kadr_platform.runtime import Runtime

log = structlog.get_logger(__name__)

COLLECTION = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,59}$")
CHUNK_CHARS = 900
CHUNK_OVERLAP = 120
MAX_CHUNKS = 64
NAMESPACE = uuid.UUID("6f1d2c1e-5d0a-4c1b-9a51-7e0f3f2a9b10")
_ready: set[str] = set()


@dataclass(frozen=True)
class Scope:
    product: str
    org_id: str
    collection: str

    @property
    def key(self) -> str:
        return f"{self.product}|{self.org_id}|{self.collection}"


class CollectionMissingError(Exception):
    pass


class Embeds(Protocol):
    async def embed(self, texts: list[str]) -> tuple[str, list[list[float]]]: ...


def check_collection(name: str) -> str:
    if not COLLECTION.match(name):
        raise ProblemError(
            422, "validation-error", "collection: lowercase letters, digits, '.', '_' or '-'"
        )
    return name


def chunks(text: str) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out: list[str] = []
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > CHUNK_CHARS:
            cut = paragraph.rfind(" ", 0, CHUNK_CHARS)
            cut = cut if cut > CHUNK_CHARS // 2 else CHUNK_CHARS
            if current:
                out.append(current)
                current = ""
            out.append(paragraph[:cut].strip())
            paragraph = paragraph[max(cut - CHUNK_OVERLAP, 0) :].strip()
        if current and len(current) + len(paragraph) + 2 > CHUNK_CHARS:
            out.append(current)
            current = current[-CHUNK_OVERLAP:].split(" ", 1)[-1] if CHUNK_OVERLAP else ""
            current = f"{current}\n\n{paragraph}".strip()
        else:
            current = f"{current}\n\n{paragraph}".strip()
    if current:
        out.append(current)
    return out[:MAX_CHUNKS]


def embedder(rt: Runtime) -> Embeds:
    return rt.embedder or HashingEmbedder()


async def embed(rt: Runtime, texts: list[str]) -> tuple[str, list[list[float]]]:
    try:
        return await embedder(rt).embed(texts)
    except EmbeddingUnavailableError:
        log.warning("vectors.embedding_fallback", count=len(texts))
        return await HashingEmbedder().embed(texts)


def point_id(scope: Scope, doc_id: str, index: int) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{scope.key}|{doc_id}|{index}"))


def backend(rt: Runtime) -> str:
    return "qdrant" if rt.settings.qdrant_url else "postgres"


def _qdrant_headers(rt: Runtime) -> dict[str, str]:
    key = rt.settings.qdrant_api_key
    return {"api-key": key.get_secret_value()} if key else {}


def _collection_name(rt: Runtime, model: str, size: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")[:40]
    return f"{rt.settings.qdrant_collection}_{slug}_{size}"


async def _qdrant(
    rt: Runtime, method: str, path: str, body: dict[str, Any] | None = None
) -> dict[str, Any]:
    base = str(rt.settings.qdrant_url).rstrip("/")
    try:
        res = await rt.http.request(
            method, f"{base}{path}", json=body, headers=_qdrant_headers(rt), timeout=20
        )
    except httpx.HTTPError as exc:
        raise ProblemError(503, "vectors_unavailable", "the vector store is not reachable") from exc
    if res.status_code == 404 and "/points" in path:
        raise CollectionMissingError(path)
    if res.status_code >= 400:
        log.warning("vectors.qdrant_error", path=path, status=res.status_code, body=res.text[:300])
        raise ProblemError(503, "vectors_unavailable", "the vector store refused the request")
    data: dict[str, Any] = res.json()
    return data


async def _ensure_collection(rt: Runtime, name: str, size: int) -> None:
    if name in _ready:
        return
    base = str(rt.settings.qdrant_url).rstrip("/")
    found = await rt.http.get(f"{base}/collections/{name}", headers=_qdrant_headers(rt))
    if found.status_code == 404:
        await _qdrant(
            rt, "PUT", f"/collections/{name}", {"vectors": {"size": size, "distance": "Cosine"}}
        )
        for field in ("scope", "doc_id"):
            await _qdrant(
                rt,
                "PUT",
                f"/collections/{name}/index?wait=true",
                {"field_name": field, "field_schema": "keyword"},
            )
    _ready.add(name)


async def _with_collection(
    rt: Runtime, name: str, size: int, method: str, path: str, body: dict[str, Any]
) -> dict[str, Any]:
    await _ensure_collection(rt, name, size)
    try:
        return await _qdrant(rt, method, f"/collections/{name}{path}", body)
    except CollectionMissingError:
        _ready.discard(name)
        await _ensure_collection(rt, name, size)
        return await _qdrant(rt, method, f"/collections/{name}{path}", body)


def _filter(scope: Scope, doc_id: str | None, metadata: dict[str, Any]) -> dict[str, Any]:
    must: list[dict[str, Any]] = [{"key": "scope", "match": {"value": scope.key}}]
    if doc_id is not None:
        must.append({"key": "doc_id", "match": {"value": doc_id}})
    must += [{"key": f"meta.{k}", "match": {"value": v}} for k, v in metadata.items()]
    return {"must": must}


async def index(
    session: AsyncSession,
    rt: Runtime,
    scope: Scope,
    *,
    doc_id: str,
    text: str,
    title: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    pieces = chunks(text)
    if not pieces:
        raise ProblemError(422, "validation-error", "text is empty")
    model, vectors = await embed(rt, [f"{title}\n{p}" if title else p for p in pieces])
    await remove(session, rt, scope, doc_id)
    now = datetime.now(UTC)
    if backend(rt) == "qdrant":
        name = _collection_name(rt, model, len(vectors[0]))
        points = [
            {
                "id": point_id(scope, doc_id, i),
                "vector": vector,
                "payload": {
                    "scope": scope.key,
                    "doc_id": doc_id,
                    "chunk": i,
                    "title": title,
                    "text": piece,
                    "meta": metadata,
                    "model": model,
                },
            }
            for i, (piece, vector) in enumerate(zip(pieces, vectors, strict=True))
        ]
        await _with_collection(
            rt, name, len(vectors[0]), "PUT", "/points?wait=true", {"points": points}
        )
    else:
        session.add_all(
            VectorChunk(
                id=point_id(scope, doc_id, i),
                product=scope.product,
                org_id=scope.org_id,
                collection=scope.collection,
                doc_id=doc_id,
                chunk=i,
                title=title,
                text=piece,
                meta=metadata,
                model=model,
                embedding=vector,
                created_at=now,
            )
            for i, (piece, vector) in enumerate(zip(pieces, vectors, strict=True))
        )
        await session.flush()
    return {"doc_id": doc_id, "chunks": len(pieces), "model": model, "backend": backend(rt)}


async def remove(session: AsyncSession, rt: Runtime, scope: Scope, doc_id: str) -> None:
    await session.execute(
        delete(VectorChunk).where(
            VectorChunk.product == scope.product,
            VectorChunk.org_id == scope.org_id,
            VectorChunk.collection == scope.collection,
            VectorChunk.doc_id == doc_id,
        )
    )
    if backend(rt) != "qdrant":
        return
    base = str(rt.settings.qdrant_url).rstrip("/")
    try:
        res = await rt.http.get(f"{base}/collections", headers=_qdrant_headers(rt), timeout=20)
    except httpx.HTTPError as exc:
        raise ProblemError(503, "vectors_unavailable", "the vector store is not reachable") from exc
    names = [c["name"] for c in res.json().get("result", {}).get("collections", [])]
    for name in names:
        if name.startswith(f"{rt.settings.qdrant_collection}_"):
            with contextlib.suppress(CollectionMissingError):
                await _qdrant(
                    rt,
                    "POST",
                    f"/collections/{name}/points/delete?wait=true",
                    {"filter": _filter(scope, doc_id, {})},
                )


async def search(
    session: AsyncSession,
    rt: Runtime,
    scope: Scope,
    *,
    query: str,
    limit: int,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    model, (vector,) = await embed(rt, [query])
    hits: list[dict[str, Any]] = []
    if backend(rt) == "qdrant":
        name = _collection_name(rt, model, len(vector))
        found = await _with_collection(
            rt,
            name,
            len(vector),
            "POST",
            "/points/search",
            {
                "vector": vector,
                "limit": limit,
                "with_payload": True,
                "filter": _filter(scope, None, metadata),
            },
        )
        for point in found.get("result", []):
            payload = point.get("payload") or {}
            hits.append(
                {
                    "doc_id": payload.get("doc_id"),
                    "chunk": payload.get("chunk"),
                    "title": payload.get("title", ""),
                    "text": payload.get("text", ""),
                    "metadata": payload.get("meta", {}),
                    "score": round(float(point.get("score", 0.0)), 4),
                }
            )
    else:
        rows = (
            await session.scalars(
                select(VectorChunk).where(
                    VectorChunk.product == scope.product,
                    VectorChunk.org_id == scope.org_id,
                    VectorChunk.collection == scope.collection,
                    VectorChunk.model == model,
                )
            )
        ).all()
        scored = sorted(
            (
                (cosine(vector, row.embedding), row)
                for row in rows
                if all(row.meta.get(k) == v for k, v in metadata.items())
            ),
            key=lambda pair: pair[0],
            reverse=True,
        )
        hits = [
            {
                "doc_id": row.doc_id,
                "chunk": row.chunk,
                "title": row.title,
                "text": row.text,
                "metadata": row.meta,
                "score": round(score, 4),
            }
            for score, row in scored[:limit]
        ]
    return {"model": model, "backend": backend(rt), "hits": hits}
