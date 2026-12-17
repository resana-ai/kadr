import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field

from kadr_common.text import to_ascii_digits, to_fa_digits

type Kind = Literal["month", "hour", "project", "ad"]
type Limits = Mapping[str, tuple[int, int]]

RIALS = 10
LIMITS: dict[str, tuple[int, int]] = {
    "month": (2_000_000, 200_000_000),
    "hour": (20_000, 10_000_000),
    "project": (500_000, 20_000_000_000),
    "ad": (10_000, 2_000_000_000),
}
KINDS: dict[str, Kind] = {"monthly": "month", "hourly": "hour", "project": "project"}
PERIODS = {
    "month": ("در ماه", "a month"),
    "hour": ("در ساعت", "an hour"),
    "project": ("برای پروژه", "for the project"),
    "ad": ("برای آگهی", "for the ad"),
}
SCALES = (
    (10**9, 10**7, "میلیارد", "billion"),
    (10**6, 10**4, "میلیون", "million"),
    (10**3, 10**3, "هزار", "thousand"),
)


class ImplausiblePayError(ValueError):
    pass


def whole(value: Any) -> Any:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ImplausiblePayError("Send a whole number of toman")
    if isinstance(value, int):
        return value
    text = value.strip()
    if not re.fullmatch(r"\d+|\d{1,3}([,،٬ _])\d{3}(?:\1\d{3})*", text):
        raise ValueError("Use whole toman with groups of three digits, for example 25,000,000")
    return to_ascii_digits(text).translate(str.maketrans("", "", ",،٬ _"))


Toman = Annotated[int, BeforeValidator(whole), Field(ge=0, le=10**12)]


def _parts(amount: int) -> tuple[str, str, str]:
    for size, step, fa, en in SCALES:
        if amount >= size and amount % step == 0:
            return f"{Decimal(amount) / size:f}", fa, en
    return f"{amount:,}", "", ""


def _fa(number: str) -> str:
    return to_fa_digits(number.replace(",", "٬").replace(".", "٫"))


def _join(*words: str) -> str:
    return " ".join(w for w in words if w)


def in_words(low: int | None, high: int | None, kind: str = "") -> dict[str, str]:
    period_fa, period_en = PERIODS.get(kind, ("", ""))
    if low is None and high is None:
        return {"fa": "", "en": ""}
    if low is not None and high is not None and low != high:
        a, a_fa, a_en = _parts(low)
        b, b_fa, b_en = _parts(high)
        same = a_fa == b_fa
        return {
            "fa": _join(_fa(a), "" if same else a_fa, "تا", _fa(b), b_fa, "تومان", period_fa),
            "en": _join(a, "" if same else a_en, "to", b, b_en, "toman", period_en),
        }
    number, fa, en = _parts(low if low is not None else high or 0)
    before_fa, before_en = ("", "") if low == high else ("از", "from")
    if low is None:
        before_fa, before_en = "تا", "up to"
    return {
        "fa": _join(before_fa, _fa(number), fa, "تومان", period_fa),
        "en": _join(before_en, number, en, "toman", period_en),
    }


def amount_in_words(amount: int, kind: str = "") -> dict[str, str]:
    return in_words(amount, amount, kind)


def rials_in_words(low: int | None, high: int | None, kind: str = "") -> dict[str, str]:
    return in_words(
        None if low is None else low // RIALS, None if high is None else high // RIALS, kind
    )


def warning(amount: int | None, kind: str, limits: Limits) -> Literal["too_low", "too_high"] | None:
    if amount is None or kind not in limits:
        return None
    least, most = limits[kind]
    if amount < least:
        return "too_low"
    return "too_high" if amount > most else None


def range_warning(
    low: int | None, high: int | None, kind: str, limits: Limits
) -> Literal["too_low", "too_high"] | None:
    return warning(low, kind, limits) or warning(high, kind, limits)


def _meant(amount: int, kind: str, limits: Limits) -> int | None:
    tries = [amount // RIALS] if warning(amount, kind, limits) == "too_high" else []
    tries = tries or [amount * 10**6, amount * 10**3]
    return next((t for t in tries if warning(t, kind, limits) is None), None)


def ensure_plausible(amount: int | None, kind: str, limits: Limits) -> None:
    found = warning(amount, kind, limits)
    if amount is None or found is None:
        return
    period = PERIODS[kind][1]
    least, most = (amount_in_words(v)["en"] for v in limits[kind])
    meant = _meant(amount, kind, limits)
    if found == "too_low":
        text = f"{amount} toman {period} is not possible"
        guess = "for {words} send {value}"
    else:
        text = f"{amount} toman {period} is more than Kadr takes from an assistant"
        guess = "if this was in rials, it is {words}: send {value}"
    if meant is not None:
        text += "; " + guess.format(words=amount_in_words(meant)["en"], value=meant)
    text += f". Expected: {least} to {most} {period}."
    if found == "too_high":
        text += " If a person really means more, they enter it on the page."
    raise ImplausiblePayError(text)


def ensure_range(low: int | None, high: int | None, kind: str, limits: Limits) -> None:
    ensure_plausible(low, kind, limits)
    ensure_plausible(high, kind, limits)
    if low is not None and high is not None and low > high:
        raise ImplausiblePayError(
            f"the lowest amount ({amount_in_words(low)['en']}) is more than the highest "
            f"({amount_in_words(high)['en']})"
        )
