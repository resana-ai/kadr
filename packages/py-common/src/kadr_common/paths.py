import re
from urllib.parse import quote

SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.:@-]{0,254}")


def segment(value: object) -> str | None:
    text = str(value)
    return quote(text, safe="") if SEGMENT.fullmatch(text) else None
