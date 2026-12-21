import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kadr_common.text import normalize_fa, to_ascii_digits

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+98|0098|0)?9\d{2}[\s-]?\d{3}[\s-]?\d{4}")
DATE = re.compile(r"\b(?:13|14|19|20)\d{2}[/-]\d{1,2}[/-]\d{1,2}\b")
URL = re.compile(r"https?://\S+")
SENSITIVE = re.compile(
    r"(?:تاریخ\s+تولد|متولد|سن|جنسیت|وضعیت\s+تأهل|وضعیت\s+تاهل|متأهل|متاهل|مجرد|نظام\s+وظیفه|پایان\s+خدمت|"
    r"معافیت|مذهب|دین|قومیت|ملیت|date\s+of\s+birth|birth\s*date|gender|marital|military|religion|nationality)"
    r"[^\n]*",
    re.IGNORECASE,
)
GENDER_WORDS = re.compile(
    r"(?<![\w‌])(?:آقای|خانم|male|female|Mr\.|Mrs\.|Ms\.)(?![\w‌])", re.IGNORECASE
)
REDACTED = "[…]"

VERDICT_SCORE = {"met": 1.0, "partial": 0.5, "not_met": 0.0, "unknown": 0.0}
MIN_TEXT = 200


def minimize(pages: Iterable[str], personal: Iterable[str]) -> list[str]:
    values = sorted(
        {v.strip() for v in personal if v and len(v.strip()) >= 2}, key=len, reverse=True
    )
    out = []
    for page in pages:
        text = page
        for value in values:
            text = text.replace(value, REDACTED)
        for pattern in (EMAIL, PHONE, URL, DATE, SENSITIVE, GENDER_WORDS):
            text = pattern.sub(REDACTED, text)
        out.append(text)
    return out


def _canon(text: str) -> str:
    return re.sub(r"\s+", " ", to_ascii_digits(normalize_fa(text))).strip().lower()


def verify_quotes(result: dict[str, Any], original_pages: list[str]) -> tuple[dict[str, Any], int]:
    haystack = _canon("\n".join(original_pages))
    dropped = 0
    criteria = []
    for item in result.get("criteria", []):
        evidence = []
        for ev in item.get("evidence") or []:
            quote = str(ev.get("quote") or "").strip()
            if len(quote) >= 3 and _canon(quote) in haystack:
                evidence.append({"quote": quote[:300], "page": ev.get("page")})
            else:
                dropped += 1
        verdict = str(item.get("verdict") or "unknown")
        if verdict not in VERDICT_SCORE:
            verdict = "unknown"
        if verdict in ("met", "partial") and not evidence:
            verdict = "unknown"
        criteria.append({**item, "verdict": verdict, "evidence": evidence})
    return {**result, "criteria": criteria}, dropped


MAX_LINE = 320
MAX_LINES = 400
_SENTENCE = re.compile(r"(?<=[.!؟?؛;])\s+")


_CONTINUES = re.compile(r"^[a-z]")
_ENDS = re.compile(r"[.!?؟:;,،]$")


def unwrap(page: str) -> list[str]:
    lines: list[str] = []
    for raw in page.splitlines():
        line = raw.strip()
        if lines and line and lines[-1] and _CONTINUES.match(line) and not _ENDS.search(lines[-1]):
            lines[-1] = f"{lines[-1]} {line}"
        else:
            lines.append(line)
    return lines


def numbered_lines(pages: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page_number, page in enumerate(pages, start=1):
        for raw in unwrap(page):
            line = re.sub(r"\s+", " ", raw).strip(" -•*\t")
            if len(line) < 3 or line == REDACTED:
                continue
            parts = (
                [line] if len(line) <= MAX_LINE else [p for p in _SENTENCE.split(line) if p.strip()]
            )
            for part in parts:
                for start in range(0, len(part), MAX_LINE):
                    chunk = part[start : start + MAX_LINE].strip()
                    if chunk:
                        out.append({"n": len(out) + 1, "page": page_number, "text": chunk})
                        if len(out) >= MAX_LINES:
                            return out
    return out


def resolve_lines(
    result: dict[str, Any], lines: list[dict[str, Any]]
) -> tuple[dict[str, Any], int]:
    by_number = {int(line["n"]): line for line in lines}
    dropped = 0
    criteria = []
    for item in result.get("criteria", []):
        evidence = list(item.get("evidence") or [])
        for number in item.get("evidence_lines") or []:
            line = by_number.get(int(number)) if str(number).lstrip("-").isdigit() else None
            if line is None:
                dropped += 1
                continue
            evidence.append({"quote": line["text"], "page": line["page"]})
        unique = list({(e["quote"], e.get("page")): e for e in evidence}.values())[:4]
        criteria.append(
            {k: v for k, v in item.items() if k != "evidence_lines"} | {"evidence": unique}
        )
    return {**result, "criteria": criteria}, dropped


@dataclass(frozen=True, slots=True)
class Scored:
    band: str
    score: float


def band_for(criteria: list[dict[str, Any]], text_length: int) -> Scored:
    if not criteria or text_length < MIN_TEXT:
        return Scored("insufficient", 0.0)
    must = [c for c in criteria if c.get("kind") == "must"]
    unknown_must = sum(1 for c in must if c["verdict"] == "unknown")
    if must and unknown_must * 2 >= len(must):
        return Scored("insufficient", 0.0)
    total = sum(int(c.get("weight") or 1) for c in criteria)
    score = sum(VERDICT_SCORE[c["verdict"]] * int(c.get("weight") or 1) for c in criteria) / total
    must_failed = any(c["verdict"] == "not_met" for c in must)
    if score >= 0.75 and not must_failed:
        return Scored("A", round(score, 3))
    if score >= 0.45:
        return Scored("B", round(score, 3))
    return Scored("C", round(score, 3))


def quota_left(
    limits: dict[str, int | None], usage: dict[str, int], reserved: int = 0
) -> int | None:
    limit = limits.get("ai_screenings_month")
    if limit is None:
        return None
    return max(limit - usage.get("ai_screening", 0) - reserved, 0)
