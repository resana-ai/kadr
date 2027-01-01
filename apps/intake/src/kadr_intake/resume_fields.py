import re

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import clean_fa, compact_key, normalize_fa, normalize_phone, to_ascii_digits

_NAME_LABELS = {"نام", "نام کامل", "نام و نام خانوادگی", "نام و نام‌خانوادگی", "full name", "name"}
_NOT_NAMES = set(
    [
        "رزومه",
        "کارآموز",
        "سوابق",
        "سابقه",
        "شغلی",
        "تجربه",
        "درباره",
        "خلاصه",
        "شخصی",
        "اطلاعات",
        "مهارت",
        "مهندسی",
        "مهندس",
        "مدیر",
        "کارشناس",
        "مدرس",
        "حسابدار",
        "برنامه\u200cنویس",
        "برنامه",
        "نویس",
        "طراح",
        "استخدام",
        "فروش",
        "پشتیبان",
        "مترجم",
        "شرکت",
        "تماس",
        "تحصیلات",
        "نام",
        "عنوان",
        "صفحه",
    ]
)
_ROLES = {
    "سمت",
    "عنوان شغلی",
    "عنوان شغل",
    "عنوان سمت",
    "سمت شغلی",
    "نقش",
    "position",
    "role",
    "job title",
    "job role",
    "position title",
}
_COMPANIES = {
    "شرکت",
    "نام شرکت",
    "کارفرما",
    "نام کارفرما",
    "سازمان",
    "نام سازمان",
    "محل کار",
    "محل خدمت",
    "employer",
    "company",
    "company name",
    "employer name",
}
_PERIODS = {
    "بازه",
    "بازه زمانی",
    "زمان",
    "تاریخ",
    "تاریخ شروع و پایان",
    "period",
    "dates",
    "employment dates",
    "employment period",
    "dates of employment",
    "period of employment",
    "years of employment",
} | {
    f"{unit} {activity}"
    for unit in ("بازه", "زمان", "مدت", "دوره", "سال‌های", "تاریخ")
    for activity in ("همکاری", "اشتغال", "فعالیت", "کار", "خدمت")
}
_HISTORY = {
    "سوابق شغلی",
    "سوابق کاری",
    "سوابق کار",
    "سابقه کار",
    "سابقه کاری",
    "سابقه شغلی",
    "سوابق حرفه‌ای",
    "پیشینه کاری",
    "پیشینه شغلی",
    "مسیر شغلی",
    "مسیر حرفه‌ای",
    "تجربه کاری",
    "تجربه شغلی",
    "تجربیات کاری",
    "تجربیات شغلی",
    "تجربه‌های کاری",
    "employment history",
    "work history",
    "career history",
    "professional experience",
    "work experience",
    "experience",
}
_OTHER = {
    "تحصیلات",
    "پیشینه تحصیلی",
    "سوابق تحصیلی",
    "تحصیلات دانشگاهی",
    "مهارت‌ها",
    "مهارت‌های فنی",
    "توانمندی‌ها",
    "آموزش",
    "دوره‌های آموزشی",
    "پروژه‌ها",
    "education",
    "skills",
    "technical skills",
    "projects",
    "academic background",
    "training",
    "certifications",
}


def _heading(value: str) -> str:
    return value.rstrip(":").casefold().replace("\u200c", "").replace(" ", "")


_PERSONAL_KEYS = {
    _heading(x)
    for x in _NAME_LABELS
    | {
        "اطلاعات تماس",
        "راه‌های ارتباطی",
        "تماس با من",
        "مشخصات فردی",
        "اطلاعات فردی",
        "درباره من",
        "مشخصات شخصی",
        "مشخصات تماس",
        "اطلاعات شخصی",
    }
}
_HISTORY_KEYS = {_heading(h) for h in _HISTORY}
_OTHER_KEYS = {_heading(h) for h in _OTHER}
_YEAR_RANGE = re.compile(
    r"(?:از\s*|from\s+)?(?:سال\s*)?([0-9]{4})\s*"
    r"(?:تا|لغایت|to|[-‐‑–—−])\s*(?:(?:سال\s*)?([0-9]{4})|(اکنون|کنون|present))",
    re.I,
)
_COLUMNS = re.compile(r"[|—•]|(?<= )[-–](?= )")


def _labeled(line: str, labels: set[str]) -> str:
    left, sep, right = line.partition(":")
    if sep and left.strip().casefold() in labels:
        return right.strip()
    if sep and right.strip().casefold() in labels:
        return left.strip()
    return ""


def _name(lines: list[str], *, has_contact: bool) -> str | None:
    def plausible(value: str, *, latin: bool = False) -> bool:
        if _heading(value) in _PERSONAL_KEYS | _HISTORY_KEYS | _OTHER_KEYS | {"مدارکتحصیلی"}:
            return False
        parts = value.split()
        if not 2 <= len(parts) <= 5 or len(value) > 100 or _NOT_NAMES.intersection(parts):
            return False
        return all(
            len(word) > 1
            and all(
                c == "\u200c"
                or (c.isalpha() and ("\u0621" <= c <= "\u06ff" or (latin and c.isascii())))
                for c in word
            )
            for word in parts
        )

    labeled = {name for line in lines[:10] if (name := _labeled(line, _NAME_LABELS))}
    if labeled:
        value = sorted(labeled)[0]
        return value if len(labeled) == 1 and plausible(value, latin=True) else None
    if has_contact and lines and plausible(lines[0]):
        return lines[0]
    return None


def _period(value: str) -> tuple[str, str] | None:
    match = _YEAR_RANGE.fullmatch(to_ascii_digits(value))
    if not match:
        return None
    a, b, ongoing = match.groups()

    def era(year: str) -> int:
        if 1300 <= int(year) <= 1499:
            return 1
        if 1900 <= int(year) <= 2099:
            return 2
        return 0

    if ongoing:
        return (a, "اکنون" if ongoing == "کنون" else ongoing) if era(a) else None
    if (not era(a) or not era(b)) and re.search("[۰-۹٠-٩]", value):
        a, b = a[::-1], b[::-1]
    if not era(a) or era(a) != era(b) or abs(int(b) - int(a)) > 75:
        return None
    return min(a, b), max(a, b)


_LABELS = _ROLES | _COMPANIES | _PERIODS
_WORK_LABELS = {_heading(normalize_fa(label)): label for label in _LABELS}
_LABEL_START = re.compile(
    r"(?<![^\s|•؛])(?:"
    + "|".join(re.escape(s) for s in sorted(_LABELS, key=len, reverse=True))
    + r")\s*:",
    re.I,
)


def _work_label_line(line: str) -> str:
    if ":" not in line and "：" not in line:
        return line
    line = line.replace("：", ":")
    if line.count(":") != 1:
        return line
    left, _, right = line.partition(":")
    label = _WORK_LABELS.get(_heading(normalize_fa(left)))
    if label:
        return f"{label}:{right}"
    label = _WORK_LABELS.get(_heading(normalize_fa(right)))
    return f"{left}:{label}" if label else line


def _labeled_column(value: str) -> bool:
    key, _, content = value.partition(":")
    if not key.strip() or not content.strip() or ":" in content:
        return False
    return (key.strip().casefold() in _LABELS) != (content.strip().casefold() in _LABELS)


def _dash_work_columns(line: str) -> list[str]:
    dates = _YEAR_RANGE.search(to_ascii_digits(line))
    if not dates or ";" in line:
        return []
    cuts = [
        mark.start()
        for mark in re.finditer("[–—]", line)
        if not dates.start() <= mark.start() < dates.end()
    ]
    if len(cuts) != 2 or line[cuts[0]] != line[cuts[1]]:
        return []
    first, second = cuts
    columns = [line[:first].strip(), line[first + 1 : second].strip(), line[second + 1 :].strip()]
    if not all(_labeled_column(value) for value in columns):
        return []
    if not any(_period(_labeled(value, _PERIODS)) for value in columns):
        return []
    return columns


def _distinct_work_labels(first: str, second: str) -> bool:
    roles = [_labeled(s, _ROLES) for s in (first, second)]
    employers = [_labeled(s, _COMPANIES) for s in (first, second)]
    if not ((roles[0] and employers[1]) or (employers[0] and roles[1])):
        return False
    title, company = roles[0] or roles[1], employers[0] or employers[1]
    return compact_key(title) != compact_key(company) and all(
        len(compact_key(v)) >= 3
        and len(v) <= 120
        and _heading(v) not in _HISTORY_KEYS | _OTHER_KEYS
        and all(c in " ‌-" or ("\u0621" <= c <= "\u06ff" and c.isalpha()) for c in v)
        for v in (title, company)
    )


def _continued_period(columns: list[str], last: str) -> str | None:
    if len(last) != 4 or not _distinct_work_labels(columns[1], columns[2]):
        return None
    span = _labeled(columns[0], _PERIODS)
    displaced = re.fullmatch(r"تا([0-9]{4})", span)
    if displaced:
        label = columns[0].partition(":")[2].strip()
        if label not in _PERIODS or label.isascii() or not re.fullmatch("[0-9]{4}", last):
            return None
        for column in columns[1:]:
            key = column.partition(":")[0].strip()
            if key not in _ROLES | _COMPANIES or key.isascii():
                return None
        dates = f"{displaced[1]} تا {last}"
        if displaced[1] >= last or _period(dates) != (displaced[1], last):
            return None
        return f"{label}: {dates}"
    first, sep, tail = span.partition(" تا")
    if not sep or tail or not re.fullmatch(r"(?:[۰-۹]{8}|[٠-٩]{8})", first + last):
        return None
    start, end = (to_ascii_digits(value) for value in (first, last))
    if any(1300 <= int(v) <= 1499 or 1900 <= int(v) <= 2099 for v in (start, end)):
        return None
    if not (start[::-1] < end[::-1] and _period(f"{span} {last}")):
        return None
    return f"{columns[0]} {last}"


def _displaced_work_label(line: str, first: str, second: str) -> str | None:
    dash = re.fullmatch(r"([۰-۹٠-٩]{4}) [-‐‑–—−] ([^:]{1,40}): ([۰-۹٠-٩]{4})", line)
    if dash:
        left, label, right = dash.groups()
        if not re.fullmatch(r"(?:[۰-۹]{8}|[٠-٩]{8})", left + right):
            return None
        a, b = to_ascii_digits(left), to_ascii_digits(right)
        if _period(f"{a} تا {b}"):
            return None
        span = f"{a[::-1]} تا {b[::-1]}"
    else:
        wrapped = re.fullmatch(r"([0-9]{4}) تا *([0-9]{4}) ([^:]{1,40}): از", line)
        if not wrapped:
            return None
        a, b, label = wrapped.groups()
        span = f"{a} تا {b}"
    key = _WORK_LABELS.get(_heading(normalize_fa(label)), "")
    if key not in _PERIODS or key.isascii() or not _distinct_work_labels(first, second):
        return None
    dates = _period(span)
    if not dates or dates[0] == dates[1]:
        return None
    return f"{key}: {dates[0]} تا {dates[1]}"


def _scan_work_line(line: str) -> str:
    cleaned = re.sub(r"[\u061c\u202a-\u202e\u2066-\u2069]", "", line).strip()
    separated = re.sub("[؛∶﹕]", ":", cleaned)
    if separated.count(":") == 1:
        labeled = _work_label_line(separated)
        if _labeled_column(labeled):
            return labeled
    span = _YEAR_RANGE.search(to_ascii_digits(cleaned))
    if not span or ":" in cleaned:
        return line
    before, after = cleaned[: span.start()], cleaned[span.end() :]
    if bool(before) == bool(after):
        return line
    label = _WORK_LABELS.get(_heading(normalize_fa(before or after)))
    value = cleaned[span.start() : span.end()]
    if label in _PERIODS and _period(value):
        return f"{label}: {value}"
    return line


def _work_lines(lines: list[str], *, text_layer: bool = False, scan: bool = False) -> list[str]:
    result: list[str] = []
    history = False
    split_label = False
    for i, line in enumerate(lines):
        line = _work_label_line(line)
        if text_layer and line.count("|") == 1:
            previous_cell, _, next_cell = line.partition(" | ")
            if (
                _heading(next_cell) in _HISTORY_KEYS | _OTHER_KEYS
                and _heading(previous_cell) not in _HISTORY_KEYS | _OTHER_KEYS
                and ":" not in previous_cell
            ):
                result.append(previous_cell)
                line = next_cell
        heading = _heading(line)
        if heading in _HISTORY_KEYS or heading in _OTHER_KEYS:
            history = heading in _HISTORY_KEYS
            split_label = False
        if not history:
            result.append(line)
            continue
        if scan:
            line = _scan_work_line(line)
        if text_layer and len(result) >= 2 and line[:1].isdecimal():
            line = _displaced_work_label(line, result[-2], result[-1]) or line
        if (
            split_label
            and 0 < len(line) <= 120
            and ":" not in line
            and "@" not in line
            and (_period(line) or not _COLUMNS.search(line))
        ):
            result[-1] += " " + line
            split_label = False
            continue
        if line.startswith(":") and line[1:].strip().casefold() in _PERIODS:
            line = line[1:].strip() + ":"
        if _period(line) and len(result) >= 2:
            first, second = result[-2:]
            if (_labeled(first, _ROLES) and _labeled(second, _COMPANIES)) or (
                _labeled(first, _COMPANIES) and _labeled(second, _ROLES)
            ):
                line = f"period: {line}"
        if line.count(":") == 3:
            columns = [_work_label_line(value.strip()) for value in re.split(r"[|•؛]", line)]
            if len(columns) == 1 and (dashed := _dash_work_columns(line)):
                result.extend(["", *dashed, ""])
                split_label = False
                continue
            if len(columns) == 3 and all(_labeled_column(value) for value in columns):
                if (
                    text_layer
                    and i > 0
                    and _heading(lines[i - 1]) in _HISTORY_KEYS
                    and i + 1 < len(lines)
                    and (i + 2 == len(lines) or _heading(lines[i + 2]) in _OTHER_KEYS)
                    and len(set(re.findall(r"[|•؛]", line))) == 1
                    and (period := _continued_period(columns, lines[i + 1]))
                ):
                    columns[0] = period
                result.extend(columns)
                split_label = False
                continue
        labels = list(_LABEL_START.finditer(line))
        if 2 <= len(labels) <= 3 and not labels[0].start() and len(labels) == line.count(":"):
            start = 0
            for match in labels[1:]:
                result.append(line[start : match.start()].rstrip(" |•؛"))
                start = match.start()
            result.append(line[start:])
        else:
            result.append(line)
        split_label = result[-1].endswith(":") and result[-1][:-1].strip().casefold() in _LABELS
    return result


def _work_labels(lines: list[str]) -> dict[int, tuple[str, str, str]]:
    result = {}
    labels = (_ROLES, _COMPANIES, _PERIODS)
    block: list[tuple[int, str]] = []
    history = False
    other = False
    for index, line in enumerate([*lines, ""]):
        fields = [(i, text) for i, names in enumerate(labels) if (text := _labeled(line, names))]
        if len(fields) == 1:
            block.append(fields[0])
            continue
        if block and len(block) % 3 == 0 and not other:
            order = [kind for kind, _ in block[:3]]
            if (
                (history or order == [0, 1, 2])
                and sorted(order) == [0, 1, 2]
                and all(kind == order[i % 3] for i, (kind, _) in enumerate(block))
            ):
                for start in range(0, len(block), 3):
                    values = dict(block[start : start + 3])
                    result[index - len(block) + start] = values[0], values[1], values[2]
        block.clear()
        key = _heading(line)
        if key in _HISTORY_KEYS:
            history, other = True, False
        elif key in _OTHER_KEYS:
            history, other = False, True
    return result


def _displaced_period(value: str) -> str:
    if not re.fullmatch(r"(?:[۰-۹]{4} [۰-۹]{4}|[٠-٩]{4} [٠-٩]{4}) تا", value):
        return value
    end, raw, _ = to_ascii_digits(value).split()
    start = raw[::-1]
    if 1300 <= int(raw) <= 1499 or 1900 <= int(raw) <= 2099:
        return value
    if not 1300 <= int(start) <= int(end) <= 1499:
        return value
    return f"{start} تا {end}"


def _wrapped_period(line: str) -> tuple[str, str, str] | None:
    if not line or line[0] not in {"•", "|", "—"} or line.count(line[0]) != 2:
        return None
    employer, tail = (column.strip() for column in line[1:].split(line[0]))
    match = re.fullmatch(r"(.{3,120})([0-9]{4}) *تا *([0-9]{4})", to_ascii_digits(tail))
    if not match:
        return None
    title, last, first = match.groups()
    if not title[-1].isalpha() or last <= first or compact_key(employer) == compact_key(title):
        return None
    for part in (title, employer):
        if len(part) > 120 or len(compact_key(part)) < 3 or part in _LABELS:
            return None
        if _heading(part) in _HISTORY_KEYS | _OTHER_KEYS or not all(
            c in " ‌-" or ("\u0621" <= c <= "\u06ff" and c.isalpha()) for c in part
        ):
            return None
    dates = f"{last} تا {first}"
    return (title, employer, dates) if _period(dates) else None


_QUALIFICATION_KEYS = {
    "training",
    "certifications",
    "academicbackground",
    "qualifications",
    "courses",
    "awards",
}
_WORK_SENTENCE = re.compile(
    r"([a-z][a-z .&'’-]{1,119}) at ([a-z][a-z0-9 .&'’-]{1,119}) "
    r"from ([0-9]{4}(?: to | *[-–—] *)(?:[0-9]{4}|present))\.?",
    re.I,
)
_NON_ROLE = re.compile(
    r"^(?:(?:i|we|studied|worked|graduated|trained|attended|interned|master of|"
    r"bachelor of|certificate in|bsc|msc|phd|diploma)(?: |$)|"
    r"(?:study|training|degree|course|courses|certificate|university|school|"
    r"experience|project|projects|student|title)$)",
    re.I,
)


def _sentence_job(line: str) -> tuple[str, str, str] | None:
    words = line.casefold()
    if words.count(" at ") != 1 or words.count(" from ") != 1:
        return None
    job = _WORK_SENTENCE.fullmatch(line)
    if not job:
        return None
    role, company, period = job.groups()
    if (
        min(len(compact_key(v)) for v in (role, company)) < 3
        or compact_key(role) == compact_key(company)
        or _NON_ROLE.search(role)
        or any(
            text.casefold() in _LABELS or _heading(text) in _HISTORY_KEYS | _OTHER_KEYS
            for text in (role, company)
        )
        or re.search(r"\b[0-9]{4}\b", company)
        or not (years := _period(period))
        or not years[0].startswith(("19", "20"))
        or not period.startswith(years[0])
    ):
        return None
    return role, company, period


def _jobs(
    lines: list[str], *, scan: bool = False, in_history: bool = False, text_layer: bool = False
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []

    def record(title: str, company: str, dates: str) -> None:
        years = _period(dates)
        if not years or not title or not company or max(len(title), len(company)) > 120:
            return
        if any("@" in x or ":" in x or not any(c.isalpha() for c in x) for x in (title, company)):
            return
        item = {"title": title, "company": company, "from": years[0], "to": years[1]}
        if item not in entries:
            entries.append(item)

    lines = _work_lines(lines, text_layer=text_layer, scan=scan)
    labeled = _work_labels(lines)
    sentence_section = False
    allow_header_match = True
    for i, line in enumerate(lines):
        if len(entries) >= 12:
            break
        key = _heading(line)
        if key in _HISTORY_KEYS:
            sentence_section = True
            in_history = True
        elif key in _OTHER_KEYS:
            in_history = False
            allow_header_match = False
            sentence_section = False
        elif line.endswith(":") or key in _QUALIFICATION_KEYS:
            sentence_section = False
        if i in labeled:
            record(*labeled[i])
        if (
            text_layer
            and i
            and _heading(lines[i - 1]) in _HISTORY_KEYS
            and (wrapped := _wrapped_period(line))
        ):
            record(*wrapped)
            continue
        parts = [p.strip() for p in _COLUMNS.split(line)]
        if len(parts) == 4:
            middle = list(_COLUMNS.finditer(line))[1]
            trailing = line[middle.end() :].strip()
            leading = line[: middle.start()].strip()
            if _period(trailing):
                parts = [parts[0], parts[1], trailing]
            elif _period(leading):
                parts = [leading, parts[2], parts[3]]
        work_row = in_history or (
            scan and i > 0 and re.fullmatch(r"[A-Za-z]{3,9} حرفه[‌ ]?ای", lines[i - 1]) is not None
        )
        header = lines[: min(i, 5)] if allow_header_match else []
        if len(parts) == 3 and (work_row or parts[0] in header or parts[2] in header):
            if _period(parts[0]):
                record(parts[2], parts[1], parts[0])
            else:
                dates = parts[2]
                if text_layer and in_history and line.count("|") == 2:
                    dates = _displaced_period(dates)
                record(parts[0], parts[1], dates)
        elif sentence_section and (sentence := _sentence_job(line)):
            record(*sentence)
        elif " در " in line and line.endswith(" از") and in_history:
            prefix = _YEAR_RANGE.match(to_ascii_digits(line))
            if prefix and line[prefix.end() :].startswith(" "):
                role, _, employer = line[prefix.end() : -3].strip().partition(" در ")
                record(role, employer, line[: prefix.end()])
        elif " در " in line and " از " in line:
            role, _, rest = line.partition(" در ")
            employer, _, span = rest.rpartition(" از ")
            if work_row or role in header:
                record(role, employer, span)
    return entries


_RTL_MOBILE = re.compile(
    r"(?<![\w@+])[۰٠][۹٩][۰-۹٠-٩]{2}[ \t-]?[۰-۹٠-٩]{3}[ \t-]?[۰-۹٠-٩]{2}[۹٩][۰٠](?![\w@+])"
)


def _ambiguous_direction(doc: ParsedDocument, phone: ParsedField) -> bool:
    if doc.method != "text" or phone.source not in {None, "pattern"}:
        return False
    selected = normalize_phone(str(phone.value))
    if not selected or not selected.startswith("+989") or not selected.endswith("90"):
        return False
    local = "0" + selected[3:]
    directions = {local, local[::-1]}
    return len(directions) == 2 and any(
        re.sub(r"[ \t-]", "", to_ascii_digits(match[0])) in directions
        for page in doc.pages
        for match in _RTL_MOBILE.finditer(page)
    )


def resume_fields(doc: ParsedDocument) -> dict[str, ParsedField]:
    fields = dict(doc.fields)
    if doc.status != "parsed" or not doc.pages:
        return fields
    pages = [
        [
            clean_fa(line) if len(line) < 400 else ""
            for line in page[:20000].splitlines()[:200]
            if line.strip()
        ]
        for page in doc.pages[:4]
    ]
    lines: list[str] = []
    jobs: list[dict[str, str]] = []
    for page_lines in pages:
        if doc.method == "ocr":
            page_lines = [
                re.sub(r"^نام و نام[ ‌]خانوادکی\s*:", "نام و نام خانوادگی:", s) for s in page_lines
            ]
            page_lines = [re.sub(r"^کارقرما\s*:", "کارفرما:", s) for s in page_lines]
            page_lines = [re.sub(r"^مدت اشتفال\s*:", "مدت اشتغال:", s) for s in page_lines]
        lines.extend(page_lines)
        for job in _jobs(page_lines, scan=doc.method == "ocr", text_layer=doc.method == "text"):
            if len(jobs) < 12 and job not in jobs:
                jobs.append(job)
    supplied = fields.get("experience")
    previous = supplied.value if supplied and isinstance(supplied.value, list) else []
    if (
        "name" not in fields
        and (name := _name(lines, has_contact=bool(fields.keys() & {"email", "phone"})))
        and all(
            compact_key(name) != compact_key(job[key])
            for job in [*jobs, *previous]
            if isinstance(job, dict)
            for key in ("title", "company")
            if isinstance(job.get(key), str)
        )
    ):
        fields["name"] = ParsedField(value=name, confidence=0.6)
    if "experience" not in fields and jobs:
        fields["experience"] = ParsedField(value=jobs, confidence=0.6)
    legacy = fields.get("phone")
    if legacy and _ambiguous_direction(doc, legacy):
        fields["phone"] = legacy.model_copy(update={"confidence": min(legacy.confidence, 0.6)})
        return fields
    if legacy and legacy.source == "pattern":
        trailing = [
            digits[:-1]
            for line in lines[:16]
            if re.fullmatch(r"989[0-9]{9}\+", digits := to_ascii_digits(line))
        ]
        if len(trailing) == 1 and legacy.value == normalize_phone(trailing[0][:10]):
            fields["phone"] = ParsedField(value="+" + trailing[0], confidence=0.6)
    reversed_labels = any(
        ":" in line
        and normalize_fa(line.rsplit(":", 1)[-1]).strip()
        in _NAME_LABELS | {"شهر", "استان", "تلفن همراه"}
        for line in lines[:12]
    )
    if reversed_labels:
        mobiles = [
            to_ascii_digits(line) for line in lines[:16] if re.fullmatch("[۰-۹٠-٩]{11}", line)
        ]
        if len(mobiles) == 1 and mobiles[0].endswith("90") and not mobiles[0].startswith("09"):
            digits = mobiles[0]
            phone = fields.get("phone")
            if not phone or (
                phone.source == "pattern"
                and str(phone.value) in {normalize_phone(digits), normalize_phone(digits[-10:])}
            ):
                fields["phone"] = ParsedField(value=normalize_phone(digits[::-1]), confidence=0.6)
    return fields
