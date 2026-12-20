import hashlib
import math
import re

import httpx
import structlog

from kadr_platform.settings import EmbeddingProvider

log = structlog.get_logger(__name__)


class EmbeddingUnavailableError(Exception):
    pass


class Embedder:
    def __init__(self, http: httpx.AsyncClient, provider: EmbeddingProvider) -> None:
        self._http = http
        self.provider = provider

    async def embed(self, texts: list[str]) -> tuple[str, list[list[float]]]:
        errors: list[str] = []
        headers = {"Content-Type": "application/json"}
        if self.provider.key():
            headers["Authorization"] = f"Bearer {self.provider.key()}"
        for model in self.provider.models:
            try:
                res = await self._http.post(
                    f"{self.provider.base_url.rstrip('/')}/embeddings",
                    json={"model": model, "input": texts},
                    headers=headers,
                    timeout=self.provider.timeout_seconds,
                )
            except httpx.HTTPError as exc:
                errors.append(f"{model}: {exc!r}")
                continue
            if res.status_code >= 400:
                errors.append(f"{model}: HTTP {res.status_code}")
                continue
            data = res.json().get("data") or []
            if len(data) != len(texts):
                errors.append(f"{model}: incomplete reply")
                continue
            vectors = [
                list(map(float, item["embedding"]))
                for item in sorted(data, key=lambda d: d["index"])
            ]
            return model, vectors
        log.warning("embeddings.unavailable", errors=errors)
        raise EmbeddingUnavailableError("; ".join(errors) or "no embedding model configured")


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


HASH_DIMENSIONS = 512
HASH_MODEL = f"resana-hash-{HASH_DIMENSIONS}"
_WORD = re.compile(r"[\w‌]+", re.UNICODE)


def _features(text: str) -> list[str]:
    words = [w.replace("‌", "") for w in _WORD.findall(text.lower())]
    grams = [w[i : i + 3] for w in words if len(w) > 3 for i in range(len(w) - 2)]
    return [f"w:{w}" for w in words if len(w) > 1] + [f"g:{g}" for g in grams]


def hash_vector(text: str, dimensions: int = HASH_DIMENSIONS) -> list[float]:
    vector = [0.0] * dimensions
    for feature in _features(text):
        digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "big") % dimensions
        vector[bucket] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else vector


class HashingEmbedder:
    model = HASH_MODEL

    async def embed(self, texts: list[str]) -> tuple[str, list[list[float]]]:
        return self.model, [hash_vector(t) for t in texts]
