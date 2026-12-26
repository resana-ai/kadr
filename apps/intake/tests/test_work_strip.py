import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as reader
from kadr_intake.handler import contact_from, fields_payload
from kadr_intake.work_strip import locate_work_strip

PERIOD = "۱۳۹۵ تا ۱۴۰۰"
ROLE = "پشتیبان بازار"
EMPLOYER = "نیروی کوهستان"
JOB = {"title": ROLE, "company": EMPLOYER, "from": "1395", "to": "1400"}
COLUMNS = f"{ROLE} | {EMPLOYER} | {PERIOD}"
LABELS = f"شرکت: {EMPLOYER}\nسمت: {ROLE}\nزمان: {PERIOD}"
HEADING = "سوابق کاری"


@pytest.mark.parametrize("body", [COLUMNS, LABELS])
@pytest.mark.parametrize(
    "case",
    [
        "shift",
        "before",
        "omitted_heading",
        "no_offset",
        "outside_window",
        "two_regions",
        "other_short_line",
        "duplicate_with_other_job",
        "second_unreadable",
        "large_gap",
        "unrelated",
        "unverified_heading",
        "competing_heading",
        "earlier_employer",
        "earlier_date",
        "education",
        "changed_title",
        "changed_company",
        "changed_date",
        "extra_entry",
        "no_repeat",
        "timeout",
    ],
)
def test_confirm_adjacent_job_by_distinct_bands_only(
    body: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    shift = {"before": -1, "outside_window": 3, "no_offset": 0}.get(case, 1)
    heights = len(body.splitlines())
    lines = ["آشنایی", "شخصی", "تماس", "ناخوانا", *body.splitlines(), "پایان", "نمونه", "شرایط"]
    doc = _scan(lines)
    before = doc.model_dump()
    header_width = 137
    text_width = 548 if heights == 1 else 235
    start = 4 + shift
    widths = [220] * len(lines)
    widths[start - 1] = header_width
    widths[start : start + heights] = [text_width] * heights
    if case in {"two_regions", "other_short_line", "duplicate_with_other_job", "second_unreadable"}:
        widths[1] = header_width
        widths[2] = text_width
    canvas = Image.new("L", (780, 720), 255)
    pen = ImageDraw.Draw(canvas)
    for index, width in enumerate(widths):
        top = 50 + index * 45 + int(case == "large_gap" and index >= start) * 115
        pen.rectangle((698 - width, top, 697, top + 25), fill=0)
    calls = []

    def inspect(data: bytes, mode: str) -> str:
        calls.append(mode)
        with Image.open(io.BytesIO(data)) as picture:
            width = picture.width - 48
            height = picture.height - 48
        if len(calls) == 1:
            return {
                "earlier_employer": "کارفرما: سرمایه شرق",
                "earlier_date": "۱۳۹۲ تا ۱۳۹۷",
                "education": "تحصیلات",
                "competing_heading": "تجربه کاری",
            }.get(case, "تیتر")
        if width in (header_width, header_width * 2, round(header_width * 1.5)) and height <= 52:
            if case == "unrelated":
                return "دوره آموزشی"
            if case == "unverified_heading" and mode == "13":
                return "تصویر"
            if case == "omitted_heading" and mode == "7":
                return ""
            return HEADING
        if width == text_width:
            if calls.count("6") == 2:
                if case == "other_short_line":
                    return "شماره تماس"
                if case == "second_unreadable":
                    return ""
                if case == "duplicate_with_other_job":
                    return body.replace(EMPLOYER, "گروه اندیشه")
            return body
        if width > text_width:
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            return {
                "changed_company": body.replace(EMPLOYER, "سپیدار"),
                "changed_title": body.replace(ROLE, "خزانه‌دار"),
                "changed_date": body.replace("۱۳۹۵", "۱۳۹۶"),
                "extra_entry": body + "\n" + COLUMNS,
                "no_repeat": "",
            }.get(case, body)
        return ""

    monkeypatch.setattr(reader, "_read", inspect)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, reader._image_bytes(canvas))
    assert doc.model_dump() == before
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case in {"shift", "before", "omitted_heading", "other_short_line"}:
        field = result.fields["experience"]
        assert field.value == [JOB]
        assert field.source == "ocr-layout"
        assert field.confidence <= 0.45
    else:
        assert result.model_dump() == before
    assert len(calls) <= 7


def _scan(lines: list[str], *, method: str = "ocr") -> ParsedDocument:
    return ParsedDocument(
        document_id="scan",
        method=method,
        status="parsed",
        pages=["\n".join(lines)],
        fields={
            "name": ParsedField(value="ریحانه رسا", confidence=1, source="manual"),
            "email": ParsedField(value="qa@example.org", confidence=1, source="manual"),
        },
    )


@pytest.mark.parametrize(
    "case",
    [
        "blank",
        "blank_and_recover",
        "ambiguous",
        "prior_section",
        "other_work",
        "year",
        "competitor",
        "same_row",
        "unrelated",
        "role",
        "title",
        "date",
        "two_matches",
        "timeout",
    ],
)
def test_empty_section_can_shift_once_only_after_two_empty_readings(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _scan(["مقدمه", "نامشخص", COLUMNS, "مهارت‌ها", "اطلاعات"])
    original = doc.model_dump()
    widths = [243, 225, 194, 125, 613, 230]
    if case == "two_matches":
        widths[:2] = [121, 613]
    if case == "same_row":
        widths[2:5] = [125, 613, 230]
    image = Image.new("L", (760, 420), 255)
    pen = ImageDraw.Draw(image)
    for i, width in enumerate(widths):
        pen.rectangle((693 - width, 45 + 58 * i, 692, 69 + 58 * i), fill=0)
    calls = []

    def read(data: bytes, mode: str) -> str:
        calls.append(mode)
        if len(calls) == 1:
            return ""
        if len(calls) == 2:
            assert mode == "7"
            return {
                "prior_section": "تحصیلات",
                "other_work": "سابقه کاری",
                "year": "۱۳۹۸",
                "competitor": "کارفرما: گروه دیگر",
                "ambiguous": "نامشخص",
            }.get(case, "")
        if mode in {"7", "8", "13"}:
            if case == "blank_and_recover" and mode == "7":
                return ""
            return "مهارت‌ها" if case == "unrelated" else HEADING
        with Image.open(io.BytesIO(data)) as page:
            if page.width == 613 + 48:
                return COLUMNS
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        return {
            "role": COLUMNS.replace(ROLE, "مدیر شبکه"),
            "title": COLUMNS.replace(EMPLOYER, "خورشید"),
            "date": COLUMNS.replace("۱۴۰۰", "۱۴۰۱"),
        }.get(case, COLUMNS)

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    got = reader.image_resume(doc, reader._image_bytes(image))
    assert doc.model_dump() == original
    assert got.pages == doc.pages
    assert contact_from(got) == contact_from(doc)
    assert len(calls) <= 8
    if case in {"blank", "blank_and_recover"}:
        item = got.fields["experience"]
        assert item.value == [JOB]
        assert item.source == "ocr-layout"
        assert item.confidence <= 0.45
    else:
        assert got == doc


@pytest.mark.parametrize("employer_first", [True, False])
@pytest.mark.parametrize(
    "case",
    [
        "missing_first",
        "missing_center",
        "missing_last",
        "only_period",
        "only_company",
        "different_period",
        "different_employer",
        "reordered",
        "repeat",
        "unrelated",
        "unlabelled",
        "failed_retry",
        "conflicting_retry",
        "extra_retry",
        "reordered_retry",
        "label_changed_retry",
        "timeout",
        "no_work_heading",
    ],
)
def test_sparse_label_confirmation_requires_a_complete_independent_reread(
    employer_first: bool, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = LABELS.splitlines()
    if not employer_first:
        fields[0], fields[1] = fields[1], fields[0]
    lines = ["تحصیلات", "دانشگاه", "ناخوانا", *fields, "مهارت‌ها"]
    doc = _scan(lines)
    before = doc.model_dump()
    full = "\n".join(fields)
    partial = "\n".join(fields[:2])
    retry = full
    if case == "missing_first":
        partial = "\n".join(fields[1:])
    if case == "missing_center":
        partial = "\n".join([fields[0], fields[2]])
    if case == "only_period":
        partial = fields[2]
    if case == "only_company":
        partial = next(s for s in fields if s.startswith("شرکت"))
    if case == "different_period":
        partial = fields[0] + "\n" + fields[2].replace("۱۴۰۰", "۱۳۹۹")
    if case == "different_employer":
        partial = partial.replace(EMPLOYER, "شرکت همکار")
    if case == "reordered":
        partial = "\n".join(reversed(fields[:2]))
    if case == "repeat":
        partial = fields[0] + "\n" + fields[0]
    if case == "unrelated":
        partial = "تحصیلات\n" + fields[1]
    if case == "unlabelled":
        partial = EMPLOYER
    if case == "failed_retry":
        retry = partial
    if case == "conflicting_retry":
        retry = full.replace(ROLE, "برنامه نویس")
    if case == "extra_retry":
        retry = full + "\nمهارت‌ها"
    if case == "reordered_retry":
        retry = "\n".join([fields[1], fields[0], fields[2]])
    if case == "label_changed_retry":
        retry = full.replace("شرکت:", "کارفرما:")
    calls = []

    def read(data: bytes, mode: str) -> str:
        calls.append(mode)
        if mode in ("7", "13"):
            return "آموزش" if case == "no_work_heading" else HEADING
        if mode == "6":
            return full
        assert mode == "11"
        with Image.open(io.BytesIO(data), formats=["PNG"]) as crop:
            if crop.width > 1000:
                return partial
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        return retry

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(reader, "_read", read)
    result = reader.image_resume(doc, _page(len(lines)))
    assert doc.model_dump() == before
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case in {"missing_first", "missing_center", "missing_last", "only_period", "only_company"}:
        assert calls == ["6", "7", "13", "6", "11", "11"]
        field = result.fields["experience"]
        assert field.source == "ocr-layout"
        assert field.confidence <= 0.45
        assert field.value == [JOB]
    else:
        assert result.model_dump() == before
    assert len(calls) <= 6


def _page(bands: int, *, width: int = 840, band: int = 22) -> bytes:
    canvas = Image.new("L", (width, bands * (band + 16) + 120), 255)
    pen = ImageDraw.Draw(canvas)
    for i in range(bands):
        top = i * (band + 16) + 60
        pen.rectangle((40, top, width - 44, top + band - 1), fill=0)
    stream = io.BytesIO()
    canvas.save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize(
    ("raw", "heading", "block"),
    [
        ("ناخوانا", HEADING, COLUMNS),
        ("ناخوانا", HEADING, f"{ROLE} - {EMPLOYER} - {PERIOD}"),
        ("ناخوانا", HEADING, f"{PERIOD} – {EMPLOYER} – {ROLE}"),
        ("ناخوانا", "تجربه کاری", LABELS),
        ("ناخوانا", HEADING, f"نقش: {ROLE} | محل کار: {EMPLOYER} | تاریخ: {PERIOD}"),
        ("ناخوانا", HEADING, f"{PERIOD} :زمان • {ROLE} :سمت • {EMPLOYER} :شرکت"),
        ("ناخوانا", HEADING, f"کارفرما: {EMPLOYER}؛ تاریخ: {PERIOD}؛ عنوان شغلی: {ROLE}"),
        (
            "Unreadable",
            "Work Experience",
            "Company: North Pass | Job title: Service Designer | Dates: 2019 to 2020",
        ),
        ("ناخوانا", "سوابق شغلی", f"{ROLE} در {EMPLOYER} از {PERIOD}"),
        ("ناخوانا", "تجربیات شغلی", f"{PERIOD} • {EMPLOYER} • {ROLE}"),
        ("ناخوانا", "تجربه‌های کاری", f"{PERIOD} | {EMPLOYER} | {ROLE}"),
        ("ناخوانا", "سوابق حرفه‌ای", f"کارفرما: {EMPLOYER}\nنقش: {ROLE}\nبازه: {PERIOD}"),
        ("", "سوابق شغلی", COLUMNS),
        ("Unreadable", "Work Experience", "Service Designer | North Pass | 2019 to 2020"),
    ],
)
def test_confirm_unknown_heading_from_the_original_work_block(
    raw: str, heading: str, block: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = ["تحصیلات", "کارشناسی", *([raw] if raw else []), *block.splitlines(), "مهارت‌ها"]
    doc = _scan(lines)
    source = doc.model_dump()
    sizes = []
    modes = []

    def read(pixels: bytes, mode: str) -> str:
        with Image.open(io.BytesIO(pixels)) as image:
            sizes.append(image.size)
        modes.append(mode)
        return heading + "\n" + block

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    assert "experience" not in fields_payload(doc)
    resolved = reader.image_resume(doc, _page(len(lines) + int(not raw)))
    assert doc.model_dump() == source
    assert resolved.pages == doc.pages
    assert contact_from(resolved) == contact_from(doc)
    assert modes == ["6", "11"]
    assert sizes[0][0] < sizes[1][0]
    assert sizes[0][1] < sizes[1][1]
    field = resolved.fields["experience"]
    assert field.confidence <= 0.5
    assert field.source == "ocr-layout"
    expected = JOB
    if heading == "Work Experience":
        expected = {
            "title": "Service Designer",
            "company": "North Pass",
            "from": "2019",
            "to": "2020",
        }
    assert field.value == [expected]


@pytest.mark.parametrize(
    "case",
    [
        "employment_not_visible",
        "unreadable_heading",
        "different_heading",
        "unrelated_heading",
        "different_employer",
        "different_title",
        "different_date",
        "two_positions",
        "mixed_sections",
        "timeout",
        "no_second_read",
        "first_pass_conflict",
        "two_original_rows",
        "more_dates",
        "original_education",
        "original_training",
        "source_has_another_employer",
        "page_flag",
        "giant_page",
        "too_many_lines",
        "no_bands",
        "narrow_scan",
        "bad_bands",
        "other_format",
        "manual",
        "manual_heading",
        "pages",
        "unsupported_layout",
        "title_is_employer",
        "title_is_name",
        "company_is_name",
        "mixed_text",
        "separated_labels",
        "one_missing_label",
        "competing_heading",
    ],
)
def test_unreadable_headings_cannot_promote_unconfirmed_work(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original, label = COLUMNS, "ناخوانا"
    if case == "two_original_rows":
        original += "\n" + COLUMNS
    if case == "more_dates":
        original += "\nسال ۱۴۰۱"
    if case == "original_education":
        label = "تحصیلات"
    if case == "original_training":
        label = "آموزش حرفه‌ای"
    if case == "source_has_another_employer":
        original += "\nکارفرما: کارگاه دوم"
    if case == "unsupported_layout":
        original = original.replace("|", "")
    if case == "title_is_employer":
        original = original.replace(ROLE, EMPLOYER)
    if case == "mixed_text":
        original = original.replace(ROLE, "aa پشتیبان")
    if case == "separated_labels":
        original = LABELS.replace("\nسمت", "\nتحصیلات\nسمت")
    if case == "one_missing_label":
        original = LABELS.replace("سمت:", "")
    lines = ["تحصیلات", "کارشناسی", label, *original.splitlines(), "مهارت‌ها"]
    if case == "competing_heading":
        lines += ["سوابق کاری", "مدیر کارگاه"]
    if case == "too_many_lines":
        lines += [""] + ["تمایل به همکاری"] * 208
    if case == "giant_page":
        lines.append("پ" * 20010)
    doc = _scan(lines)
    if case == "page_flag":
        doc.status = "failed"
    if case == "other_format":
        doc.method = "text"
    if case == "pages":
        doc.pages.append("صفحه دوم")
    if case == "manual":
        doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    if case == "title_is_name":
        doc.fields["name"].value = ROLE
    if case == "company_is_name":
        doc.fields["name"].value = EMPLOYER
    if case == "manual_heading":
        doc.fields["experience"] = ParsedField(value=[JOB], source="manual", confidence=1)
    raw = _page(5)
    if case == "no_bands":
        raw = _page(0)
    if case == "bad_bands":
        raw = _page(15)
    if case == "narrow_scan":
        raw = _page(5, width=101)
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        resolved = HEADING + "\n" + original
        if case == "first_pass_conflict" and mode == "6":
            return resolved.replace(ROLE, "مسئول دیگر")
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case == "no_second_read":
                return ""
            if case == "unreadable_heading":
                return original
            if case == "employment_not_visible":
                return HEADING
            if case == "different_heading":
                return resolved.replace(HEADING, "سابقه کاری")
            if case == "unrelated_heading":
                return resolved.replace(HEADING, "پروژه‌ها")
            if case == "different_employer":
                return resolved.replace(EMPLOYER, "پیشگام نو")
            if case == "different_title":
                return resolved.replace(ROLE, "کارشناس فنی")
            if case == "different_date":
                return resolved.replace("۱۳۹۵", "۱۳۹۴")
            if case == "two_positions":
                return resolved + "\n" + original
            if case == "mixed_sections":
                return HEADING + "\nتحصیلات\n" + original
        return resolved

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    before = doc.model_dump()
    assert reader.image_resume(doc, raw).model_dump() == before
    assert doc.model_dump() == before
    assert len(calls) <= 2
    if case in {
        "manual",
        "manual_heading",
        "other_format",
        "page_flag",
        "pages",
        "too_many_lines",
        "giant_page",
        "original_education",
        "original_training",
    }:
        assert not calls


@pytest.mark.parametrize(
    "row",
    [
        f"سمت: {ROLE} | نقش: {EMPLOYER} | زمان: {PERIOD}",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | دوره: {PERIOD}",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | زمان: {PERIOD} | عنوان: دوم",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} • زمان: {PERIOD}",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | زمان: ۹۵ تا ۱۴۰۰",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | زمان: {PERIOD}\nکارفرما: دیگر",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | زمان: {PERIOD}\n{COLUMNS}",
        f"نقش: {ROLE} | شرکت: {EMPLOYER} | زمان: {PERIOD}\nتاریخ: {PERIOD}",
        f"نقش: {ROLE} | شرکت: زمان | زمان: {PERIOD}",
        f"{ROLE} - {EMPLOYER} – {PERIOD}",
        f"{ROLE}-{EMPLOYER}-{PERIOD}",
        f"{ROLE} - {EMPLOYER} - {PERIOD} - جدول",
    ],
)
def test_incomplete_or_competing_inline_fields_are_not_reconstructed(row: str) -> None:
    assert locate_work_strip("ناخوانا\n" + row, None) is None


@pytest.mark.parametrize("case", ["course", "different", "missing", "additional", "unreadable"])
def test_inline_fields_still_require_two_agreeing_reads(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = f"نقش: {ROLE} | محل کار: {EMPLOYER} | تاریخ: {PERIOD}"
    lines = ["کارشناسی اقتصاد", "نامشخص", row, "مهارت‌ها"]
    doc = _scan(lines)
    original = doc.model_dump()
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        block = HEADING + "\n" + row
        if mode == "6":
            return block
        return {
            "course": block.replace(HEADING, "تحصیلات"),
            "different": block.replace(EMPLOYER, "شرکت دوم"),
            "missing": block.replace(ROLE, ""),
            "additional": block + "\n" + row,
            "unreadable": "",
        }[case]

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    assert reader.image_resume(doc, _page(len(lines))).model_dump() == original
    assert calls == ["6", "11"]


@pytest.mark.parametrize("shift", [-1, 1])
@pytest.mark.parametrize(
    "case", ["confirmed", "first_changed", "second_changed", "heading_changed"]
)
def test_use_one_adjacent_row_only_when_the_crop_contains_a_decisive_anchor(
    shift: int, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _scan(["درآمد", "درباره من", "ناخوانا", COLUMNS, "مهارت‌ها", "پایان"])
    original = doc.model_dump()
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        if len(calls) == 1:
            return COLUMNS + "\nمهارت‌ها" if shift < 0 else "درآمد\n" + HEADING
        title = HEADING
        if case == "heading_changed":
            title = "تجربه کاری" if shift > 0 or mode == "11" else HEADING
        row = COLUMNS
        if (case, mode) in {("first_changed", "6"), ("second_changed", "11")}:
            row = row.replace(EMPLOYER, "کارگاه دوم")
        return title + "\n" + row

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _page(6))
    assert doc.model_dump() == original
    if case == "confirmed":
        assert calls == ["6", "6", "11"]
        field = result.fields["experience"]
        assert field.value == [JOB]
        assert field.confidence == 0.45
        assert result.pages == doc.pages
        assert contact_from(result) == contact_from(doc)
    else:
        assert result.model_dump() == original
        assert len(calls) <= 3


@pytest.mark.parametrize(
    "unrelated",
    [
        "تحصیلات\n" + HEADING,
        HEADING + "\n" + HEADING,
        COLUMNS + "\n" + HEADING,
        HEADING + "\n" + COLUMNS.replace(EMPLOYER, "کارفرمای دیگر"),
        COLUMNS.replace(ROLE, "نگارگر") + "\nمهارت‌ها",
        COLUMNS + "\n" + COLUMNS,
        COLUMNS + "\n" + "نامشخص",
        COLUMNS + "\nکارفرما: نام دیگر",
        "۱۳۹۵\n" + HEADING,
        "سابقه: ترکیبی\n" + HEADING,
        "ناخوانا\n" + HEADING + "\n" + COLUMNS,
        "ناخوانا",
    ],
)
def test_no_search_across_unrelated_records_or_previous_section(
    unrelated: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _scan(["درآمد", "درباره من", "ناخوانا", COLUMNS, "مهارت‌ها", "پایان"])
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        return unrelated if len(calls) == 1 else HEADING + "\n" + COLUMNS

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    assert reader.image_resume(doc, _page(6)) == doc
    assert calls == ["6"]


@pytest.mark.parametrize("original", [COLUMNS, LABELS])
@pytest.mark.parametrize(
    "case",
    [
        "confirmed",
        "course",
        "conflicting",
        "extra_role",
        "another_job",
        "missing_confirm",
        "changed_year",
        "changed_title",
        "wrong_heading",
        "timeout",
    ],
)
def test_isolated_heading_and_role_must_both_repeat_exactly(
    original: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _scan(["مقدمه", "نامشخص", *original.splitlines(), "مهارت‌ها", "پایان"])
    untouched = doc.model_dump()
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        if len(calls) == 1:
            if case == "conflicting":
                return HEADING + "\n" + original.replace(ROLE, "مشاور واحد دیگر")
            if case == "course":
                return "آموزش\n" + original
            return ""
        if mode == "7":
            return HEADING
        if mode == "13":
            if case == "wrong_heading":
                return "سوابق شغلی"
            return HEADING
        if mode == "6":
            if case == "extra_role":
                return original + "\nسمت: پژوهشگر"
            return original
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case == "missing_confirm":
                return ""
            if case == "changed_title":
                return original.replace(ROLE, "کارشناس دیگر")
            if case == "another_job":
                return original + "\n" + LABELS
            if case == "changed_year":
                return original.replace("۱۳۹۵", "۱۳۹۲")
            return original
        raise AssertionError(mode)

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _page(len(doc.pages[0].splitlines()) + 1))
    assert doc.model_dump() == untouched
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case == "confirmed":
        assert calls == ["6", "7", "13", "6", "11"]
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].confidence <= 0.45
    else:
        assert result.model_dump() == untouched
    if case in {"course", "conflicting"}:
        assert calls == ["6"]
    assert len(calls) <= 5


@pytest.mark.parametrize("missing_lines", [1, 3])
@pytest.mark.parametrize(
    "case",
    [
        "matched",
        "rescale",
        "unknown",
        "conflicting_heading",
        "education",
        "conflicting_record",
        "unclear_record",
        "new_record",
        "no_heading",
        "no_confirmation",
        "unreadable",
        "timeout",
    ],
)
def test_a_dropped_heading_requires_the_complete_adjacent_record_and_two_readings(
    missing_lines: int, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _scan(["درباره من", "ناخوانا", COLUMNS, "مهارت‌ها"])
    original = doc.model_dump()
    widths = [279] * (missing_lines + 1) + [168, 690, 180]
    canvas = Image.new("L", (820, 680), 255)
    pen = ImageDraw.Draw(canvas)
    for index, width in enumerate(widths):
        pen.rectangle((800 - width, index * 52 + 26, 799, index * 52 + 48), fill=0)
    calls = []

    def read(image: bytes, mode: str) -> str:
        calls.append(mode)
        if len(calls) == 1:
            if case == "new_record":
                return COLUMNS.replace(EMPLOYER, "کارگاه دیگر")
            if case == "unreadable":
                return "کارگاه دوم"
            return COLUMNS
        if mode == "7":
            return "تحصیلات" if case == "education" else ""
        if mode == "8":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case == "unknown":
                return "متن خوانده نشد"
            if case == "no_heading":
                return ""
            return HEADING
        if mode == "13":
            if case == "conflicting_heading":
                return "تجربه کاری"
            if case == "no_confirmation":
                return ""
            if case == "rescale" and calls.count("13") == 1:
                return "خط نامشخص"
            return HEADING
        if case == "unclear_record" and mode == "11":
            return ""
        if case == "conflicting_record" and mode == "11":
            return COLUMNS.replace("۱۳۹۵", "۱۳۹۷")
        return COLUMNS

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, reader._image_bytes(canvas))
    assert doc.model_dump() == original
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case in {"matched", "rescale"}:
        field = result.fields["experience"]
        assert field.value == [JOB]
        assert field.confidence <= 0.45
        assert calls[-2:] == ["6", "11"]
    else:
        assert result.model_dump() == original
    assert len(calls) <= 7


@pytest.mark.parametrize("first_field", ["role", "company"])
@pytest.mark.parametrize(
    "case",
    [
        "complete",
        "changed_date",
        "changed_role",
        "changed_employer",
        "unrelated",
        "dropped_row",
        "changed_heading",
        "unexpected_row",
        "second_position",
        "empty",
        "timeout",
    ],
)
def test_unreadable_heading_on_an_aligned_page_needs_complete_labelled_work(
    first_field: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = LABELS.splitlines()
    if first_field == "role":
        fields[0], fields[1] = fields[1], fields[0]
    row = "\n".join(fields)
    doc = _scan(["تحصیلات", "کارشناسی", "ناخوانا", *fields, "مهارت‌ها"])
    assert "experience" not in fields_payload(doc)
    original = doc.model_dump()
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        if len(calls) == 1:
            if case == "unrelated":
                return "دوره آموزشی\n" + row
            if case == "dropped_row":
                return "\n".join(fields[1:])
            if case == "empty":
                return ""
            return row
        if mode == "7":
            return HEADING
        if mode == "13":
            return "سوابق شغلی" if case == "changed_heading" else HEADING
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            return {
                "changed_date": row.replace("۱۳۹۵", "۱۳۹۷"),
                "changed_role": row.replace(ROLE, "هماهنگ کننده"),
                "changed_employer": row.replace(EMPLOYER, "گروه صنعتی"),
                "unexpected_row": "تحصیلات\n" + row,
                "second_position": row + "\nسمت: مشاور",
            }.get(case, row)
        return row

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _page(7))
    assert doc.model_dump() == original
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case == "complete":
        assert calls == ["6", "7", "13", "6", "11"]
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].confidence <= 0.45
    else:
        assert result.model_dump() == original
    assert len(calls) <= 5


@pytest.mark.parametrize("first_field", ["role", "company"])
@pytest.mark.parametrize(
    "case",
    [
        "readable",
        "separate",
        "binarized",
        "different_title",
        "different_employer",
        "education",
        "period_first",
        "missing_role",
        "course_header",
        "conflicting_header",
        "incorrect_date",
        "another_entry",
    ],
)
def test_realign_a_clipped_labeled_entry_with_two_matching_fields(
    first_field: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = LABELS.splitlines()
    if first_field == "role":
        fields[0], fields[1] = fields[1], fields[0]
    doc = _scan(["تحصیلات", "کارشناسی", "تیتر", *fields, "مهارت‌ها"])
    assert "experience" not in fields_payload(doc)
    unchanged = doc.model_dump()
    calls = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        body = "\n".join(fields)
        if len(calls) == 1:
            header = "تیتر"
            clip = fields[:2]
            if case == "education":
                header = "آموزش"
            if case == "missing_role":
                clip = [fields[0], fields[0]]
            if case == "period_first":
                clip = [fields[2], fields[1]]
            text = "\n".join([header, *clip])
            if case == "different_title":
                return text.replace(ROLE, "مهندس صنایع")
            if case == "different_employer":
                return text.replace(EMPLOYER, "تجهیزات نو")
            return text
        if case == "readable":
            return HEADING + "\n" + body
        if mode == "7":
            return "آموزش" if case == "course_header" else ""
        if mode == "8":
            if case == "binarized" and calls.count("8") == 1:
                return "تیتر"
            return "سابقه کاری" if case == "conflicting_header" else HEADING
        if mode == "13":
            return HEADING
        if mode == "11":
            if case == "incorrect_date":
                return body.replace("۱۳۹۵", "۱۳۹۲")
            if case == "another_entry":
                return body + "\n" + COLUMNS
        return body

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _page(8))
    assert doc.model_dump() == unchanged
    assert result.pages == doc.pages
    assert contact_from(result) == contact_from(doc)
    if case in {"readable", "separate", "binarized"}:
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].confidence <= 0.45
    else:
        assert result.model_dump() == unchanged
    assert len(calls) <= 8
