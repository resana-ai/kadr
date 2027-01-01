import io
import re
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image, ImageOps

from kadr_common.platform import ParsedField
from kadr_common.text import clean_fa, compact_key, normalize_fa
from kadr_intake.image_contacts import _runs
from kadr_intake.printed_years import printed_years
from kadr_intake.resume_fields import (
    _COMPANIES,
    _HISTORY_KEYS,
    _LABEL_START,
    _OTHER_KEYS,
    _PERIODS,
    _PERSONAL_KEYS,
    _ROLES,
    _heading,
    _labeled,
    _period,
    _scan_work_line,
)

_RANGE = re.compile(r"(?<!\d)([0-9]{1,4})\s*(?:تا|لغایت|[-‐‑–—−])\s*(?:سال\s*)?([0-9]{1,4})(?!\d)")
_YEAR = re.compile(r"(?<!\d)(?:1[34]|19|20)\d{2}(?!\d)")
_LABELS = _ROLES | _COMPANIES | _PERIODS
_CONTACT_KEYS = {
    _heading(label)
    for label in (
        "شماره تلفن",
        "تلفن همراه",
        "شماره تماس",
        "شماره همراه",
        "تلفن",
        "موبایل",
        "همراه",
        "رایانامه",
        "ایمیل",
        "پست الکترونیک",
        "پست الکترونیکی",
        "email",
        "phone",
        "mobile",
    )
}


@dataclass(frozen=True)
class WorkBlock:
    lines: tuple[str, ...]
    position: int
    heading: str
    context: tuple[str, ...]
    role: str
    employer: str
    dates: tuple[str, str]
    damaged: bool


def _contact(value: str) -> bool:
    key, sep, text = value.partition(":")
    if sep:
        if _heading(key) not in _CONTACT_KEYS:
            return False
        value = text.strip()
        if not value:
            return True
    return bool(
        re.fullmatch(r"[^:@\s]+@[^:@\s]+\.[^:@\s]+", value)
        or (re.fullmatch(r"[+()\d -]{10,24}", value) and sum(c.isdecimal() for c in value) >= 10)
    )


def _without_sidebar(line: str) -> str:
    if ":" not in line:
        for space in re.finditer(" ", line):
            before, after = line[: space.start()], line[space.end() :]
            if _heading(before) in _PERSONAL_KEYS and _heading(after) in _HISTORY_KEYS:
                return after
        return line
    labels = list(_LABEL_START.finditer(line))
    if len(labels) == 1 and (start := labels[0].start()) and _contact(line[:start].strip()):
        return line[start:]
    return line


def _lines(page: str) -> list[str]:
    if len(page) > 20000:
        return []
    lines = [line for line in page.splitlines() if line.strip()]
    if len(lines) > 200 or any(len(line) >= 400 for line in lines):
        return []
    return [_scan_work_line(_without_sidebar(clean_fa(line))) for line in lines]


def locate_work_block(page: str, *, allow_damaged: bool = False) -> WorkBlock | None:
    lines = _lines(page)
    if len(lines) < 6 or not any(re.search("[آ-ی]", line) for line in lines):
        return None
    periods = [
        (i, match)
        for i, line in enumerate(lines)
        for match in _RANGE.finditer(normalize_fa(line))
        if _labeled(line, _PERIODS) or (_YEAR.fullmatch(match[1]) and _YEAR.fullmatch(match[2]))
    ]
    if len(periods) != 1:
        return None
    index, span = periods[0]
    dates = span[1], span[2]
    if index < 2 or min(map(len, dates)) < 2:
        return None
    damaged = any(len(year) == 4 and not _YEAR.fullmatch(year) for year in dates)
    if damaged and not allow_damaged:
        return None
    if len(_YEAR.findall(normalize_fa(page))) != sum(bool(_YEAR.fullmatch(y)) for y in dates):
        return None
    headings = [i for i, value in enumerate(lines) if _heading(value) in _HISTORY_KEYS]
    if len(headings) > 1 or (headings and not 2 <= index - headings[0] <= 6):
        return None
    start = headings[0] + 1 if headings else max(0, index - 4)
    nearby = lines[start:index]
    if any(line.count(":") > 1 for line in lines[start : index + 1]):
        return None
    if any(_heading(line) in _OTHER_KEYS for line in nearby[-3:]):
        return None
    if any(_labeled(line, _LABELS) and not start <= i <= index for i, line in enumerate(lines)):
        return None
    roles = [role for line in nearby if (role := _labeled(line, _ROLES))]
    employers = [company for line in nearby if (company := _labeled(line, _COMPANIES))]
    if not (roles or employers) or len(roles) > 1 or len(employers) > 1:
        return None
    if damaged and not (headings and roles and employers and all(len(y) == 4 for y in dates)):
        return None
    if not headings and not _labeled(lines[index], _PERIODS):
        return None
    if any(_labeled(line, _PERIODS) for line in nearby) or _labeled(
        lines[index], _ROLES | _COMPANIES
    ):
        return None
    return WorkBlock(
        tuple(lines),
        index,
        _heading(lines[headings[0]]) if headings else "",
        tuple(compact_key(line) for line in nearby),
        compact_key(roles[0]) if roles else "",
        compact_key(employers[0]) if employers else "",
        dates,
        damaged,
    )


def _crop(gray: Image.Image, block: WorkBlock) -> Image.Image | None:
    ink = gray.point(lambda level: 255 if level < 120 else 0)
    frame = ink.getbbox()
    if not frame:
        return None
    body = ink.crop(frame)
    gap = max(3, gray.height // 240)
    rows = [(a, b) for a, b in _runs(body.getprojection()[1], gap) if b - a >= 7]
    if len(rows) < 5:
        return None
    header = rows[1][0]
    widths = body.crop((0, header, body.width, body.height)).getprojection()[0]
    gutters = [
        (a, b)
        for a, b in _runs([int(not occupied) for occupied in widths])
        if b - a >= max(18, body.width // 55) and body.width // 5 <= a < b <= 4 * body.width // 5
    ]
    left, right = 0, body.width
    top, bottom = 0, body.height
    if len(gutters) == 1:
        a, b = gutters[0]
        if a >= body.width - b:
            right = a
        else:
            left = b
        top = header
    else:
        offset = len(rows) - len(block.lines)
        if abs(offset) > 4:
            return None
        lo = max(0, block.position + min(0, offset) - 6)
        hi = min(len(rows) - 1, block.position + max(0, offset) + 1)
        top, bottom = rows[lo][0], rows[hi][1]
    box = body.crop((left, top, right, bottom)).getbbox()
    if not box:
        return None
    x, y = frame[0] + left, frame[1] + top
    crop = gray.crop((x + box[0], y + box[1], x + box[2], y + box[3]))
    if min(crop.size) < 100 or (crop.width + 32) * (crop.height + 32) > 1600000:
        return None
    return ImageOps.expand(crop, border=16, fill=255)


def _record(text: str, block: WorkBlock, name: str) -> tuple[str, str, str, str] | None:
    lines = [line for line in _lines(text) if not _contact(line)]
    headings = [i for i, line in enumerate(lines) if _heading(line) in _HISTORY_KEYS]
    if len(headings) != 1:
        return None
    pos = headings[0]
    heading = _heading(lines[pos])
    if block.heading and heading != block.heading:
        return None
    if any(_labeled(line, _LABELS) and not pos < i <= pos + 3 for i, line in enumerate(lines)):
        return None
    values = []
    for labels in (_ROLES, _COMPANIES, _PERIODS):
        found = [value for row in lines[pos + 1 : pos + 4] if (value := _labeled(row, labels))]
        if len(found) != 1:
            return None
        values.append(found[0])
    title, company, period = values
    if any(
        len(value) > 120
        or len(compact_key(value)) < 3
        or value in _LABELS
        or _heading(value) in _OTHER_KEYS | _HISTORY_KEYS
        or not all(c.isalpha() or c in " ‌-" for c in value)
        for value in (title, company)
    ):
        return None
    role, employer = compact_key(title), compact_key(company)
    if len({compact_key(name), role, employer}) != 3:
        return None
    if (block.role and role != block.role) or (block.employer and employer != block.employer):
        return None
    if not any(
        role in title_line and employer in company_line and i != j
        for i, title_line in enumerate(block.context)
        for j, company_line in enumerate(block.context)
    ):
        return None
    signature = "|".join(_heading(normalize_fa(line)) for line in lines[pos : pos + 4])
    return signature, title, company, period


def _confirmed(text: str, block: WorkBlock, name: str) -> tuple[str, dict[str, str]] | None:
    result = _record(text, block, name)
    if not result:
        return None
    signature, title, company, period = result
    years = _period(period)
    if not years or not all(year.isdecimal() for year in years):
        return None
    if len(_YEAR.findall(normalize_fa(text))) != 2:
        return None
    if all(len(year) == 4 for year in block.dates):
        if sorted(block.dates) != list(years):
            return None
    elif not any(
        all(
            y.startswith(part) or y.endswith(part)
            for part, y in zip(block.dates, pair, strict=True)
        )
        for pair in (years, years[::-1])
    ):
        return None
    return signature, {"title": title, "company": company, "from": years[0], "to": years[1]}


def _corroborates(observed: str, year: str) -> bool:
    if _YEAR.fullmatch(observed):
        return observed == year
    return sum(a != b for a, b in zip(observed, year, strict=True)) == 1


def _read_printed(
    gray: Image.Image, block: WorkBlock, name: str, read: Callable[[bytes, str], str]
) -> ParsedField | None:
    result = _record("\n".join(block.lines), block, name)
    if not result:
        return None
    _, title, company, period = result
    if _period(period) or not re.fullmatch(
        r"(?:از *)?(?:سال *)?[0-9]{4} *(?:تا|لغایت|[-‐‑–—−]) *(?:سال *)?[0-9]{4}",
        normalize_fa(period),
    ):
        return None
    printed = printed_years(gray)
    if not printed:
        return None
    band, pair = printed
    if not any(
        all(_corroborates(a, b) for a, b in zip(block.dates, order, strict=True))
        for order in (pair, pair[::-1])
    ):
        return None
    buf = io.BytesIO()
    ImageOps.expand(band, border=18, fill=255).save(buf, format="PNG")
    seen = _lines(read(buf.getvalue(), "7"))
    if len(seen) != 1:
        return None
    label, _, value = seen[0].partition(":")
    prior = block.lines[block.position]
    if label not in _PERIODS or _heading(label) != _heading(prior.partition(":")[0]):
        return None
    if normalize_fa(value) != normalize_fa(period) and _period(value.strip()) != pair:
        return None
    job = {"title": title, "company": company, "from": pair[0], "to": pair[1]}
    return ParsedField(value=[job], source="ocr-layout", confidence=0.4)


def read_work_block(
    gray: Image.Image, block: WorkBlock, name: str, read: Callable[[bytes, str], str]
) -> ParsedField | None:
    if block.damaged:
        return _read_printed(gray, block, name, read)
    crop = _crop(gray, block)
    if crop is None:
        return None
    buf = io.BytesIO()
    crop.save(buf, format="PNG", compress_level=1)
    pixels = buf.getvalue()
    original = _confirmed("\n".join(block.lines), block, name)
    first = original or _confirmed(read(pixels, "6"), block, name)
    if not first or _confirmed(read(pixels, "11"), block, name) != first:
        return None
    return ParsedField(value=[first[1]], source="ocr-layout", confidence=0.45)
