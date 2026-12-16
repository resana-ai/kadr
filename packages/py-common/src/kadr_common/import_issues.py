import re
import unicodedata
from typing import Any

MAX_ARCHIVE_BYTES = 15 * 1024 * 1024
DEFAULT_INTAKE_FILES = 2000

MESSAGES = {
    "missing_identity": "name and a phone or email are required",
    "missing_contact": "no phone or email found in the résumé",
    "invalid_date": "invalid application date",
    "invalid_record": "check this row before importing",
    "archive": "not a zip archive",
    "empty": "no files in the archive",
    "unsupported": "unsupported résumé file type",
    "entry": "unreadable ZIP entry",
    "signature": "invalid image signature",
    "too_large": "file is larger than 10 MB",
    "malware": "malware",
    "scan_pending": "malware scan pending; retry this file",
    "unreadable": "could not parse this résumé",
    "unavailable": "résumé service unavailable",
    "permission": "access to this résumé was denied",
    "unconfirmed": "could not confirm import",
    "limit": "archive file limit reached",
    "service_limit": "archive exceeds the import service limit. No records were imported.",
    "plan_limit": "archive exceeds your plan limit. No records were imported.",
    "other": "check the import before retrying",
}
_CODES = {value: key for key, value in MESSAGES.items()} | {"too_large": "too_large"}


def filename(value: str) -> str:
    base = value.replace("\\", "/").rsplit("/", 1)[-1]
    if "?" in base or "#" in base:
        return ""
    return "".join(
        char for char in base if unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
    ).strip()[:255]


def public_issue(issue: dict[str, Any]) -> dict[str, Any]:
    code = issue.get("code")
    message = issue.get("error")
    if not isinstance(code, str) or code not in MESSAGES:
        code = _CODES.get(message, "other") if isinstance(message, str) else "other"
        if isinstance(message, str) and re.fullmatch(
            r"only the first \d+ files were imported", message
        ):
            code = "limit"
    row = issue.get("row")
    result = {
        "row": row if type(row) is int and row >= 0 else 0,
        "code": code,
        "error": MESSAGES[code],
    }
    file = issue.get("file")
    if isinstance(file, str) and (name := filename(file)):
        result["file"] = name
    return result
