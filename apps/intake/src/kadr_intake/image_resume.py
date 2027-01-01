import io
import re
import subprocess
from itertools import pairwise
from pathlib import Path

from PIL import Image, ImageOps

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import clean_fa, compact_key, normalize_email, normalize_fa, normalize_phone
from kadr_intake.image_contacts import (
    _EMAIL_LABELS,
    _PHONE_LABELS,
    ScanPage,
    _header_contrast,
    _label_value,
    _runs,
    image_contacts,
)
from kadr_intake.ocr import read_png
from kadr_intake.printed_job import (
    can_confirm_job,
    confirm_printed_job,
    needs_employer_check,
    recheck_employer,
)
from kadr_intake.resume_fields import (
    _COLUMNS,
    _COMPANIES,
    _HISTORY_KEYS,
    _NAME_LABELS,
    _OTHER_KEYS,
    _PERIODS,
    _PERSONAL_KEYS,
    _ROLES,
    _heading,
    _jobs,
    _labeled,
    _name,
    _period,
    _scan_work_line,
    resume_fields,
)
from kadr_intake.scan_period import align_text, dotted_columns, right_edge_period
from kadr_intake.work_block import locate_work_block, read_work_block
from kadr_intake.work_strip import locate_work_strip, read_work_strip

_FRAGMENT = re.compile(r"(?:^| )(?:[a-z]{2,5}|[A-Z][a-z]{2})(?: |$)")
_YEAR = re.compile(r"(?<!\d)(?:1[34]|19|20)\d{2}(?!\d)")
_TERM = re.compile(r"([0-9]{1,5}) *(?:تا|to|[-–—−]) *([0-9]{1,5})")


def _one_job(jobs: ParsedField | None) -> dict[str, str] | None:
    if not jobs or not isinstance(jobs.value, list) or len(jobs.value) != 1:
        return None
    return jobs.value[0] if isinstance(jobs.value[0], dict) else None


def _single_job(doc: ParsedDocument) -> dict[str, str] | None:
    return _one_job(resume_fields(doc).get("experience"))


def _mixed(value: str) -> bool:
    return bool(_FRAGMENT.search(value) and re.search("[آ-ی]", value))


def _consistent(
    original: dict[str, str] | None,
    row: dict[str, str],
    page: str,
) -> bool:
    if original:
        if any(row[key] != original[key] for key in ("from", "to")):
            return False
        changed = [key for key in ("company", "title") if original[key] != row[key]]
        if len(changed) != 1:
            return False
        key = changed[0]
        before, after = original[key], row[key]
        if not _mixed(before) or re.search("[a-zA-Z]", after):
            return False
        anchor = compact_key(_FRAGMENT.sub(" ", before))
        return len(anchor) >= 3 and anchor in compact_key(after)
    text = normalize_fa(page)
    years = list(_YEAR.finditer(text))
    if len(years) != 2 or years[1].start() - years[0].end() > 9:
        return False
    dates = [hit[0] for hit in years]
    expected = [row["from"], row["to"]]
    employer = compact_key(row["company"])
    if len(employer) < 3 or sorted(dates) != expected:
        return False
    nearby = compact_key(text[max(0, years[0].start() - 135) : years[0].start()])
    if dates == expected and employer in nearby:
        return True
    role = compact_key(row["title"])
    if len(role) < 3:
        return False
    for line in page.splitlines()[:200]:
        if len(line) > 280:
            continue
        normalized = normalize_fa(line)
        pair = list(_YEAR.finditer(normalized))
        if len(pair) != 2 or compact_key(normalized[: pair[0].start()]):
            continue
        separator = normalized[pair[0].end() : pair[1].start()].strip()
        trailing = compact_key(normalized[pair[1].end() :])
        return separator in {"تا", "-", "–", "—", "−", "to"} and trailing == employer + role
    return False


def _read(pixels: bytes, mode: str) -> str:
    return read_png(pixels, "fas", mode)[:40000].decode("utf-8", errors="replace")


def _read_job(doc: ParsedDocument, pixels: bytes, mode: str) -> dict[str, str] | None:
    page = _read(pixels, mode)
    read = doc.model_copy(update={"pages": [page], "fields": {}})
    known = resume_fields(read).get("experience")
    if known:
        return _one_job(known)
    if len(_YEAR.findall(normalize_fa(page))) != 2:
        return None
    return _work_row(page, None)


def _image_bytes(image: Image.Image) -> bytes:
    stream = io.BytesIO()
    image.save(stream, format="PNG", compress_level=1)
    return stream.getvalue()


def _header_context(first: str, jobs: ParsedField | None) -> bool:
    return _heading(first) in _PERSONAL_KEYS or bool(
        jobs
        and isinstance(jobs.value, list)
        and any(
            isinstance(job, dict)
            and isinstance(job.get("title"), str)
            and compact_key(first)
            and compact_key(first) == compact_key(job["title"])
            for job in jobs.value
        )
    )


def _contact_header(doc: ParsedDocument) -> bool:
    email = doc.fields.get("email")
    if (
        not email
        or email.source not in {"pattern", "ocr-glyph"}
        or not isinstance(email.value, str)
    ):
        return False
    address = normalize_email(email.value)
    page = doc.pages[0]
    if not address or len(page) > 20000 or page.count("@") > 1:
        return False
    lines = [clean_fa(x) for x in page.splitlines() if x.strip()]
    if not 3 <= len(lines) <= 200 or any(len(s) >= 400 for s in lines):
        return False
    if _heading(lines[0]) in _HISTORY_KEYS | _OTHER_KEYS or _labeled(lines[0], _ROLES | _COMPANIES):
        return False
    visible = next(
        (i for i, line in enumerate(lines[:6]) if normalize_email(line) == address), None
    )
    if visible is None and ("@" in page or email.source != "ocr-glyph"):
        return False
    if any(
        _heading(s) in _HISTORY_KEYS | _OTHER_KEYS or _labeled(s, _ROLES | _COMPANIES)
        for s in lines[: visible if visible is not None else 2]
    ):
        return False
    numbers = [
        (i, number)
        for i, s in enumerate(lines)
        if re.fullmatch(r"[+()\d -]{9,24}", s) and (number := normalize_phone(s))
    ]
    phone = doc.fields.get("phone")
    if phone:
        if phone.source not in {"pattern", "ocr-glyph"} or not isinstance(phone.value, str):
            return False
        expected = normalize_phone(phone.value)
        if not expected:
            return False
        if not numbers:
            return phone.source == "ocr-glyph"
        return (
            len(numbers) == 1
            and numbers[0][1] == expected
            and visible is not None
            and abs(numbers[0][0] - visible) == 1
        )
    if visible is None or numbers or _heading(lines[0]) not in _PERSONAL_KEYS:
        return False
    headings = [i for i, row in enumerate(lines) if _heading(row) in _HISTORY_KEYS]
    if len(headings) != 1 or headings[0] <= visible:
        return False
    section = lines[headings[0] + 1 : headings[0] + 4]
    if len(section) < 2 or not _labeled(section[0], _ROLES | _COMPANIES):
        return False
    if _labeled(section[1], _PERIODS):
        return True
    return (
        len(section) == 3
        and section[1].count(":") == 1
        and _heading(section[1].partition(":")[0]) not in _OTHER_KEYS
        and bool(_labeled(section[2], _PERIODS))
    )


def _name_prompt(page: str) -> tuple[str, str] | None:
    first = next((clean_fa(x) for x in page[:600].splitlines() if x.strip()), "")
    if first.count(":") == 1:
        left, right = (s.strip().casefold() for s in first.split(":"))
        for label, value in ((left, right), (right, left)):
            if label in _NAME_LABELS and (not value or (value.isalpha() and len(value) >= 3)):
                return _heading(label), value
    if ":" not in first:
        for label in ("full name", "نام و نام خانوادگی", "نام و نام‌خانوادگی", "نام کامل"):
            if first.casefold().startswith(label + " "):
                value = first[len(label) :].strip()
                if _name([f"{label}: {value}"], has_contact=True):
                    return _heading(label), value
    return None


def _latin_identity(doc: ParsedDocument) -> str:
    email = doc.fields.get("email")
    if not email or email.source != "pattern" or not isinstance(email.value, str):
        return ""
    address = normalize_email(email.value)
    if not address or doc.pages[0].count("@") != 1:
        return ""
    lines = [clean_fa(s) for s in doc.pages[0][:600].splitlines() if s.strip()]
    if len(lines) < 2 or normalize_email(lines[1]) != address:
        return ""
    first = lines[0]
    if not re.fullmatch(r"[A-Z][A-Za-z]{1,39} [A-Z][A-Za-z]{1,39}", first):
        return ""
    tokens = first.casefold().split()
    if re.split(r"[._-]", address.partition("@")[0]) != tokens:
        return ""
    if {"career", "contact", "company", "profile", "resume", "team", "manager"} & set(tokens):
        return ""
    return first


def _contact_section(doc: ParsedDocument) -> bool:
    email = doc.fields.get("email")
    if not email or email.source != "pattern" or not isinstance(email.value, str):
        return False
    address = normalize_email(email.value)
    page = doc.pages[0]
    if not address or page.count("@") != 1:
        return False
    lines = [clean_fa(s).casefold() for s in page[:600].splitlines() if s.strip()]
    if not lines or _heading(lines[0]) not in {
        "اطلاعاتتماس",
        "مشخصاتتماس",
        "راههایارتباطی",
        "تماسبامن",
    }:
        return False
    for line in lines[1:4]:
        if "@" in line:
            return normalize_email(_label_value(line, _EMAIL_LABELS) or line) == address
        value = _label_value(line, _PHONE_LABELS) or line
        if not re.fullmatch(r"[+()\d -]{9,24}", value) or not normalize_phone(value):
            return False
    return False


def _header_name(
    gray: Image.Image, doc: ParsedDocument, *, require_label: bool = False
) -> str | None:
    header = _header_contrast(gray.crop((0, 0, gray.width, min(600, gray.height // 3))))
    ink = ImageOps.invert(header).point(lambda v: 255 if v > 125 else 0)
    widths = ink.resize((1, ink.height), Image.Resampling.BOX).tobytes()
    for start, stop in _runs([int(v >= 160) for v in widths]):
        if stop - start <= min(12, max(2, ink.width // 90)):
            ink.paste(0, (0, start, ink.width, stop))
    bands = list(_runs(ink.getprojection()[1], max(4, gray.height // 225)))
    if len(bands) < 2:
        return None
    top, bottom = bands[0]
    below, end = bands[1]
    height = bottom - top
    prompt = _name_prompt(doc.pages[0])
    label, fragment = prompt or ("", "")
    latin = "" if label else _latin_identity(doc)
    require_label = require_label or bool(label)
    ratio = 0.9 if label else 1.25
    if not (12 <= height <= 130 and below - bottom >= 8 and height >= ratio * (end - below)):
        return None
    box = ink.crop((0, top, ink.width, bottom)).getbbox()
    if not box:
        return None
    left, _, right, _ = box
    if not 3 * height < right - left < min(42 * height, 1800):
        return None
    line = header.crop((left, top, right, bottom))
    first = _image_bytes(ImageOps.expand(line, border=20, fill=255))
    enlarged = line.resize((line.width * 2, line.height * 2), Image.Resampling.LANCZOS)
    second = _image_bytes(ImageOps.expand(enlarged, border=24, fill=255))
    english = bool(latin or (label and label.isascii()))
    if english:
        one = clean_fa(read_png(first, "eng", "6")[:4000].decode("utf-8", errors="replace"))
        two = clean_fa(read_png(second, "eng", "11")[:4000].decode("utf-8", errors="replace"))
    else:
        one = clean_fa(_read(first, "7"))
        if one:
            two = clean_fa(_read(second, "6"))
            if not two and require_label and one.count(":") == 1 and _labeled(one, _NAME_LABELS):
                if clean_fa(_read(first, "13")) != one:
                    return None
                two = clean_fa(_read(second, "8"))
        else:
            one = clean_fa(_read(first, "13"))
            two = clean_fa(_read(second, "8"))
    if not one or one != two:
        return None
    if latin and one != latin:
        return None
    if not latin and require_label and (one.count(":") != 1 or not _labeled(one, _NAME_LABELS)):
        return None
    if label and label not in {_heading(part) for part in one.split(":")}:
        return None
    result = latin or _name([one], has_contact=True)
    alphabet = r"[a-zA-Z ]+" if english else r"[\u0621-\u06ff\u200c ]+"
    if not result or not re.fullmatch(alphabet, result):
        return None
    if fragment and not (
        fragment.casefold() in {word.casefold() for word in result.split()}
        or compact_key(fragment) == compact_key(result)
    ):
        return None
    key = compact_key(result)
    if set(result.split()) & {
        "تحلیلگر",
        "توسعه‌دهنده",
        "توسعه",
        "مشاور",
        "متخصص",
        "پژوهشگر",
        "تکنسین",
        "متقاضی",
        "گروه",
        "سازمان",
        "شغل",
        "پروفایل",
        "منابع",
        "مسئول",
    }:
        return None
    jobs = resume_fields(doc).get("experience")
    if jobs and isinstance(jobs.value, list):
        for job in jobs.value:
            if isinstance(job, dict) and any(
                compact_key(str(job.get(k) or "")) == key for k in ("company", "title")
            ):
                return None
    lines = [clean_fa(line) for line in doc.pages[0][:4000].splitlines() if line.strip()][:10]
    remaining = lines[1:] if prompt else lines
    if not lines or any(
        compact_key(value) != key for line in remaining if (value := _labeled(line, _NAME_LABELS))
    ):
        return None
    if require_label or latin or _contact_section(doc):
        tail = [clean_fa(x) for x in doc.pages[0].splitlines() if x.strip()][2 if latin else 1 :]
        if any(_labeled(row, _NAME_LABELS) or key in compact_key(row) for row in tail):
            return None
    if (
        not latin
        and ":" not in one
        and not (
            _header_context(lines[0], jobs)
            or (set(result.split()) & set(lines[0].split()) and re.search("[a-zA-Z]", lines[0]))
        )
    ):
        return None
    return result


def _missing_work_value(lines: list[str]) -> tuple[int, str, tuple[str, str], bool] | None:
    roles = [(i, value) for i, line in enumerate(lines) if (value := _labeled(line, _ROLES))]
    companies = [
        (i, value) for i, line in enumerate(lines) if (value := _labeled(line, _COMPANIES))
    ]
    if len(roles) + len(companies) != 1:
        return None
    i, known = (roles or companies)[0]
    if i < 1 or i + 1 >= len(lines) or _heading(lines[i - 1]) not in _HISTORY_KEYS:
        return None
    if not 3 <= len(compact_key(known)) <= 120 or "@" in known or ":" in known:
        return None
    if roles and (_mixed(known) or not all(c.isalpha() or c in " ‌-" for c in known)):
        return None
    period = _period(_labeled(lines[i + 1], _PERIODS))
    if not period or not all(y.isdecimal() for y in period):
        return None
    return i, known, period, bool(roles)


def _labeled_header_context(page: str, *, has_entry: bool, damaged_period: bool = False) -> bool:
    if len(page) > 20000:
        return False
    lines = [clean_fa(x) for x in page.splitlines() if x.strip()]
    if not 3 <= len(lines) <= 200 or any(len(line) >= 400 for line in lines):
        return False
    first = lines[0]
    if _heading(first) in _HISTORY_KEYS | _OTHER_KEYS or _labeled(first, _COMPANIES | _ROLES):
        return False
    if not damaged_period:
        return has_entry or bool(_missing_work_value(lines))
    headings = [i for i, line in enumerate(lines) if _heading(line) in _HISTORY_KEYS]
    if len(headings) != 1 or headings[0] + 2 >= len(lines):
        return False
    field, span = lines[headings[0] + 1 : headings[0] + 3]
    if field.count(":") != 1 or span.count(":") != 1:
        return False
    known = _labeled(field, _ROLES | _COMPANIES)
    period = normalize_fa(_labeled(span, _PERIODS))
    return (
        3 <= len(compact_key(known)) <= 120
        and all(c.isalpha() or c in " ‌-" for c in known)
        and bool(_TERM.fullmatch(period))
    )


def _section_confirms(section: str, page: str, row: dict[str, str]) -> bool:
    if _consistent(None, row, section):
        return True
    lines = [clean_fa(x) if len(x) < 400 else "" for x in page.splitlines() if x.strip()]
    anchor = _missing_work_value(lines)
    if not anchor:
        return False
    _, role, dates, missing_employer = anchor
    return missing_employer and role == row["title"] and dates == (row["from"], row["to"])


def _isolated_work_value(
    ink: Image.Image,
    gray: Image.Image,
    frame: tuple[int, int, int, int],
    lines: list[str],
    anchor: tuple[int, str, tuple[str, str], bool],
    name: str,
) -> ParsedField | None:
    left, top, right, _ = frame
    zone = ink.crop(frame)
    bands = [
        (a, b) for a, b in _runs(zone.getprojection()[1], max(2, zone.height // 190)) if b - a >= 4
    ]
    position, known, period, missing_employer = anchor
    retained, lost = (_ROLES, _COMPANIES) if missing_employer else (_COMPANIES, _ROLES)
    if name and compact_key(known) == compact_key(name):
        return None
    end = len(bands) - len(lines) + position - 1
    if abs(end - position) > 3:
        return None
    if abs(end - position) > 1:
        position = (position + end) // 2

    def crop(start: int, stop: int) -> Image.Image | None:
        a, b = bands[start][0], bands[stop][1]
        box = zone.crop((0, a, zone.width, b)).getbbox()
        if not box or (box[2] - box[0]) * (b - a) > 1400000:
            return None
        return gray.crop((left, top + a, right, top + b)).crop(box)

    def single(slot: int, scale: int = 1) -> str:
        row = crop(slot, slot)
        if not row or not (9 <= row.height <= 120 and 40 <= row.width <= 1950):
            return ""
        if scale != 1:
            row = row.resize((row.width * scale, row.height * scale), Image.Resampling.LANCZOS)
        pixels = _image_bytes(ImageOps.expand(row, border=17, fill=255))
        text = _read(pixels, "13").strip()
        if not text and scale == 1:
            retry = row.resize(
                (round(row.width * 1.4), round(row.height * 1.4)), Image.Resampling.LANCZOS
            )
            retry_pixels = _image_bytes(ImageOps.expand(retry, border=17, fill=255))
            text = _read(retry_pixels, "8").strip()
        if len(text.splitlines()) != 1 or text.count(":") != 1:
            return ""
        return clean_fa(text)

    for slot in dict.fromkeys((position, end, end + 1, end - 1)):
        if slot < 1 or slot + 2 >= len(bands):
            continue
        section = crop(slot - 1, slot + 2)
        if not section:
            continue
        reading = _read(_image_bytes(ImageOps.expand(section, border=17, fill=255)), "6")
        block = [clean_fa(x) for x in reading.splitlines() if x.strip()]
        if (
            len(block) not in (2, 3, 4)
            or _heading(block[0]) != _heading(lines[anchor[0] - 1])
            or _period(_labeled(block[-1], _PERIODS)) != period
        ):
            continue

        first = single(slot)
        retained_first = compact_key(_labeled(first, retained)) == compact_key(known)
        if len(block) == 2:
            if slot not in (position, end):
                return None
            retained_slot = slot if retained_first else slot + 1
            reference = first if retained_first else single(retained_slot)
            if (
                reference != lines[anchor[0]]
                or _labeled(reference, retained) != known
                or single(retained_slot, 2) != reference
            ):
                return None
        else:
            reference = block[1] if retained_first else block[-2]
            if compact_key(_labeled(reference, retained)) != compact_key(known):
                return None
        confirm_period = (
            len(block) == 2 or missing_employer or retained_first or slot not in (position, end)
        )
        if confirm_period and _period(_labeled(single(slot + 2), _PERIODS)) != period:
            return None

        index = slot + int(retained_first)
        recovered = _labeled(single(index) if retained_first else first, lost)
        if (
            not 2 <= len(recovered) <= 120
            or not all(c.isalpha() or c in " ‌-" for c in recovered)
            or not any(c.isalpha() for c in recovered)
            or compact_key(recovered) in {compact_key(known), compact_key(name)}
            or (missing_employer and (len(compact_key(recovered)) < 3 or _mixed(recovered)))
            or _labeled(single(index, 2), lost) != recovered
        ):
            return None
        if len(block) == 4 and _labeled(block[2 if retained_first else 1], lost) != recovered:
            return None
        title, company = (known, recovered) if missing_employer else (recovered, known)
        item = {"title": title, "company": company, "from": period[0], "to": period[1]}
        return ParsedField(value=[item], source="ocr-layout", confidence=0.5)
    return None


def _history(
    gray: Image.Image, doc: ParsedDocument, original: dict[str, str] | None, page: str
) -> ParsedField | None:
    ink = ImageOps.invert(gray).point(lambda value: 255 if value > 125 else 0)
    frame = ink.getbbox()
    if not frame:
        return None
    if original is None:
        lines = [clean_fa(x) if len(x) < 400 else "" for x in page.splitlines() if x.strip()]
        if (
            len(lines) > 200
            or sum(bool(_labeled(x, _COMPANIES)) for x in lines) > 1
            or sum(_heading(x) in _HISTORY_KEYS for x in lines) > 1
        ):
            return None
        for index, line in enumerate(lines):
            if len(_YEAR.findall(normalize_fa(line))) != 2:
                continue
            if any(_heading(value) in _HISTORY_KEYS for value in lines[index + 1 :]):
                return None
            if any(line.count(separator) >= 2 for separator in ("|", "•", "—")) and any(
                _labeled(value, _COMPANIES) or _labeled(value, _ROLES)
                for value in lines[index + 1 :]
            ):
                return None
        if anchor := _missing_work_value(lines):
            person = resume_fields(doc).get("name")
            name = person.value if person and isinstance(person.value, str) else ""
            return _isolated_work_value(ink, gray, frame, lines, anchor, name)
    area = ImageOps.expand(gray.crop(frame), border=20, fill=255)
    if area.width * area.height > 3600000:
        return None
    pixels = _image_bytes(area)
    first = _read_job(doc, pixels, "6")
    if first:
        if not _consistent(original, first, page):
            return None
        second = _read_job(doc, pixels, "11")
        if second:
            if second != first:
                return None
            return ParsedField(value=[first], source="ocr-layout", confidence=0.55)
    size = round(area.width * 1.4), round(area.height * 1.4)
    if (size[0] + 20) * (size[1] + 20) > 3600000:
        return None
    enlarged = area.resize(size, Image.Resampling.LANCZOS)
    retry = _image_bytes(ImageOps.expand(enlarged, border=10, fill=255))
    candidate = _read_job(doc, retry, "6")
    if not candidate and not first:
        return None
    accepted = first or candidate
    if not accepted or not _consistent(original, accepted, page):
        return None
    confirmation = _read_job(doc, retry, "11")
    readings = [value for value in (first, candidate, confirmation) if value]
    if len(readings) < 2 or any(row != accepted for row in readings):
        return None
    return ParsedField(value=[accepted], source="ocr-layout", confidence=0.5)


def _history_word(value: str) -> bool:
    if not re.fullmatch(r"[ء-يپچژکگی]{4,6}", value):
        return False
    word = "سوابق"
    if len(value) == len(word):
        return sum(a != b for a, b in zip(value, word, strict=True)) <= 1
    short, long = sorted((value, word), key=len)
    return any(long[:n] + long[n + 1 :] == short for n in range(len(long)))


def _work_row(page: str, original: dict[str, str] | None) -> dict[str, str] | None:
    lines = [clean_fa(s) if len(s) < 400 else "" for s in page.splitlines()[:200] if s.strip()]
    found = []
    for heading, row in pairwise(lines):
        words = heading.strip(":").split(maxsplit=1)
        if len(words) != 2 or compact_key(words[1]) not in {"کاری", "شغلی", "حرفهای"}:
            continue
        prefix = words[0]
        similar = _history_word(prefix)
        if not similar and not (original and re.fullmatch(r"[A-Za-z]{3,9} حرفه[‌ ]?ای", heading)):
            continue
        if len(_YEAR.findall(normalize_fa(row))) != 2:
            continue
        jobs = _jobs([row], scan=True, in_history=True)
        if len(jobs) == 1 and (not original or jobs[0] == original):
            found.extend(jobs)
    return found[0] if len(found) == 1 else None


def _dated_history(page: str) -> str | None:
    section: list[str] = []
    active = False
    for line in page.splitlines()[:200]:
        if not line.strip():
            continue
        text = clean_fa(line) if len(line) < 400 else ""
        heading = _heading(text)
        if heading in _HISTORY_KEYS:
            if active:
                return None
            active = True
        elif active:
            if not text or heading in _OTHER_KEYS or len(section) == 4:
                break
            section.append(text)
    body = "\n".join(section)
    return body if len(_YEAR.findall(normalize_fa(body))) == 2 else None


def _adjacent_job(page: str, *, damaged: bool) -> tuple[str, dict[str, str]] | None:
    if len(_YEAR.findall(normalize_fa(page))) != 2:
        return None
    lines = [clean_fa(x) if len(x) < 400 else "" for x in page.splitlines()[:200] if x.strip()]
    for heading, row in pairwise(lines):
        if len(_YEAR.findall(normalize_fa(row))) != 2:
            continue
        words = heading.rstrip(":").split()
        if len(words) != 2 or words[1] not in {"کاری", "شغلی"}:
            return None
        if damaged:
            prefix = words[0]
            alternatives = ("تجربه", "سابقه") if words[1] == "کاری" else ("تجربیات",)
            if not re.fullmatch("[a-zA-Z]{2,5}", prefix) and not any(
                len(prefix) == len(word)
                and sum(x != y for x, y in zip(prefix, word, strict=True)) == 1
                for word in alternatives
            ):
                return None
        elif _heading(heading) not in _HISTORY_KEYS:
            return None
        jobs = _jobs([row], scan=True, in_history=True)
        if len(jobs) != 1:
            return None
        if any(
            len(compact_key(jobs[0][k])) < 3 or _mixed(jobs[0][k]) for k in ("title", "company")
        ):
            return None
        return " ".join(words), jobs[0]
    return None


def _work_pixels(gray: Image.Image) -> bytes | None:
    ink = ImageOps.invert(gray).point(lambda value: 255 if value > 125 else 0)
    frame = ink.getbbox()
    if not frame:
        return None
    left, top, right, bottom = frame
    if (right - left + 40) * (bottom - top + 40) > 3600000:
        return None
    return _image_bytes(ImageOps.expand(gray.crop(frame), border=20, fill=255))


type _YearRow = tuple[tuple[str, str, str, str], tuple[str, str]]


def _labelled_work(lines: list[str], layout: str) -> tuple[str, str, str, str, int] | None:
    values: dict[str, str] = {}
    keys: list[str] = []
    consumed = 1 if layout else 3
    for line in lines[:3]:
        label, sep, text = line.partition(":")
        name = label.strip().casefold()
        if not sep or ":" in text:
            return None
        if name in _ROLES:
            part = "title"
        elif name in _COMPANIES:
            part = "company"
        elif name in _PERIODS:
            part = "period"
            if not layout and not text.strip() and len(keys) == 2 and len(lines) == 4:
                text = lines[3]
                consumed = 4
        else:
            return None
        if part in values or not text.strip():
            return None
        values[part] = text.strip()
        keys.append(name)
    if len(values) != 3:
        return None
    shape = f"{consumed}:{layout}:" + "|".join(keys)
    return values["title"], values["company"], values["period"], shape, consumed


def _work_columns(lines: list[str]) -> tuple[str, str, str, str, int] | None:
    row = lines[0]
    if row.count(":") == 3:
        separators = re.findall(r"[|•؛]", row)
        if len(separators) != 2 or separators[0] != separators[1]:
            return None
        return _labelled_work(row.split(separators[0]), separators[0])
    if ":" in row:
        return _labelled_work(lines, "")
    if row.count(" در ") == 1 and row.count(" از ") == 1:
        title, _, remainder = row.partition(" در ")
        company, sep, period = remainder.partition(" از ")
        return (title, company, period, "sentence", 1) if sep else None
    separators = list(_COLUMNS.finditer(row))
    if len(separators) not in (2, 3):
        if parts := dotted_columns(row):
            return (*parts, "dates-first:dots", 1)
        return None
    first = row[:1].isdecimal()
    left, right = separators[-2:] if first else separators[:2]
    if left[0] != right[0]:
        return None
    head = row[: left.start()].strip()
    company = row[left.end() : right.start()].strip()
    tail = row[right.end() :].strip()
    if first:
        return tail, company, head, "dates-first:" + left[0], 1
    return head, company, tail, "dates-last:" + left[0], 1


def _year_row(page: str, *, partial: bool) -> _YearRow | None:
    if len(page) > 20000:
        return None
    lines = [clean_fa(x) if len(x) < 400 else "" for x in page.splitlines() if x.strip()]
    headings = [i for i, line in enumerate(lines) if _heading(line) in _HISTORY_KEYS]
    if len(lines) > 200 or len(headings) != 1 or headings[0] + 1 >= len(lines):
        return None
    index = headings[0]
    columns = _work_columns([_scan_work_line(line) for line in lines[index + 1 : index + 5]])
    if not columns:
        return None
    title, company, period, layout, length = columns
    if layout == "dates-first:dots" and not partial:
        return None
    labels = _ROLES | _COMPANIES | _PERIODS
    for line in lines[index + length + 1 :]:
        if _heading(line) in _OTHER_KEYS:
            break
        if (
            not line
            or _COLUMNS.search(line)
            or _labeled(line, labels)
            or (" در " in line and " از " in line)
        ):
            return None
    if any(
        len(compact_key(name)) < 3
        or len(name) > 120
        or name.casefold() in labels
        or not all(c.isalpha() or c in " ‌-" for c in name)
        or _mixed(name)
        for name in (title, company)
    ):
        return None
    if compact_key(title) == compact_key(company):
        return None
    match = re.fullmatch(
        r"(?:از *|from +)?(?:سال *)?([0-9]{1,5}) *(?:تا|لغایت|to|[-‐‑–—−]) *"
        r"(?:سال *)?([0-9]{1,5})",
        normalize_fa(period),
        re.I,
    )
    if not match:
        return None
    years = (match[1], match[2])
    expected = 1 if partial else 2
    if len(_YEAR.findall(normalize_fa(page))) != expected:
        return None
    if sum(len(y) == 4 for y in years) != expected:
        return None
    if any(len(y) == 4 and not _YEAR.fullmatch(y) for y in years):
        return None
    return (_heading(lines[index]), title, company, layout), years


def _same_year(observed: str, confirmed: str) -> bool:
    if len(observed) == 4:
        return observed == confirmed
    if len(observed) < 3:
        return bool(observed) and (confirmed.startswith(observed) or confirmed.endswith(observed))
    short, long = sorted((observed, confirmed), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _confirm_period(gray: Image.Image, evidence: _YearRow) -> ParsedField | None:
    bullets = evidence[0][3] == "dates-first:dots"
    if bullets:
        gray = align_text(gray)
    pixels = _work_pixels(gray)
    if not pixels:
        return None
    page = _read(pixels, "6")
    first = _year_row(page, partial=False)
    _, title, company, layout = evidence[0]
    if first:
        if first[0] != evidence[0]:
            return None
        if not all(_same_year(a, b) for a, b in zip(evidence[1], first[1], strict=True)):
            return None
        interval = _period(" تا ".join(first[1]))
        if not interval or _year_row(_read(pixels, "11"), partial=False) != first:
            return None
    elif (
        layout.startswith("dates-first:")
        and re.search("[آ-ی]", title)
        and re.search("[آ-ی]", company)
        and _year_row(page, partial=True) == evidence
    ):
        interval = right_edge_period(gray, page, read_png, bullets=bullets)
        if not interval or not all(
            _same_year(a, b) for a, b in zip(evidence[1], interval, strict=True)
        ):
            return None
    else:
        return None
    item = {"title": title, "company": company, "from": interval[0], "to": interval[1]}
    return ParsedField(value=[item], source="ocr-layout", confidence=0.45)


def _confirm_heading(gray: Image.Image, evidence: tuple[str, dict[str, str]]) -> ParsedField | None:
    pixels = _work_pixels(gray)
    if not pixels:
        return None
    first = _adjacent_job(_read(pixels, "6"), damaged=False)
    if not first or first[1] != evidence[1] or first[0].split()[1] != evidence[0].split()[1]:
        return None
    if _adjacent_job(_read(pixels, "11"), damaged=False) != first:
        return None
    return ParsedField(value=[first[1]], source="ocr-layout", confidence=0.5)


def image_resume(doc: ParsedDocument, raw: bytes) -> ParsedDocument:
    scan = ScanPage(raw)
    doc = image_contacts(doc, scan)
    if (
        doc.method != "ocr"
        or doc.status != "parsed"
        or len(doc.pages) != 1
        or "experience" in doc.fields
        or len(raw) > 10 * 1024 * 1024
        or not Path("/usr/bin/tesseract").is_file()
    ):
        return doc
    page = doc.pages[0][:20000]
    marked = bool(re.search(r"سوابق|سابقه کاری|مدت اشتغال|کارفرما", clean_fa(page)))
    known = resume_fields(doc)
    original = _one_job(known.get("experience"))
    evidence = _work_row(page, original)
    section = None if marked or original else _dated_history(page)
    damaged = None
    missing = "experience" not in known
    year_count = len(_YEAR.findall(normalize_fa(page)))
    partial = _year_row(doc.pages[0], partial=True) if missing and year_count == 1 else None
    if (
        partial
        and (applicant := known.get("name"))
        and isinstance(applicant.value, str)
        and any(compact_key(applicant.value) == compact_key(key) for key in partial[0][1:3])
    ):
        partial = None
    if not marked and not evidence and not section and not partial and missing:
        damaged = _adjacent_job(page, damaged=True)
    strip = None
    if missing and year_count == 2 and not (evidence or section or damaged):
        supplied = doc.fields.get("name")
        strip = locate_work_strip(
            doc.pages[0], supplied.value if supplied and isinstance(supplied.value, str) else None
        )
    block = None
    if missing and year_count <= 2 and not (partial or evidence or damaged or strip):
        block = locate_work_block(doc.pages[0], allow_damaged=True)
        if block and year_count == 2:
            lines = [clean_fa(s) for s in page.splitlines() if s.strip()]
            if _missing_work_value(lines):
                block = None
    try_job = (
        any(_mixed(original[key]) for key in ("title", "company"))
        if original
        else missing and (year_count == 2 or partial is not None)
    )
    first = next((clean_fa(x) for x in page[:600].splitlines() if x.strip()), "")
    damaged_period = year_count < 2 and missing
    labeled_only = not _contact_section(doc) and (
        damaged_period
        or not (marked or ("experience" in known and _header_context(first, known["experience"])))
    )
    try_name = (
        "name" not in known
        and bool(known.keys() & {"phone", "email"})
        and (
            not labeled_only
            or _name_prompt(page)
            or _latin_identity(doc)
            or (
                damaged_period
                and (
                    (year_count == 1 and marked)
                    or _labeled_header_context(doc.pages[0], has_entry=False, damaged_period=True)
                )
            )
            or (
                year_count == 2
                and _labeled_header_context(doc.pages[0], has_entry=bool(original or strip))
            )
            or _contact_header(doc)
        )
    )
    check_employer = bool(
        original and needs_employer_check(original) and can_confirm_job(doc.pages[0])
    )
    check_print = missing and not partial and can_confirm_job(doc.pages[0])
    if not (
        try_name
        or check_print
        or check_employer
        or block
        or (try_job and (marked or evidence or section or partial or damaged or strip))
    ):
        return doc
    fields = dict(doc.fields)
    try:
        gray = scan.gray
        if gray is None:
            return doc
        if partial:
            if job := _confirm_period(gray, partial):
                fields["experience"] = job
        elif damaged:
            if job := _confirm_heading(gray, damaged):
                fields["experience"] = job
        elif strip:
            if job := read_work_strip(gray, strip, _read):
                fields["experience"] = job
        elif block:
            person = known.get("name")
            candidate = person.value if person and isinstance(person.value, str) else ""
            if job := read_work_block(gray, block, candidate, _read):
                fields["experience"] = job
        elif (
            try_job
            and (marked or evidence or section or partial or damaged or strip)
            and (job := _history(gray, doc, original, page))
            and (
                marked
                or (original and evidence == original)
                or job.value == [evidence]
                or (section and (row := _one_job(job)) and _section_confirms(section, page, row))
            )
        ):
            fields["experience"] = job
        if check_employer and original and "experience" not in fields:
            person = known.get("name")
            candidate = person.value if person and isinstance(person.value, str) else ""
            if job := recheck_employer(gray, doc.pages[0], candidate, original):
                fields["experience"] = job
        if check_print and "experience" not in fields:
            person = known.get("name")
            candidate = person.value if person and isinstance(person.value, str) else ""
            if job := confirm_printed_job(gray, doc.pages[0], candidate, _read):
                fields["experience"] = job
        if try_name and (
            name := _header_name(
                gray, doc.model_copy(update={"fields": fields}), require_label=labeled_only
            )
        ):
            fields["name"] = ParsedField(value=name, source="ocr-header", confidence=0.5)
    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ):
        if fields == doc.fields:
            return doc
    return doc.model_copy(update={"fields": fields})
