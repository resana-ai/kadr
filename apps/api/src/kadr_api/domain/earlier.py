import re
from typing import Any

from kadr_common.text import compact_key

WORD = re.compile(r"[\w+#.\u200c]{2,}", re.UNICODE)
COMMON = frozenset(
    [
        "and",
        "or",
        "the",
        "of",
        "in",
        "on",
        "to",
        "for",
        "with",
        "at",
        "by",
        "from",
        "as",
        "is",
        "are",
        "be",
        "able",
        "good",
        "strong",
        "solid",
        "an",
        "it",
        "its",
        "experience",
        "experienced",
        "years",
        "year",
        "work",
        "working",
        "knowledge",
        "skills",
        "skill",
        "ability",
        "using",
        "least",
        "minimum",
        "hands",
        "more",
        "than",
        "plus",
        "must",
        "have",
        "has",
        "familiar",
        "familiarity",
        "understanding",
        "proven",
        "track",
        "record",
        "team",
        "teams",
        "role",
        "job",
        "one",
        "two",
        "three",
        "و",
        "یا",
        "در",
        "با",
        "به",
        "از",
        "برای",
        "که",
        "را",
        "این",
        "آن",
        "سال",
        "سابقه",
        "تجربه",
        "کار",
        "مهارت",
        "توانایی",
        "آشنایی",
        "تسلط",
        "حداقل",
        "بیش",
        "مسلط",
        "داشتن",
        "است",
        "باشد",
        "های",
        "ها",
        "کافی",
        "خوب",
        "مناسب",
        "یک",
        "دو",
        "سه",
    ]
)


def terms(text: str) -> list[str]:
    out: list[str] = []
    for raw in WORD.findall(text):
        word = raw.strip(".\u200c")
        if word.lower() in COMMON or word.isdigit():
            continue
        key = compact_key(word)
        if len(key) >= 2 and key not in out:
            out.append(key)
    return out


def best_line(text: str, lines: list[dict[str, Any]]) -> dict[str, Any] | None:
    wanted = terms(text)
    best: dict[str, Any] | None = None
    most = 0
    for line in lines:
        have = set(terms(str(line["text"])))
        hits = sum(1 for w in wanted if w in have)
        if hits > most:
            best, most = line, hits
    return best if most * 2 >= len(wanted) else None
