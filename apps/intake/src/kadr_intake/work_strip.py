import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

from PIL import Image, ImageOps

from kadr_common.platform import ParsedField
from kadr_common.text import clean_fa, compact_key, normalize_fa
from kadr_intake.image_contacts import _runs
from kadr_intake.resume_fields import (
    _COMPANIES,
    _HISTORY_KEYS,
    _OTHER_KEYS,
    _PERIODS,
    _PERSONAL_KEYS,
    _ROLES,
    _heading,
    _jobs,
    _labeled,
    _labeled_column,
    _period,
)

_YEAR = re.compile(r"(?<!\d)(?:1[34]|19|20)\d{2}(?!\d)")
_OTHER = re.compile(
    r"(?:آموزش|تحصیل|دوره|کارآموزی|گواهی|مدرک|مهارت|پروژه|دانشگاه|"
    r"training|courses?|certificates?|education|projects?|skills?|university)",
    re.I,
)
_LABELS = _ROLES | _COMPANIES | _PERIODS


@dataclass(frozen=True)
class WorkStrip:
    rows: int
    distance_from_end: int
    height: int
    record: dict[str, str]


def _single_entry(lines: list[str]) -> dict[str, str] | None:
    if len(lines) == 1 and lines[0].count(":") == 3:
        separators = re.findall(r"[|•؛—]", lines[0])
        if len(separators) != 2 or separators[0] != separators[1]:
            return None
        lines = [part.strip() for part in lines[0].split(separators[0])]
    if len(lines) == 3:
        if not all(_labeled_column(line) for line in lines):
            return None
        titles = [value for row in lines if (value := _labeled(row, _ROLES))]
        companies = [value for row in lines if (value := _labeled(row, _COMPANIES))]
        periods = [value for row in lines if (value := _labeled(row, _PERIODS))]
        if len(titles) != 1 or len(companies) != 1 or len(periods) != 1:
            return None
        period = _period(periods[0])
        if not period:
            return None
        record = {
            "title": titles[0],
            "company": companies[0],
            "from": period[0],
            "to": period[1],
        }
    elif len(lines) == 1:
        line = lines[0]
        sentence = line.count(" در ") == 1 and line.count(" از ") == 1
        if not sentence and not any(line.count(d) == 2 for d in ("|", "•", "—", " - ", " – ")):
            return None
        entries = _jobs(lines, scan=True, in_history=True)
        if len(entries) != 1:
            return None
        record = entries[0]
    else:
        return None
    dates = sorted(_YEAR.findall(normalize_fa(" ".join(lines))))
    if dates != [record["from"], record["to"]]:
        return None
    role, employer = record["title"], record["company"]
    if compact_key(role) == compact_key(employer):
        return None
    for value in (role, employer):
        if value.casefold() in _LABELS or len(compact_key(value)) < 3 or len(value) > 120:
            return None
        if not all(c.isalpha() or c in " ‌-" for c in value):
            return None
        if re.search("[a-zA-Z]", value) and re.search("[آ-ی]", value):
            return None
    return record


def locate_work_strip(page: str, name: str | None) -> WorkStrip | None:
    if len(page) > 20000:
        return None
    lines = [clean_fa(line) for line in page.splitlines() if line.strip()]
    if not 2 <= len(lines) <= 200 or any(len(line) >= 400 for line in lines):
        return None
    if any(_heading(line) in _HISTORY_KEYS for line in lines):
        return None
    years = [i for i, line in enumerate(lines) for _ in _YEAR.finditer(normalize_fa(line))]
    if len(years) != 2 or years[0] != years[1]:
        return None
    last = years[0]
    height = 3 if lines[last].count(":") == 1 and _labeled(lines[last], _PERIODS) else 1
    start = last - height + 1
    if start < 1:
        return None
    above = lines[start - 1]
    if _heading(above) in _OTHER_KEYS or _OTHER.search(above):
        return None
    if any(
        _labeled(line, _LABELS)
        or any(line.count(d) >= 2 for d in ("|", "•", "—", " - ", " – "))
        or (" در " in line and " از " in line)
        for line in lines[:start] + lines[last + 1 :]
    ):
        return None
    record = _single_entry(lines[start : last + 1])
    if not record or (
        name and any(compact_key(name) == compact_key(record[k]) for k in ("title", "company"))
    ):
        return None
    return WorkStrip(len(lines), len(lines) - start, height, record)


def _inspect(text: str, evidence: WorkStrip) -> str | None:
    if len(text) > 2000:
        return None
    lines = [clean_fa(line) for line in text.splitlines() if line.strip()]
    if len(lines) != evidence.height + 1 or any(len(line) >= 400 for line in lines):
        return None
    heading = _heading(lines[0])
    if heading not in _HISTORY_KEYS or _single_entry(lines[1:]) != evidence.record:
        return None
    return heading


def _offset(text: str, evidence: WorkStrip) -> tuple[int, str | None] | None:
    if len(text) > 2000:
        return None
    lines = [clean_fa(value) for value in text.splitlines() if value.strip()]
    if any(len(line) >= 400 for line in lines):
        return None
    if evidence.height == 3 and len(lines) == 3:
        header, *fields = lines
        if (
            len(header) > 120
            or _heading(header) in _OTHER_KEYS
            or _OTHER.search(header)
            or not all(c.isalpha() or c in " ‌-" for c in header)
            or not all(_labeled_column(field) for field in fields)
        ):
            return None
        roles = [title for field in fields if (title := _labeled(field, _ROLES))]
        companies = [company for field in fields if (company := _labeled(field, _COMPANIES))]
        if roles != [evidence.record["title"]] or companies != [evidence.record["company"]]:
            return None
        known = _heading(header)
        return 1, known if known in _HISTORY_KEYS else None
    if evidence.height != 1 or len(lines) != 2:
        return None
    first, last = lines
    if _heading(last) in _OTHER_KEYS and _single_entry([first]) == evidence.record:
        return -1, None
    if (
        _heading(last) in _HISTORY_KEYS
        and _heading(first) not in _HISTORY_KEYS | _OTHER_KEYS
        and not _OTHER.search(first)
        and len(first) <= 120
        and all(c.isalpha() or c in " ‌-" for c in first)
    ):
        return 1, _heading(last)
    return None


def _compatible_fragment(text: str, record: dict[str, str]) -> bool:
    if len(text) > 2000:
        return False
    for line in (clean_fa(s) for s in text.splitlines() if s.strip()):
        if len(line) >= 400 or _heading(line) in _OTHER_KEYS or _OTHER.search(line):
            return False
        if _heading(line) in _HISTORY_KEYS:
            continue
        if row := _single_entry([line]):
            if row != record:
                return False
            continue
        if value := _labeled(line, _PERIODS):
            if _period(value) != (record["from"], record["to"]):
                return False
            continue
        if _YEAR.search(normalize_fa(line)) or any(c in line for c in "|•؛—"):
            return False
        for key, labels in (("title", _ROLES), ("company", _COMPANIES)):
            if (label := _labeled(line, labels)) and label != record[key]:
                return False
    return True


def _regions(
    rows: list[tuple[int, int]],
    start: int,
    height: int,
    crop: Callable[[int, int], Image.Image | None],
) -> list[tuple[int, Image.Image, Image.Image]]:
    found: list[tuple[int, Image.Image, Image.Image]] = []
    for slot in range(max(1, start - 2), min(len(rows) - height + 1, start + 3)):
        block = rows[slot - 1 : slot + height]
        sizes = [b - a for a, b in block]
        if min(sizes) < 10 or max(sizes) > min(125, min(sizes) * 1.5):
            continue
        if any(a - b > min(sizes) * 1.5 for (_, b), (a, _) in pairwise(block)):
            continue
        heading = crop(slot - 1, slot - 1)
        body = crop(slot, slot + height - 1)
        if not heading or not body or heading.width > 900 or heading.width * 1.5 > body.width:
            continue
        if body.width < max(sizes) * (10 if height == 1 else 5):
            continue
        if len(found) == 2:
            return []
        found.append((slot, heading, body))
    return found


def _contact_line(lines: list[str]) -> bool:
    if len(lines) != 1 or len(lines[0]) > 240:
        return False
    line = lines[0]
    return _heading(line) in _PERSONAL_KEYS | {"شمارهتماس", "contact", "contactdetails"} or bool(
        re.fullmatch(r"[^\s|:@]+@[^\s|:@]+\.[A-Za-z]{2,}", line)
        or re.fullmatch(r"(?:[+]۹۸|[+]98|[۰0])[۹9](?:[ -]?\d){9}", line)
    )


def read_work_strip(
    gray: Image.Image, evidence: WorkStrip, read: Callable[[bytes, str], str]
) -> ParsedField | None:
    ink = ImageOps.invert(gray).point(lambda value: 255 if value > 125 else 0)
    frame = ink.getbbox()
    if not frame:
        return None
    left, top, _, _ = frame
    zone = ink.crop(frame)
    rows = [
        (a, b) for a, b in _runs(zone.getprojection()[1], max(2, zone.height // 190)) if b - a >= 4
    ]
    discrepancy = abs(len(rows) - evidence.rows)
    if discrepancy > 4:
        return None
    seen_headings: set[str] = set()
    attempts = 0
    observed_ink = False

    def crop(first_row: int, last: int) -> Image.Image | None:
        if first_row < 0 or first_row > last or last >= len(rows):
            return None
        if not all(6 <= b - a <= 160 for a, b in rows[first_row : last + 1]):
            return None
        first, end = rows[first_row][0], rows[last][1]
        box = zone.crop((0, first, zone.width, end)).getbbox()
        if not box:
            return None
        width, height = box[2] - box[0], box[3] - box[1]
        if not 90 <= width <= 2300 or (width * 2 + 48) * (height * 2 + 48) > 3600000:
            return None
        return gray.crop((left + box[0], top + first + box[1], left + box[2], top + first + box[3]))

    def inspect(image: Image.Image, mode: str) -> str:
        nonlocal attempts, observed_ink
        attempts += 1
        pixels = io.BytesIO()
        ImageOps.expand(image, border=24, fill=255).save(pixels, format="PNG")
        observed = read(pixels.getvalue(), mode)
        observed_ink = observed_ink or bool(observed.strip())
        for line in observed[:2000].splitlines():
            if (key := _heading(clean_fa(line))) in _HISTORY_KEYS:
                seen_headings.add(key)
        return observed

    def enlarged(image: Image.Image) -> Image.Image:
        return image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)

    def label_matches(label: Image.Image, complete: bool) -> bool:
        line = clean_fa(inspect(label, "7"))
        if line:
            heading = _heading(line)
            return (
                heading in _HISTORY_KEYS
                and _heading(clean_fa(inspect(enlarged(label), "13"))) == heading
            )
        if not complete:
            return False
        scaled = label.resize(
            (round(label.width * 1.5), round(label.height * 1.5)), Image.Resampling.LANCZOS
        )
        lead = clean_fa(inspect(scaled, "8"))
        heading = _heading(lead)
        if heading not in _HISTORY_KEYS and (
            not lead
            or len(lead) > 40
            or heading in _OTHER_KEYS
            or _OTHER.search(lead)
            or not all(c.isalpha() or c in " ‌-" for c in lead)
        ):
            return False
        confirmation = clean_fa(inspect(enlarged(label), "13"))
        if heading not in _HISTORY_KEYS:
            heading = _heading(confirmation)
            if heading not in _HISTORY_KEYS:
                return False
            binary = label.point(lambda value: 0 if value < 130 else 255)
            return _heading(clean_fa(inspect(enlarged(binary), "8"))) == heading
        if _heading(confirmation) in _HISTORY_KEYS:
            return _heading(confirmation) == heading
        if (
            _heading(confirmation) in _OTHER_KEYS
            or _OTHER.search(confirmation)
            or len(confirmation) > 40
            or not all(c.isalpha() or c in " ‌-" for c in confirmation)
        ):
            return False
        retry = label.resize(
            (round(label.width * 1.7), round(label.height * 1.7)), Image.Resampling.LANCZOS
        )
        return _heading(clean_fa(inspect(retry, "13"))) == heading

    def separate(start: int, text: str) -> bool:
        if len(text) > 2000:
            return False
        lines = [clean_fa(s) for s in text.splitlines() if s.strip()]
        if discrepancy == 0 and (evidence.height != 3 or len(lines) != 3):
            return False
        if discrepancy > 2 and not lines:
            return False
        if lines:
            if len(lines) not in (evidence.height, evidence.height + 1):
                return False
            if len(lines) > evidence.height:
                header = lines.pop(0)
                if _heading(header) in _HISTORY_KEYS | _OTHER_KEYS or _OTHER.search(header):
                    return False
                if not all(c.isalpha() or c in " ‌-" for c in header):
                    return False
            if _single_entry(lines) != evidence.record:
                return False
        label = crop(start - 1, start - 1)
        entry = crop(start, start + evidence.height - 1)
        if not label or not entry or label.width > 900 or label.height > 125:
            return False
        if not label_matches(label, bool(lines)):
            return False
        first: list[str] = []
        for image, mode in ((entry, "6"), (enlarged(entry), "11")):
            reread = inspect(image, mode)
            if len(reread) > 2000:
                return False
            words = [clean_fa(s) for s in reread.splitlines() if s.strip()]
            if (
                mode == "11"
                and attempts < 8
                and evidence.height == 3
                and 0 < len(words) < 3
                and words == [line for line in first if line in words]
            ):
                retry = inspect(entry, "11")
                return (
                    len(retry) <= 2000
                    and [clean_fa(s) for s in retry.splitlines() if s.strip()] == first
                )
            if len(words) != evidence.height or _single_entry(words) != evidence.record:
                return False
            first = words
        return True

    def nearby(start: int, excerpt: str | None) -> ParsedField | None:
        empty_pair = attempts == 2 and not observed_ink
        if attempts > 1 and not empty_pair:
            return None
        if excerpt is not None and not _compatible_fragment(excerpt, evidence.record):
            return None
        region = None
        regions = _regions(rows, start, evidence.height, crop)
        if empty_pair and len(regions) != 1:
            return None
        if excerpt is not None and len(regions) == 1 and regions[0][0] == start:
            return None
        for slot, label, body in regions:
            raw = inspect(body, "6")
            if len(raw) > 2000:
                return None
            fields = [clean_fa(s) for s in raw.splitlines() if s.strip()]
            if _contact_line(fields):
                continue
            if region or len(fields) != evidence.height or _single_entry(fields) != evidence.record:
                return None
            region = slot, label, body
        if not region:
            return None
        slot, label, body = region
        if excerpt is not None and slot == start:
            return None
        if not label_matches(label, True) or len(seen_headings) != 1:
            return None
        image = body.resize(
            (round(body.width * 1.5), round(body.height * 1.5)),
            Image.Resampling.LANCZOS,
        )
        raw = inspect(image, "6")
        if len(raw) > 2000:
            return None
        fields = [clean_fa(s) for s in raw.splitlines() if s.strip()]
        if len(fields) != evidence.height or _single_entry(fields) != evidence.record:
            return None
        return ParsedField(value=[evidence.record], source="ocr-layout", confidence=0.45)

    start = len(rows) - evidence.distance_from_end
    if discrepancy > 3 or (discrepancy > 2 and evidence.height != 1):
        return nearby(start, None)
    block = crop(start - 1, start + evidence.height - 1)
    if not block:
        return None
    text = inspect(block, "6")
    heading = _inspect(text, evidence)
    if discrepancy > 2:
        if not separate(start, text):
            return nearby(start, text)
        return ParsedField(value=[evidence.record], source="ocr-layout", confidence=0.45)
    if not heading:
        offset = _offset(text, evidence)
        if not offset:
            if separate(start, text):
                return ParsedField(value=[evidence.record], source="ocr-layout", confidence=0.45)
            return nearby(start, text)
        start += offset[0]
        block = crop(start - 1, start + evidence.height - 1)
        if not block:
            return None
        text = inspect(block, "6")
        heading = _inspect(text, evidence)
        if offset[1] and offset[1] != heading:
            return None
        if not heading:
            if text.strip() and separate(start, text):
                return ParsedField(value=[evidence.record], source="ocr-layout", confidence=0.45)
            return None
    if _inspect(inspect(enlarged(block), "11"), evidence) != heading:
        return None
    return ParsedField(value=[evidence.record], source="ocr-layout", confidence=0.45)
