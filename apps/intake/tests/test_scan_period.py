import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as reader

HEADING = "سوابق شغلی"
TITLE = "مهندس پشتیبانی"
COMPANY = "اندیشه سبز"
JOB = {"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}


def _document(page: str, name: str = "غزل بهشتی") -> ParsedDocument:
    return ParsedDocument(
        document_id="scan",
        method="ocr",
        status="parsed",
        pages=[page],
        fields={"name": ParsedField(value=name, confidence=1, source="manual")},
    )


def _bitmap() -> bytes:
    image = Image.new("L", (800, 450), 255)
    ink = ImageDraw.Draw(image)
    for y, width in ((110, 230), (172, 480), (230, 330)):
        ink.rectangle((720 - width, y, 720, y + 32), fill=0)
    return reader._image_bytes(image)


@pytest.mark.parametrize(
    "case",
    [
        "intact",
        "preserve_start",
        "new_title",
        "new_employer",
        "not_identical",
        "different_digit",
        "different_period",
        "extra_digits",
        "identical_years",
        "missing_digit",
        "two_periods",
        "conflicting_recognition",
        "second_unreadable",
        "second_has_more_text",
        "unrelated_line",
        "line_alias",
        "unrelated_four_digits",
        "bad_range_separator",
        "timeout",
        "unrelated",
        "missing_heading",
        "wrong_section",
        "two_incomplete",
        "native",
    ],
)
def test_physical_date_pair_requires_a_unique_interval_and_two_matching_readings(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    dates = {
        "preserve_start": "1396 تا 14",
        "different_digit": "8 تا 1401",
        "two_incomplete": "13 تا 14",
    }.get(case, "1 تا 1401")
    text = f"اطلاعات فردی\n{HEADING}\n{dates} | {COMPANY} | {TITLE}\nمهارت‌ها"
    if case == "missing_heading":
        text = text.replace(HEADING, "ناخوانا")
    if case == "wrong_section":
        text = text.replace(HEADING, "تحصیلات")
    if case == "unrelated_four_digits":
        text = "شناسه ۵۶۷۸\n" + text
    doc = _document(text)
    if case == "native":
        doc.method = "text"
    before = doc.model_dump()
    page = Image.new("L", (880, 530), 255)
    pen = ImageDraw.Draw(page)
    source = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
    font = ImageFont.truetype(source / "Sora-Latin.woff2", 32)
    for i in (0, 1, 3):
        pen.rectangle((645, 48 + i * 62, 831, 72 + i * 62), fill=0)
    printed = {
        "different_period": "1401-1395",
        "extra_digits": "1401-13960",
        "identical_years": "1401-1401",
        "missing_digit": "1401-136",
    }.get(case, "1401-1396")
    positions = [2, 3] if case == "two_periods" else [2]
    for pos in positions:
        y = 48 + 62 * pos
        pen.rectangle((70, y, 845, y + 30), fill=255)
        for left in (85, 192, 316, 437):
            pen.rectangle((left, y, left + 62, y + 24), fill=0)
        pen.text((548, y + 25), printed, font=font, anchor="ls", fill=0)
    modes: list[str] = []

    def first_pass(_: bytes, mode: str) -> str:
        assert mode == "6"
        if case == "unrelated":
            return "آموزش"
        if case == "new_title":
            return text.replace(TITLE, "مدیر تولید")
        if case == "new_employer":
            return text.replace(COMPANY, "موسسه خاور")
        if case == "not_identical":
            return text.replace(dates, "13 تا 1401")
        return text

    def dates_only(pixels: bytes, language: str, mode: str) -> bytes:
        if language == "fas":
            assert mode == "6"
            if case == "unrelated_line":
                return "دورهٔ طراحی ۱۳۹۶ تا ۱۴۰۱".encode()
            if case == "line_alias":
                return text.splitlines()[-2].replace(TITLE, "مدیر تولید").encode()
            return text.splitlines()[-2].encode()
        assert language == "eng"
        modes.append(mode)
        with Image.open(io.BytesIO(pixels)) as band:
            assert band.width < 600
            assert band.height < 130
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case == "conflicting_recognition":
                return b"1401 - 1398"
            if case == "second_unreadable":
                return b"1401"
            if case == "second_has_more_text":
                return b"1401 - 1396 extra"
            if case == "bad_range_separator":
                return b"1401 @ 1396"
            return b"1401 & 1396"
        return b"1401 - 1396"

    exists = Path.is_file
    monkeypatch.setattr(
        Path, "is_file", lambda path: path == Path("/usr/bin/tesseract") or exists(path)
    )
    monkeypatch.setattr(reader, "_read", first_pass)
    monkeypatch.setattr(reader, "image_contacts", lambda current, _: current)
    monkeypatch.setattr(reader, "read_png", dates_only)
    result = reader.image_resume(doc, reader._image_bytes(page))
    assert doc.model_dump() == before
    assert len(modes) <= 2
    if case in {"intact", "preserve_start", "unrelated_four_digits"}:
        assert modes == ["6", "11"]
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].source == "ocr-layout"
        assert result.fields["experience"].confidence <= 0.45
        assert result.pages == doc.pages
        assert result.fields["name"] == doc.fields["name"]
    else:
        assert result == doc


@pytest.mark.parametrize(
    ("layout", "observed", "full"),
    [
        ("{p} | {c} | {t}", "۱ تا ۱۴۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{t} | {c} | {p}", "۱۳۹۶ تا ۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{t} در {c} از {p}", "۹۶ تا ۱۴۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{p} – {c} – {t}", "۹۶ تا ۱۴۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{t} - {c} - {p}", "۱۳۹۶ تا ۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{t} • {c} • {p}", "۱۳۹۶ - ۰۱", "۱۳۹۶ - ۱۴۰۱"),
        ("{p} — {c} — {t}", "۱۳۹ تا ۱۴۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("{p} - {c} - {t}", "۹۶ - ۱۴۰۱", "۱۳۹۶ - ۱۴۰۱"),
        ("کارفرما: {c} | سمت: {t} | مدت همکاری: {p}", "۹۶ تا ۱۴۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("نقش: {t} • محل کار: {c} • بازه: {p}", "۱۳۹۶ تا ۱۴۰", "۱۳۹۶ تا ۱۴۰۱"),
        ("سمت: {t}\nشرکت: {c}\nزمان:\n{p}", "۱۳۹۶ تا ۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("نام شرکت: {c}\nعنوان شغلی: {t}\nزمان: {p}", "۱۳۹۶ تا ۰۱", "۱۳۹۶ تا ۱۴۰۱"),
        ("نقش: {t}\nشرکت: {c}\nسال های خدمت: {p}", "از ۹۶ تا ۱۴۰۱", "از ۱۳۹۶ تا ۱۴۰۱"),
        (
            "کارفرما: {c}\nسمت∶ {t}\nبازه زمانی: {p}",
            "سال ۱۳۹۶ لغایت سال ۱۴۰",
            "سال ۱۳۹۶ لغایت سال ۱۴۰۱",
        ),
        ("Job title: {t}\nCompany: {c}\nDates: {p}", "from 1396 to 401", "from 1396 to 1401"),
    ],
)
def test_period_recovered_only_from_repeat_readings_of_the_same_entry(
    layout: str, observed: str, full: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = HEADING + "\n" + layout.format(c=COMPANY, t=TITLE, p=observed) + "\nمهارت‌ها\nاکسل"
    doc = _document(page)
    unchanged = doc.model_dump()
    calls: list[str] = []

    def read(pixels: bytes, mode: str) -> str:
        with Image.open(io.BytesIO(pixels)) as frame:
            assert frame.width * frame.height <= 3600000
        calls.append(mode)
        return page.replace(observed, full)

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _bitmap())
    assert calls == ["6", "11"]
    assert doc.model_dump() == unchanged
    assert result.pages == doc.pages
    assert result.fields["name"] == doc.fields["name"]
    assert result.fields["experience"].value == [JOB]
    assert result.fields["experience"].source == "ocr-layout"
    assert result.fields["experience"].confidence <= 0.45


@pytest.mark.parametrize(
    "case",
    [
        "different_period",
        "ignored_digit",
        "fragment_in_middle",
        "different_company",
        "different_title",
        "changed_order",
        "changed_columns",
        "changed_section",
        "new_employer",
        "repeated_entry",
        "second_partial",
        "other_document",
        "blank",
        "timeout",
        "unresolved",
        "lost_both",
        "two_headings",
        "date_without_year",
        "extra_year",
        "other_course",
        "employer_is_name",
        "role_is_name",
        "conflicting_calendar",
        "mixed_layout",
        "another_incomplete_entry",
        "different_script",
        "manual",
    ],
)
def test_unconfirmed_period_never_produces_a_job(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = f"{HEADING}\n۹۶ تا ۱۴۰۱ — {COMPANY} — {TITLE}"
    confirmation = original.replace("۹۶ تا", "۱۳۹۶ تا")
    if case == "ignored_digit":
        original = original.replace("۹۶ تا", "۲ تا")
    if case == "fragment_in_middle":
        original = original.replace("۹۶ تا", "۳۹ تا")
    if case == "lost_both":
        original = original.replace("۱۴۰۱", "۰۱")
    if case == "date_without_year":
        original = original.replace("۹۶ تا", "تا")
    if case == "second_partial":
        original += "\nنویسنده — کارگاه الف — ۲ تا ۹"
    if case == "other_course":
        original = original.replace(HEADING, "دوره‌های آموزشی")
    if case == "two_headings":
        original += "\nسوابق کاری"
    if case == "extra_year":
        original += "\nسال ۱۴۰۳"
    if case == "mixed_layout":
        original = original.replace("—", "|", 1)
    if case == "another_incomplete_entry":
        original += "\nمدیر - خدمات غرب - ۱"
    name = {"employer_is_name": COMPANY, "role_is_name": TITLE}.get(case, "غزل بهشتی")
    doc = _document(original, name=name)
    if case == "other_document":
        doc.method = "text"
    if case == "manual":
        doc.fields["experience"] = ParsedField(value=[], confidence=1, source="manual")
    source = doc.model_dump()
    calls: list[str] = []

    def read(pixels: bytes, mode: str) -> str:
        calls.append(mode)
        if case == "conflicting_calendar":
            return confirmation.replace("۱۳۹۶ تا ۱۴۰۱", "۱۹۹۶ تا ۲۰۰۱")
        if mode == "6":
            return confirmation
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        return {
            "blank": "",
            "unresolved": original,
            "different_period": confirmation.replace("۱۴۰۱", "۱۴۰۲"),
            "different_company": confirmation.replace(COMPANY, "مهندسی پارس"),
            "different_title": confirmation.replace(TITLE, "تحلیلگر داده"),
            "changed_order": confirmation.replace("۱۳۹۶ تا ۱۴۰۱", "۱۴۰۱ تا ۱۳۹۶"),
            "changed_columns": confirmation.replace("—", "|"),
            "changed_section": confirmation.replace(HEADING, "تحصیلات"),
            "new_employer": confirmation + "\nکارفرما: مهندسی پارس",
            "repeated_entry": confirmation + "\n" + confirmation,
            "different_script": confirmation.replace(TITLE, "Support engineer"),
        }.get(case, confirmation)

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _bitmap())
    assert len(calls) <= 2
    assert result.model_dump() == doc.model_dump() == source


@pytest.mark.parametrize("delimiter", ["۰", "*", "◎", "©"])
@pytest.mark.parametrize(
    "case",
    [
        "same",
        "variant",
        "missing",
        "misaligned",
        "extra",
        "number",
        "noncircular",
        "bad_heading",
        "member",
        "another_job",
        "two_dates",
        "wrong_anchors",
        "manual",
        "native",
        "unreadable",
        "different_year",
        "different_crop",
        "unrelated",
        "role",
        "employer",
        "multiline",
        "bad_ocr",
        "timeout",
    ],
)
def test_preserve_dates_first_when_the_two_printed_dots_look_like_digits(
    delimiter: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fragment = "۲" if case == "wrong_anchors" else "۱"
    separator = "12" if case == "number" else delimiter
    row = f"{fragment} تا ۱۴۰۱ {separator} {COMPANY} {delimiter} {TITLE}"
    page = f"اطلاعات فردی\n{HEADING}\n{row}\nمهارت‌ها"
    if case == "bad_heading":
        page = page.replace(HEADING, "تحصیلات")
    if case == "another_job":
        page = page.replace("مهارت‌ها", "سمت: مدیر\nمهارت‌ها")
    if case == "two_dates":
        page += "\n۱۳۹۵"
    source = _document(page, COMPANY if case == "member" else "غزل بهشتی")
    if case == "native":
        source.method = "text"
    if case == "manual":
        source.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    before = source.model_dump()
    printed = Image.new("L", (880, 530), 255)
    pen = ImageDraw.Draw(printed)
    font_dir = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
    font = ImageFont.truetype(font_dir / "Sora-Latin.woff2", 32)
    for i in (0, 1, 3):
        pen.rectangle((645, 48 + i * 62, 831, 72 + i * 62), fill=0)
    top = 172
    pen.rectangle((85, top, 268, top + 28), fill=0)
    pen.rectangle((329, top, 454, top + 28), fill=0)
    if case == "extra":
        pen.ellipse((45, top + 9, 51, top + 15), fill=0)
    if case != "missing":
        y = top + 17 if case == "misaligned" else top + 9
        if case == "noncircular":
            pen.rectangle((292, top, 299, top + 28), fill=0)
        else:
            pen.ellipse((292, y, 298, y + 6), fill=0)
    pen.ellipse((494, top + 9, 500, top + 15), fill=0)
    pen.text((548, top + 25), "1401-1396", font=font, anchor="ls", fill=0)
    fresh = row.replace(f" {delimiter} {TITLE}", f" * {TITLE}") if case == "variant" else row
    readings = []

    def read(_: bytes, mode: str) -> str:
        readings.append(mode)
        if case == "different_crop":
            return page.replace(TITLE, "مهندس برق")
        return page.replace(row, fresh)

    def verify(data: bytes, language: str, mode: str) -> bytes:
        readings.append(mode)
        if language == "eng":
            return b"1401 - 1395" if case == "different_year" else b"1401 - 1396"
        if mode == "6":
            return ("1901 - 1909" if case == "unrelated" else fresh).encode()
        assert mode == "8"
        with Image.open(io.BytesIO(data)) as image:
            title = image.width > 340
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if case == "multiline":
            return f"{TITLE}\n{COMPANY}".encode()
        if case == "bad_ocr":
            return b"x" * 2401
        if case == "unreadable":
            return b""
        if title:
            return ("مدیر دفتر" if case == "role" else TITLE).encode()
        return ("برق شرق" if case == "employer" else COMPANY).encode()

    exists = Path.is_file
    monkeypatch.setattr(
        Path, "is_file", lambda path: path == Path("/usr/bin/tesseract") or exists(path)
    )
    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(reader, "read_png", verify)
    monkeypatch.setattr(reader, "image_contacts", lambda source, _: source)
    result = reader.image_resume(source, reader._image_bytes(printed))
    assert source.model_dump() == before
    assert len(readings) <= 6
    if case in {"same", "variant"}:
        field = result.fields["experience"]
        assert field.value == [JOB]
        assert field.source == "ocr-layout"
        assert field.confidence <= 0.45
        assert result.fields["name"] == source.fields["name"]
        assert result.pages == source.pages
    else:
        assert result == source
