import re
from typing import Any

from kadr_api.domain import inclusive
from kadr_common.platform import PlatformError
from kadr_common.text import detect_locale

_GROUPS = ("duties", "required", "preferred", "omit")
_HEADINGS = {
    "fa": ("کارهایی که انجام می‌دهید", "آنچه لازم دارید", "آنچه مزیت است"),
    "en": ("What you will do", "What you need", "Nice to have"),
}
_RESTRICTED = re.compile(
    r"[<>@]|https?://|www\.|\]\(|(?:\d[ .()\-]?){8,}|"
    r"\b(?:ignore|disregard|override)\b.{0,50}\b(?:instructions?|prompt|rules?)\b|"
    r"\b(?:system|assistant|developer)\s*[:=]|(?:دستور|پیام).{0,40}نادیده",
    re.I,
)


def lines_for(text: str, languages: list[str]) -> list[str]:
    if len(languages) != 1 or languages[0] not in _HEADINGS or len(text) > 1800:
        return []
    lines = [re.sub(r"^[-•*] +", "", line.strip()) for line in text.splitlines() if line.strip()]
    if not 2 <= len(lines) <= 12 or detect_locale(text) != languages[0]:
        return []
    if any(len(line) > 260 or len(line.split()) < 2 for line in lines):
        return []
    return lines if len(set(lines)) == len(lines) else []


def render(
    lines: list[str], language: str, parts: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    bad_result = PlatformError(422, "unusable job outline")
    if set(parts) != set(_GROUPS):
        raise bad_result
    seen: set[int] = set()
    sections: dict[str, list[str]] = {}
    for group in _GROUPS:
        chosen = parts[group]
        if not isinstance(chosen, list) or len(chosen) > len(lines):
            raise bad_result
        sections[group] = []
        for index in chosen:
            if type(index) is not int or not 1 <= index <= len(lines) or index in seen:
                raise bad_result
            seen.add(index)
            line = lines[index - 1]
            if group != "omit" and not _RESTRICTED.search(line) and not inclusive.check(line):
                sections[group].append(line)
    if len(seen) != len(lines) or not sections["duties"]:
        raise bad_result

    blocks = []
    for key, heading in zip(_GROUPS[:3], _HEADINGS[language], strict=True):
        if sections[key]:
            blocks.append(
                "## " + heading + "\n\n" + "\n".join("- " + line for line in sections[key])
            )
    suggestions = [
        {
            "text": line,
            "kind": "must" if group == "required" else "nice",
            "weight": 2 if group == "required" else 1,
        }
        for group in ("required", "preferred", "duties")
        for line in sections[group]
    ]
    return "\n\n".join(blocks), suggestions[:8]
