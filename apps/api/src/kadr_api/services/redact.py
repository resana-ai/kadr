import re

from kadr_common.text import normalize_fa

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(
    r"(?:\+?98|0)?\s*9[\d\s\-۰-۹]{9,13}|[۰-۹0-9]{3,4}[\s\-]?[۰-۹0-9]{3,4}[\s\-]?[۰-۹0-9]{4}"
)
_SENSITIVE_LINE = re.compile(
    r"(تاریخ\s*تولد|متولد|سن\s*[:：]|جنسیت|وضعیت\s*تاهل|وضعیت\s*تأهل|متاهل|متأهل|مجرد|نظام\s*وظیفه|پایان\s*خدمت|معافیت|"
    r"آدرس|نشانی|مذهب|دین|date of birth|birth|gender|marital|military|address|religion)",
    re.IGNORECASE,
)
_MASK = "▇▇▇"


def redact_pages(pages: list[str], known: list[str]) -> list[str]:
    tokens = sorted({normalize_fa(k) for k in known if k and len(k) > 1}, key=len, reverse=True)
    parts = {p for t in tokens for p in t.split(" ") if len(p) > 2}
    patterns = [
        re.compile(re.escape(token), re.IGNORECASE)
        for token in [*tokens, *sorted(parts, key=len, reverse=True)]
    ]
    out = []
    for page in pages:
        lines = []
        for line in page.splitlines():
            if _SENSITIVE_LINE.search(line):
                lines.append(_MASK)
                continue
            clean = _EMAIL.sub(_MASK, line)
            clean = _PHONE.sub(_MASK, clean)
            for pattern in patterns:
                clean = pattern.sub(_MASK, clean)
            lines.append(clean)
        out.append("\n".join(lines))
    return out
