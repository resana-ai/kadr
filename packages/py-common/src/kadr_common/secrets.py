import os
import re
from urllib.parse import unquote, urlsplit

PRODUCTION = frozenset({"staging", "prod", "production"})
DEVELOPMENT = re.compile(
    r"^(dev|test|change|example)[-_]|[-_]dev[-_]secret$|change[-_]?me|^(dev|postgres|password)$",
    re.IGNORECASE,
)


def in_production(env: str) -> bool:
    return {env.lower(), os.environ.get("ENVIRONMENT", "").lower()} & PRODUCTION != set()


def weak_secret(value: str, shortest: int = 16) -> bool:
    return len(value.strip()) < shortest or DEVELOPMENT.search(value) is not None


def weak_database(url: str) -> bool:
    parts = urlsplit(url)
    password = unquote(parts.password or "")
    return bool(password) and (
        password == unquote(parts.username or "") or DEVELOPMENT.search(password) is not None
    )
