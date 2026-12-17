import re
from dataclasses import dataclass
from enum import StrEnum


class FlagCategory(StrEnum):
    GENDER = "gender"
    AGE = "age"
    MARITAL = "marital"
    ETHNICITY = "ethnicity"
    RELIGION = "religion"
    APPEARANCE = "appearance"
    MILITARY = "military_service"
    HEALTH = "health"


@dataclass(frozen=True, slots=True)
class Flag:
    start: int
    end: int
    text: str
    category: FlagCategory
    suggestion: str
    source: str = "rule"

    def as_dict(self) -> dict[str, object]:
        return {
            "span": [self.start, self.end],
            "text": self.text,
            "category": self.category.value,
            "suggestion": self.suggestion,
            "source": self.source,
        }


SUGGESTIONS: dict[FlagCategory, dict[str, str]] = {
    FlagCategory.GENDER: {
        "en": "Remove gender. If it is a real legal requirement, define it as an explicit knock-out question with a justification.",
        "fa": "جنسیت را حذف کنید؛ اگر الزام قانونی واقعی است، آن را به‌صورت سؤال knock-out صریح با توجیه تعریف کنید.",
    },
    FlagCategory.AGE: {
        "en": "Remove age and describe the skill or experience you need instead (for example “at least 3 years of experience”).",
        "fa": "سن را حذف کنید و به‌جایش مهارت یا سابقه‌ی لازم را بنویسید (مثلاً «دست‌کم ۳ سال سابقه»).",
    },
    FlagCategory.MARITAL: {
        "en": "Marital status has nothing to do with doing the job; remove it.",
        "fa": "وضعیت تأهل ربطی به توان انجام کار ندارد؛ حذفش کنید.",
    },
    FlagCategory.ETHNICITY: {
        "en": "Remove ethnicity or mother tongue. If a working language is needed, state the proficiency level.",
        "fa": "قومیت یا زبان مادری را حذف کنید؛ اگر زبان کاری لازم است، سطح مهارت زبان را بنویسید.",
    },
    FlagCategory.RELIGION: {
        "en": "Remove religion and belief.",
        "fa": "مذهب و باور را حذف کنید.",
    },
    FlagCategory.APPEARANCE: {
        "en": "Remove appearance. If a dress code applies, write the dress code itself.",
        "fa": "ظاهر را حذف کنید؛ اگر پوشش کاری لازم است، خودِ قاعده‌ی پوشش را بنویسید.",
    },
    FlagCategory.MILITARY: {
        "en": "Military service status is never scored. If it is a legal requirement, use an explicit knock-out question only.",
        "fa": "وضعیت نظام وظیفه در امتیازدهی استفاده نمی‌شود؛ اگر الزام قانونی است، فقط به‌صورت knock-out صریح.",
    },
    FlagCategory.HEALTH: {
        "en": "Instead of health status, describe the essential tasks of the job (for example “lifting up to 10 kg”).",
        "fa": "به‌جای وضعیت سلامت، کارهای ضروری شغل را بنویسید (مثلاً «جابه‌جایی بار تا ۱۰ کیلوگرم»).",
    },
}

_FA = r"(?<![\w‌])"
_FA_END = r"(?![\w‌])"


def _w(pattern: str) -> str:
    return f"{_FA}(?:{pattern}){_FA_END}"


_RULES: tuple[tuple[FlagCategory, re.Pattern[str]], ...] = tuple(
    (cat, re.compile(pat, re.IGNORECASE))
    for cat, pat in (
        (FlagCategory.GENDER, _w(r"(?:فقط|ترجیحا|ترجیحاً)\s+(?:آقا|خانم|آقایان|بانوان)")),
        (
            FlagCategory.GENDER,
            _w(r"آقا|آقایان|خانم|خانم‌ها|بانوان|مرد|مردان|زن|زنان|مذکر|مونث|مؤنث|دختر|پسر"),
        ),
        (
            FlagCategory.GENDER,
            r"\b(?:male|female|men only|women only|man|woman|gentleman|lady|he/him|she/her)\b",
        ),
        (
            FlagCategory.AGE,
            _w(
                r"(?:حداکثر|حداقل|زیر|بالای|کمتر\s+از|بیشتر\s+از)\s+\d+\s+سال(?!\s*(?:سابقه|تجربه|کار))(?:\s+سن)?"
            ),
        ),
        (
            FlagCategory.AGE,
            _w(
                r"(?:محدوده‌ی|محدوده|شرط|حداکثر|حداقل)?\s*سن(?:ی)?|متولد(?:ین)?|جوان|جوانان|سن\s+بین"
            ),
        ),
        (
            FlagCategory.AGE,
            r"\b(?:age[ds]?|under\s+\d+|over\s+\d+|young|younger|recent\s+graduates?\s+only|digital\s+native|\d+\s*-\s*\d+\s+years\s+old)\b",
        ),
        (
            FlagCategory.MARITAL,
            _w(r"(?:ترجیحا|ترجیحاً)?\s*مجرد|متاهل|متأهل|وضعیت\s+تاهل|وضعیت\s+تأهل"),
        ),
        (FlagCategory.MARITAL, r"\b(?:single|married|unmarried|marital status)\b"),
        (
            FlagCategory.MILITARY,
            _w(r"(?:کارت\s+)?پایان\s+خدمت|معافیت(?:\s+دائم)?|نظام\s+وظیفه|سربازی"),
        ),
        (FlagCategory.MILITARY, r"\bmilitary service\b"),
        (
            FlagCategory.RELIGION,
            _w(r"مسلمان|شیعه|مذهب|متدین|متعهد\s+به\s+اسلام|ملتزم|اقلیت(?:‌های)?\s+دینی"),
        ),
        (FlagCategory.RELIGION, r"\b(?:muslim|christian|jewish|religious|religion)\b"),
        (
            FlagCategory.ETHNICITY,
            _w(
                r"بومی|فارس‌زبان|فارس\s+زبان|ترک‌زبان|کردزبان|عرب‌زبان|افغان|اتباع|غیر\s*ایرانی|زبان\s+مادری"
            ),
        ),
        (
            FlagCategory.ETHNICITY,
            r"\b(?:native\s+(?:speaker|persian|english)|nationality|ethnic(?:ity)?|race)\b",
        ),
        (
            FlagCategory.APPEARANCE,
            _w(
                r"خوش‌سیما|خوش\s+سیما|خوش‌چهره|خوش\s+چهره|خوش‌تیپ|خوش\s+تیپ|خوش‌برخورد\s+و\s+خوش‌سیما|ظاهر\s+آراسته|قد\s+بلند|قد\s+حداقل|وزن|عکس\s+پرسنلی"
            ),
        ),
        (
            FlagCategory.APPEARANCE,
            r"\b(?:attractive|good[- ]looking|well[- ]groomed|height|weight|photo required)\b",
        ),
        (
            FlagCategory.HEALTH,
            _w(r"سلامت\s+کامل\s+جسمانی|نداشتن\s+معلولیت|بدون\s+معلولیت|سالم\s+و\s+بدون"),
        ),
        (FlagCategory.HEALTH, r"\b(?:able[- ]bodied|no disabilit(?:y|ies))\b"),
    )
)

_LEN_PRESERVING = str.maketrans("يكىۀ۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یکیه01234567890123456789")


def check(text: str) -> list[Flag]:
    probe = text.translate(_LEN_PRESERVING)
    found: list[Flag] = []
    for category, rule in _RULES:
        for match in rule.finditer(probe):
            start, end = match.span()
            while start < end and probe[start].isspace():
                start += 1
            if start == end:
                continue
            snippet = text[start:end]
            lang = "fa" if any("\u0600" <= c <= "\u06ff" for c in snippet) else "en"
            found.append(Flag(start, end, snippet, category, SUGGESTIONS[category][lang]))
    found.sort(key=lambda f: (f.start, -(f.end - f.start)))
    result: list[Flag] = []
    for flag in found:
        if result and flag.start < result[-1].end:
            continue
        result.append(flag)
    return result


def unresolved(
    flags: list[dict[str, object]], overrides: list[dict[str, object]]
) -> list[dict[str, object]]:
    covered = {(str(o.get("category")), str(o.get("text"))) for o in overrides}
    return [f for f in flags if (str(f.get("category")), str(f.get("text"))) not in covered]
