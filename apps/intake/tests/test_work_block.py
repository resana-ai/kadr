import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as reader
from kadr_intake import printed_years as visual
from kadr_intake import work_block
from kadr_intake.resume_fields import resume_fields
from kadr_intake.work_block import locate_work_block

TITLE = "مترجم فنی"
COMPANY = "صنایع آسمان"
HEADING = "پیشینه کاری"
DATES = "۱۳۹۸ تا ۱۴۰۳"
BLOCK = f"{HEADING}\nسمت: {TITLE}\nکارفرما: {COMPANY}\nدوره خدمت: {DATES}"
PAGE = f"راه ارتباط\nنشانی دفتر\n{BLOCK}\nمهارت‌ها\nزبان آلمانی"
DAMAGED = PAGE.replace("سمت:", "نامشخص:")
JOB = {"title": TITLE, "company": COMPANY, "from": "1398", "to": "1403"}


def _document(page: str) -> ParsedDocument:
    return ParsedDocument(
        method="ocr",
        document_id="job",
        pages=[page],
        fields={"name": ParsedField(value="مهتاب وثوق", confidence=1, source="manual")},
        status="parsed",
    )


def _scan(sidebar: str = "") -> bytes:
    page = Image.new("L", (960, 600), 255)
    pen = ImageDraw.Draw(page)
    pen.rectangle((20, 20, 920, 60), fill=25)
    left, right = {"right": (20, 590), "left": (350, 920)}.get(sidebar, (20, 920))
    for index in range(1, 8):
        top = 20 + 70 * index
        pen.rectangle((left + (index % 2) * 60, top, right, top + 24), fill=35)
        if sidebar:
            a, b = (720, 920) if sidebar == "right" else (20, 220)
            pen.rectangle((a, top, b, top + 18), fill=90)
    return reader._image_bytes(page)


@pytest.mark.parametrize("sidebar", ["", "left", "right"])
@pytest.mark.parametrize(
    "page",
    [
        DAMAGED,
        DAMAGED.replace(HEADING, "ناخوانا"),
        DAMAGED.replace(DATES, "۱۳۹ تا ۰۳"),
        PAGE.replace(DATES, "۱۳۹ تا ۴۰۳"),
        DAMAGED.replace("دوره خدمت:", "دوره خدمت∶"),
    ],
)
def test_read_a_labeled_position_twice_against_original_evidence(
    sidebar: str, page: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _document(page)
    before = source.model_dump()
    assert "experience" not in resume_fields(source)
    modes = []

    def read(pixels: bytes, mode: str) -> str:
        modes.append(mode)
        with Image.open(io.BytesIO(pixels)) as image:
            assert image.width * image.height <= 1600000
            assert image.width == (603 if sidebar else 933)
            if sidebar:
                assert 90 not in set(image.tobytes())
        return BLOCK

    monkeypatch.setattr(reader, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(source, _scan(sidebar))
    assert modes == ["6", "11"]
    assert source.model_dump() == before
    assert result.pages == source.pages
    assert result.fields["name"] == source.fields["name"]
    assert result.fields["experience"].value == [JOB]
    assert result.fields["experience"].source == "ocr-layout"
    assert result.fields["experience"].confidence <= 0.45


@pytest.mark.parametrize(
    "page",
    [
        PAGE.replace(HEADING, "تحصیلات"),
        PAGE.replace(HEADING, HEADING + "\nسابقه کار"),
        PAGE.replace(DATES, "۱۳۹۹ تا ۱۴۰۰ و ۱۴۰۱ تا ۱۴۰۳"),
        PAGE.replace(DATES, "۱۲۹۹ تا ۱۴۰۲"),
        PAGE.replace(DATES, "۹ تا ۰۳"),
        PAGE.replace(DATES, "چند سال"),
        PAGE + "\nعنوان شغلی: طراح",
        PAGE + "\nکارفرما: صنایع دیگر",
        PAGE + "\n۲۰۰۱",
        PAGE + "\n" + "الف" * 150,
        PAGE + "\nمتن" * 201,
        PAGE.replace("کارفرما", "حوزه").replace("سمت", "توضیح"),
    ],
)
def test_no_unscoped_or_competing_history(page: str) -> None:
    assert locate_work_block(page) is None


@pytest.mark.parametrize(
    "prefix", ["تلفن همراه:", "موبایل: ۰۹۰۰۰۰۰۰۰۰۰", "email: editor@example.test"]
)
@pytest.mark.parametrize(
    "case", ["same", "order", "label", "employer", "extra", "role", "period", "calendar"]
)
def test_sidebar_needs_a_complete_original_and_a_matching_sparse_read(
    prefix: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = (
        f"مهتاب وثوق\nاطلاعات تماس {HEADING}\n{prefix} سمت: {TITLE}\n"
        f"۰۹۰۰۰۰۰۰۰۰۰\nresume@example.test کارفرما: {COMPANY}\nدوره خدمت: {DATES}\n"
        "مهارت‌ها\nزبان آلمانی"
    )
    doc = _document(page)
    before = doc.model_dump()
    assert "experience" not in resume_fields(doc)
    modes = []

    def read(_: bytes, mode: str) -> str:
        modes.append(mode)
        return {
            "order": BLOCK.replace(DATES, "۱۴۰۳ تا ۱۳۹۸"),
            "label": BLOCK.replace("سمت", "عنوان شغلی"),
            "employer": BLOCK.replace(COMPANY, "گروه باران"),
            "extra": BLOCK + "\nنقش: فروشنده",
            "role": BLOCK.replace(TITLE, "مدیر داخلی"),
            "period": BLOCK.replace("۱۳۹۸", "۱۳۹۹"),
            "calendar": BLOCK.replace(DATES, "2019 تا 2024"),
        }.get(case, BLOCK)

    monkeypatch.setattr(reader, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _scan("right"))
    assert modes == ["11"]
    assert doc.model_dump() == before
    if case == "same":
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].confidence <= 0.45
        assert result.pages == doc.pages
    else:
        assert result == doc


@pytest.mark.parametrize("prefix", ["تحصیلات:", "نقش: کارشناس", "ایمیل: متن", "تلفن: ۱۳۹۸ - ۱۴۰۳"])
def test_sidebar_cannot_hide_ambiguous_adjacent_content(prefix: str) -> None:
    assert locate_work_block(PAGE.replace("سمت:", prefix + " سمت:")) is None


@pytest.mark.parametrize(
    "case",
    [
        "other_heading",
        "education",
        "two_roles",
        "new_company",
        "new_role",
        "no_role_value",
        "applicant",
        "dates",
        "partial",
        "unknown_period",
        "conflicting_range",
        "second_dates",
        "second_role",
        "second_empty",
        "timeout",
        "supplied",
        "complete",
        "blank",
        "text",
    ],
)
def test_unverified_or_unneeded_crop_keeps_the_original(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = {
        "complete": PAGE,
        "no_role_value": DAMAGED.replace(TITLE, "ناخوانا"),
        "conflicting_range": DAMAGED.replace(DATES, "۱۹۸ تا ۰۳"),
    }.get(case, DAMAGED)
    doc = _document(page)
    if case == "text":
        doc.method = "text"
    if case == "supplied":
        doc.fields["experience"] = ParsedField(value=[], confidence=1, source="manual")
    before = doc.model_dump()
    modes = []

    def read(_: bytes, mode: str) -> str:
        modes.append(mode)
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            return {
                "second_dates": BLOCK.replace("۱۳۹۸", "۱۳۹۷"),
                "second_role": BLOCK.replace(TITLE, "نویسنده"),
                "second_empty": "",
            }.get(case, BLOCK)
        return {
            "other_heading": BLOCK.replace(HEADING, "سوابق شغلی"),
            "education": BLOCK.replace(HEADING, "تحصیلات"),
            "two_roles": BLOCK + "\nنقش: خبرنگار",
            "new_company": BLOCK.replace(COMPANY, "انجمن هنر"),
            "new_role": BLOCK.replace(TITLE, "نویسنده"),
            "applicant": BLOCK.replace(TITLE, "مهتاب وثوق"),
            "dates": BLOCK.replace("۱۴۰۳", "۱۴۰۲"),
            "partial": BLOCK.replace("۱۳۹۸", "۹۸"),
            "unknown_period": BLOCK.replace("دوره خدمت", "توضیحات"),
        }.get(case, BLOCK)

    monkeypatch.setattr(reader, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    raw = reader._image_bytes(Image.new("L", (840, 600), 255)) if case == "blank" else _scan()
    result = reader.image_resume(doc, raw)
    assert result.model_dump() == before
    if case in {"supplied", "complete", "blank", "text"}:
        assert not modes
    elif case.startswith("second_") or case == "timeout":
        assert modes == ["6", "11"]
    else:
        assert modes == ["6"]


@pytest.mark.parametrize("case", ["single", "repeated", "two", "cross_era", "blank", "short"])
def test_printed_interval_requires_one_clear_band_in_both_masks(case: str) -> None:
    source = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
    font = ImageFont.truetype(source / "Sora-Latin.woff2", 32)
    page = Image.new("L", (900, 450), 255)
    draw = ImageDraw.Draw(page)
    dates = {"short": "1401-139", "cross_era": "2020-1396"}.get(case, "1401-1396")
    if case != "blank":
        draw.text((80, 85), dates, font=font, fill=0)
    if case in {"repeated", "two"}:
        draw.text((80, 180), dates if case == "repeated" else "1401-1398", font=font, fill=0)
    seen = visual.printed_years(page)
    if case == "single":
        assert seen
        assert seen[1] == ("1396", "1401")
        assert seen[0].height <= 75
    else:
        assert seen is None


@pytest.mark.parametrize(
    "case",
    [
        "same",
        "restored",
        "fragment",
        "error",
        "wrong_row",
        "other_year",
        "partial",
        "other_label",
        "other_calendar",
        "two_records",
        "mixed",
        "valid_conflict",
        "verified",
        "handwritten",
        "timeout",
    ],
)
def test_out_of_range_years_need_printed_evidence_and_same_field(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = {
        "valid_conflict": "۱۳۹۹ تا ۱۵۰۳",
        "mixed": "۲۰۱۹ تا ۱۴۰۳",
        "error": "۱۲۹۷ تا ۱۵۰۳",
        "fragment": "۱۲ تا ۱۵۰۳",
        "verified": DATES,
    }.get(case, "۱۲۹۸ تا ۱۵۰۳")
    doc = _document(PAGE.replace(DATES, original))
    if case == "handwritten":
        doc.fields["experience"] = ParsedField(value=[], confidence=1, source="manual")
    if case == "two_records":
        doc.pages[0] += "\n" + BLOCK
    before = doc.model_dump()
    calls = []

    def printed(gray: Image.Image) -> tuple[Image.Image, tuple[str, str]]:
        calls.append("glyphs")
        return gray.crop((0, 0, 320, 24)), ("1398", "1403")

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        return {
            "wrong_row": "عنوان دوره: آموزش تاریخ",
            "other_label": "سال‌های خدمت: " + DATES,
            "other_year": "دوره خدمت: ۱۳۹۹ تا ۱۴۰۳",
            "other_calendar": "دوره خدمت: 2019 تا 2022",
            "partial": "دوره خدمت: ۱۳۹۸ تا ۱۴۰",
            "same": "دوره خدمت: " + original,
        }.get(case, "دوره خدمت: " + DATES)

    monkeypatch.setattr(reader, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(work_block, "printed_years", printed)
    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _scan())
    assert doc.model_dump() == before
    if case in {"same", "restored"}:
        assert calls == ["glyphs", "7"]
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].confidence <= 0.4
    else:
        assert result == doc
