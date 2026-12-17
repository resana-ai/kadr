import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kadr_api.domain import inclusive
from kadr_common.text import normalize_fa, to_ascii_digits, transliterate

Kind = Literal["text", "number", "yes_no", "date", "choice"]
MAX_FIELDS = 40


class FieldSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=2, max_length=120)
    label_en: str | None = Field(default=None, max_length=120)
    kind: Kind = "text"
    options: list[str] = Field(default_factory=list, max_length=20)
    hint: str | None = Field(default=None, max_length=500)
    from_resume: bool = False
    job_id: str | None = Field(default=None, max_length=40)
    active: bool = True

    @model_validator(mode="after")
    def check(self) -> FieldSpec:
        self.options = list(dict.fromkeys(o.strip()[:80] for o in self.options if o.strip()))
        if self.kind == "choice" and len(self.options) < 2:
            raise ValueError("a list needs at least two choices")
        if self.kind != "choice":
            self.options = []
        text = "\n".join(filter(None, (self.label, self.label_en, self.hint, *self.options)))
        if inclusive.check(text):
            raise ValueError("a field cannot record a protected attribute")
        return self


def slug(label: str) -> str:
    raw = label if label.isascii() else transliterate(label)
    return re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")[:50] or "field"


def clean_value(kind: str, options: list[str], value: Any) -> Any:
    if value is None or value == "":
        return None
    if kind == "yes_no":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "yes", "بله"):
            return True
        if text in ("false", "no", "خیر"):
            return False
        raise ValueError("answer yes or no")
    if kind == "number":
        try:
            number = float(to_ascii_digits(str(value)).replace(",", "").replace("٬", ""))
        except ValueError as exc:
            raise ValueError("enter a number") from exc
        return int(number) if number.is_integer() else number
    if kind == "date":
        try:
            return date.fromisoformat(to_ascii_digits(str(value))[:10]).isoformat()
        except ValueError as exc:
            raise ValueError("enter a date") from exc
    if kind == "choice":
        found = next(
            (o for o in options if o.casefold() == str(value).strip().casefold()),
            None,
        )
        if found is None:
            raise ValueError("choose one of the options")
        return found
    return str(value).strip()[:500]


def supported(kind: str, value: Any, quote: str) -> bool:
    if kind in ("yes_no", "choice"):
        return bool(quote.strip())
    plain = _plain(quote)
    if kind == "number":
        return bool(re.search(rf"(?<![\d.]){re.escape(_plain(str(value)))}(?![\d.]*\d)", plain))
    if kind == "date":
        return str(value)[:4] in plain
    words = _plain(str(value)).split()
    return bool(words) and all(w in plain for w in words)


def _plain(text: str) -> str:
    return " ".join(to_ascii_digits(normalize_fa(text)).casefold().replace(",", "").split())
