import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from PIL import Image

from kadr_common.platform import ParsedField
from kadr_common.text import compact_key, normalize_fa
from kadr_intake.ocr import read_cells
from kadr_intake.printed_rows import (
    Reader,
    above_period,
    cell_views,
    context_crops,
    lettering,
    read_rows,
    split_rtl,
)
from kadr_intake.printed_years import Band, Interval, printed_period
from kadr_intake.resume_fields import (
    _COMPANIES,
    _HISTORY,
    _HISTORY_KEYS,
    _OTHER_KEYS,
    _PERIODS,
    _PERSONAL_KEYS,
    _ROLES,
    _heading,
    _labeled,
    _period,
    _scan_work_line,
)
from kadr_intake.work_block import _YEAR, _contact, _lines

_FIELDS = {"title": _ROLES, "company": _COMPANIES}
_LABELS = _ROLES | _COMPANIES | _PERIODS
_EXCLUDED = _HISTORY_KEYS | _PERSONAL_KEYS | _OTHER_KEYS | {_heading(x) for x in _LABELS}


def _work_column(line: str) -> str:
    text = re.sub("[؛∶﹕：]", ":", line)
    if len(text) > 200 or _YEAR.search(normalize_fa(text)):
        return line
    cells = text.count(":") == 2 and ("@" in text or sum(c.isdecimal() for c in text) >= 10)
    if not cells and len(text) > 60:
        return line
    choices = set()
    for gap in re.finditer(r" *[|•] *| +", text):
        left, right = text[: gap.start()], text[gap.end() :]
        for job, sidebar in ((left, right), (right, left)):
            if _heading(job) in _HISTORY_KEYS and _heading(sidebar) in _PERSONAL_KEYS:
                choices.add(job)
                continue
            if not cells or job.count(":") != 1:
                continue
            a, _, b = sidebar.partition(":")
            if not a.strip() or not b.strip():
                continue
            if not (_contact(sidebar) or _contact(f"{b}:{a}")):
                continue
            candidate = _scan_work_line(job)
            if _word(_labeled(candidate, _ROLES | _COMPANIES)):
                choices.add(candidate)
    return next(iter(choices)) if len(choices) == 1 else line


def _scope(page: str) -> list[str]:
    lines = _lines(page)
    if len(lines) < 3 or len(_YEAR.findall(normalize_fa(page))) > 2:
        return []
    lines = [_work_column(line) for line in lines]
    headings = [i for i, line in enumerate(lines) if _heading(line) in _HISTORY_KEYS]
    if len(headings) > 1:
        return []
    positions = []
    for labels in (_ROLES, _COMPANIES, _PERIODS):
        hits = [i for i, line in enumerate(lines) if _labeled(line, labels)]
        if len(hits) > 1:
            return []
        positions.extend(hits)
    if not positions:
        if not headings:
            return []
        rows = lines[headings[0] + 1 : headings[0] + 7]
        labeled = 0
        for row in rows:
            if _heading(row) in _OTHER_KEYS:
                break
            labeled += int(row.count(":") == 1)
        return lines if labeled >= 2 else []
    if not headings and len(positions) < 2:
        index = positions[0]
        area = lines[max(0, index - 2) : index + 3]
        if sum(line.count(":") == 1 for line in area) < 3:
            return []
        if any(_heading(s) in _OTHER_KEYS for s in area):
            return []
        if not any(
            7 <= sum(c.isdecimal() for c in row) <= 8 and row.count(":") == 1 for row in area
        ):
            return []
    first, last = min(positions), max(positions)
    start = headings[0] if headings else max(0, first - 1)
    if first < start or last - start > 6:
        return []
    if any(_heading(line) in _OTHER_KEYS for line in lines[start : last + 1]):
        return []
    if any(lines[i].count(":") != 1 for i in positions):
        return []
    return lines


def can_confirm_job(page: str) -> bool:
    return bool(_scope(page))


def _consistent(lines: list[str], dates: Interval) -> bool:
    years = _YEAR.findall(normalize_fa("\n".join(lines)))
    if len(years) != len(set(years)) or set(years).difference(dates):
        return False
    for line in lines:
        value = _labeled(line, _PERIODS)
        if (known := _period(value or line)) and known != dates:
            return False
    return True


def _damaged_period(lines: list[str], dates: Interval) -> bool:
    observed = []
    for line in lines:
        value = _labeled(line, _PERIODS)
        if _period(value or line):
            return False
        if value:
            observed.append(normalize_fa(value))
        elif _YEAR.search(normalize_fa(line)):
            return False
    if len(observed) != 1:
        return False
    text = observed[0]
    if len(text) > 32 or re.search("کنون|حال|جاری|present|current|now", text, re.I):
        return False
    digits = "".join(re.findall("[0-9]", text))
    if len(digits) not in {7, 8, 9} or "امروز" in text:
        return False
    for expected in (dates[0] + dates[1], dates[1] + dates[0]):
        if len(digits) == 9:
            if any(digits[:i] + digits[i + 1 :] == expected for i in range(9)):
                return True
            continue
        for drop in range(8) if len(digits) == 7 else range(1):
            candidate = expected if len(digits) == 8 else expected[:drop] + expected[drop + 1 :]
            if sum(a != b for a, b in zip(digits, candidate, strict=True)) <= 1:
                return True
        if len(digits) == 8:
            for first, second in ((0, 4), (4, 0)):
                if digits[first : first + 4] != expected[first : first + 4]:
                    continue
                other = digits[second : second + 4]
                if _YEAR.fullmatch(other):
                    continue
                if (
                    sum(a != b for a, b in zip(other, expected[second : second + 4], strict=True))
                    <= 2
                ):
                    return True
    return False


def _printed_history(rows: list[Image.Image]) -> bool:
    if len(rows) != 3:
        return False
    return any(
        fit < 0.31
        for label in sorted(_HISTORY)
        if not label.isascii() and (fit := lettering(rows[0], label, label=True)) is not None
    )


def _printed_anchor(
    gray: Image.Image, band: Band, rows: list[Image.Image], dates: Interval
) -> bool:
    views = context_crops(gray, band, rows)
    if not views:
        return False
    cells = read_cells(views)
    if len(cells) != len(views):
        return False
    anchored = False
    for i, raw in enumerate(cells):
        lines = _lines(raw)
        if len(lines) != 1:
            continue
        line = lines[0]
        if _heading(line) in _OTHER_KEYS:
            return False
        if i >= 4:
            anchored |= _heading(line) in _HISTORY_KEYS
            continue
        value = _labeled(line, _PERIODS)
        other = _period(value or line)
        if other and other != dates:
            return False
        if value and not re.search("کنون|حال|جاری|present|current|now", value, re.I):
            anchored |= bool(_YEAR.search(normalize_fa(value)))
    return anchored


def _word(value: str) -> str:
    if len(value) > 120 or len(compact_key(value)) < 3 or _heading(value) in _EXCLUDED:
        return ""
    if not all(c in " ‌-" or ("\u0621" <= c <= "\u06ff" and c.isalpha()) for c in value):
        return ""
    return _heading(value)


@dataclass
class _Evidence:
    words: dict[str, str] = field(default_factory=dict)
    labeled: Counter[str] = field(default_factory=Counter)
    isolated: Counter[str] = field(default_factory=Counter)
    row_labels: int = 0
    tile: Image.Image | None = None

    def add(self, value: str, *, isolated: bool = False) -> None:
        if key := _word(value):
            self.words.setdefault(key, value)
            counts = self.isolated if isolated else self.labeled
            counts[key] += 1

    def match(self, row: Image.Image) -> str:
        if not 1 <= len(self.words) <= 12:
            return ""
        votes = self.labeled + self.isolated
        ranked = votes.most_common()
        first, score = ranked[0]
        if score < 2 or (len(ranked) > 1 and ranked[1][1] >= score):
            return ""
        if not self.isolated[first] or not self.row_labels:
            return ""
        actual = lettering(row, self.words[first])
        if actual is None or actual >= 0.34:
            return ""
        for rival, _ in ranked[1:]:
            rival_fit = lettering(row, self.words[rival])
            if rival_fit is not None and rival_fit <= actual + 0.04:
                return ""
        return self.words[first]

    def choose(self, original: str) -> str:
        supported = {
            key
            for key in self.words
            if self.labeled[key] >= 2
            or (self.labeled[key] and self.isolated[key])
            or (self.isolated[key] >= 2 and self.row_labels >= 2)
        }
        if (
            self.tile is not None
            and not _word(original)
            and len(supported) != 1
            and (match := self.match(self.tile))
        ):
            return match
        if not supported:
            return ""
        scores = self.labeled + self.isolated
        key = max(supported, key=scores.__getitem__)
        rivals = [score for word, score in scores.items() if word != key]
        if rivals and max(rivals) >= scores[key]:
            return ""
        if len(supported) > 1 and (
            scores[key] < 2 * max(rivals) + 1 or not self.labeled[key] or not self.isolated[key]
        ):
            return ""
        if _word(original) and _word(original) != key:
            return ""
        return self.words[key]


def _frame(lines: list[str]) -> dict[str, str] | None:
    found = {}
    for line in lines:
        for key, names in _FIELDS.items():
            value = _labeled(line, names)
            if not value:
                continue
            if key in found or line.count(":") != 1 or value in _LABELS:
                return None
            found[key] = value
    return found


def _ink_label(image: Image.Image) -> str:
    scores: list[tuple[float, str]] = []
    for key, names in _FIELDS.items():
        scores.extend(
            (score, key)
            for name in sorted(names)
            if not name.isascii() and (score := lettering(image, name, label=True)) is not None
        )
    if not scores:
        return ""
    best, match = min(scores)
    if best >= 0.33 or any(score <= best + 0.05 for score, key in scores if key != match):
        return ""
    return match


def _add_row(
    lines: list[tuple[str, str]],
    fields: dict[str, _Evidence],
    row: Image.Image,
    known: str | None = None,
) -> str | None:
    marked: list[str] = []
    for kind, line in lines:
        if kind == "label":
            marked.extend(
                key
                for key, names in _FIELDS.items()
                if _heading(line) in {_heading(name) for name in names}
            )
        elif kind == "row":
            frame = _frame([line])
            if frame is None or len(frame) > 1:
                return None
            for key, value in frame.items():
                marked.append(key)
                fields[key].add(value)
    split = split_rtl(row)
    if not marked and not known and split and (label := _ink_label(split[0])):
        marked.append(label)
    if not marked and not known:
        return ""
    extra = [known] if known else []
    if len(set(marked + extra)) != 1:
        return None
    label_key = known or marked[0]
    entry = fields[label_key]
    entry.row_labels += len(marked)
    if split:
        entry.tile = split[1]
    for kind, line in lines:
        if kind == "value":
            entry.add(line, isolated=True)
    return label_key


def _both_rows(
    rows: list[Image.Image], fields: dict[str, _Evidence], *, together: bool, detail: bool = False
) -> bool:
    views = cell_views(rows)
    if not views:
        return False
    replies = read_cells([tile for _, _, tile in views])
    if len(replies) != len(views):
        return False
    evidence: list[list[tuple[str, str]]] = [[], []]
    for (index, kind, _), reply in zip(views, replies, strict=True):
        lines = _lines(reply)
        if len(lines) != 1:
            continue
        line = lines[0]
        if _heading(line) in _OTHER_KEYS or _labeled(line, _PERIODS):
            return False
        evidence[index].append((kind, line))
    first = [_add_row(items, fields, rows[i]) for i, items in enumerate(evidence)]
    if None in first or (first[0] and first[0] == first[1]):
        return False
    if not detail and all(first) and all(item.choose("") for item in fields.values()):
        return True
    extra = cell_views(rows, detail=True)
    data = read_cells([tile for _, _, tile in extra]) if extra else []
    if len(data) != len(extra):
        return False
    more: list[list[tuple[str, str]]] = [[], []]
    for (i, kind, _), reply in zip(extra, data, strict=True):
        values = _lines(reply)
        if len(values) == 1:
            line = values[0]
            if _heading(line) in _OTHER_KEYS or _labeled(line, _PERIODS):
                return False
            more[i].append((kind, line))
    marked = []
    for i, items in enumerate(more):
        if not first[i]:
            items = [*evidence[i], *items]
        current = _add_row(items, fields, rows[i], first[i])
        if current is None or (current and first[i] and current != first[i]):
            return False
        marked.append(first[i] or current)
    if None in marked or (marked[0] and marked[0] == marked[1]):
        return False
    return together or all(marked)


def confirm_printed_job(
    gray: Image.Image, page: str, name: str, read: Reader
) -> ParsedField | None:
    lines = _scope(page)
    if not lines or not (found := printed_period(gray)):
        return None
    band, dates = found
    if not _consistent(lines, dates):
        if not _damaged_period(lines, dates):
            return None
        extra = printed_period(gray, corroborate=True)
        if not extra or extra[1] != dates:
            return None
    rows = above_period(gray, band)
    original = _frame(lines)
    if not rows or original is None:
        return None
    fields = {key: _Evidence() for key in _FIELDS}
    for key, value in original.items():
        fields[key].add(value)
    anchored = any(_heading(s) in _HISTORY_KEYS or _labeled(s, _PERIODS) for s in lines)
    together = False
    for scaled in (False, True):
        panel = read_rows(rows, read, scaled=scaled)
        if any(_heading(s) in _OTHER_KEYS for s in panel) or not _consistent(panel, dates):
            return None
        frame = _frame(panel)
        if frame is None:
            return None
        together |= len(frame) == 2
        anchored |= any(_heading(s) in _HISTORY_KEYS for s in panel)
        for key, value in frame.items():
            fields[key].add(value)
    if not anchored and not _printed_history(rows) and not _printed_anchor(gray, band, rows, dates):
        return None
    if not _both_rows(rows[-2:], fields, together=together):
        return None
    title = fields["title"].choose(original.get("title", ""))
    company = fields["company"].choose(original.get("company", ""))
    if not title or not company or len({compact_key(v) for v in (title, company, name)}) < 3:
        return None
    job = {"title": title, "company": company, "from": dates[0], "to": dates[1]}
    return ParsedField(value=[job], source="ocr-layout", confidence=0.4)


def needs_employer_check(record: dict[str, str]) -> bool:
    name = record.get("company", "")
    return (
        bool(_word(record.get("title", "")))
        and not _word(name)
        and 3 <= len(name) <= 100
        and not any(c.isdigit() for c in name)
        and len(re.findall("[آ-ی]", name)) >= 3
        and not re.search("[A-Za-z]{6,}", name)
    )


def _joint_reading(field: _Evidence) -> str:
    value = field.choose("")
    key = _word(value)
    if not key or field.labeled[key] < 2 or field.isolated[key] < 2:
        return ""
    votes = field.labeled + field.isolated
    rival = max((n for k, n in votes.items() if k != key), default=0)
    if votes[key] <= 2 * rival:
        return ""
    for mode in (field.labeled, field.isolated):
        if any(count >= mode[key] for candidate, count in mode.items() if candidate != key):
            return ""
    return value


def recheck_employer(
    gray: Image.Image, page: str, name: str, original: dict[str, str]
) -> ParsedField | None:
    if not needs_employer_check(original):
        return None
    lines = _scope(page)
    if not lines or not any(_heading(s) in _HISTORY_KEYS or _labeled(s, _PERIODS) for s in lines):
        return None
    source = _frame(lines)
    if source is None or not (found := printed_period(gray)):
        return None
    band, dates = found
    if (original.get("from"), original.get("to")) != dates or not _consistent(lines, dates):
        return None
    rows = above_period(gray, band)
    if len(rows) < 2:
        return None
    fields = {key: _Evidence() for key in _FIELDS}
    if not _both_rows(rows[-2:], fields, together=False, detail=True):
        return None
    title = fields["title"].choose(original["title"])
    company = _joint_reading(fields["company"])
    if not title or not company or len({compact_key(part) for part in (name, title, company)}) < 3:
        return None
    if any(
        _word(source.get(k, "")) not in {"", _word(v)}
        for k, v in (("title", title), ("company", company))
    ):
        return None
    before, after = compact_key(original["company"]), compact_key(company)
    if before == after:
        return None
    match = SequenceMatcher(None, before, after, autojunk=False)
    if match.ratio() < 0.45 or match.find_longest_match().size < 3:
        return None
    return ParsedField(
        value=[{**original, "company": company}], source="ocr-layout", confidence=0.4
    )
