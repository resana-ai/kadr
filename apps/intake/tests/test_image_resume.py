import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as recovery

ORIGINAL = "سوابق کاری\nکارشناس خرید | aaa سپید | ۱۳۹۱ تا ۱۳۹۴"
JOB = {"title": "کارشناس خرید", "company": "آوای سپید", "from": "1391", "to": "1394"}


def _document() -> ParsedDocument:
    return ParsedDocument(
        document_id="one",
        method="ocr",
        status="parsed",
        pages=[ORIGINAL],
        fields={"email": ParsedField(value="demo@example.org", confidence=1, source="manual")},
    )


def _png() -> bytes:
    im = Image.new("L", (100, 100), 255)
    ImageDraw.Draw(im).rectangle([8, 12, 64, 72], fill=0)
    stream = io.BytesIO()
    im.save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize(
    "condition",
    ["agree", "mixed", "conflict", "error", "no_match", "manual", "supplied", "pages", "method"],
)
def test_ocr_layout_must_confirm_two_readings_without_altering_any_source(
    condition: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    if condition in {"manual", "supplied"}:
        doc.fields["experience"] = ParsedField(value=[], confidence=1, source=condition)
    if condition == "pages":
        doc.pages.append(ORIGINAL)
    if condition == "method":
        doc.method = "text"
    calls = []

    def read(_: ParsedDocument, pixels: bytes, mode: str) -> dict[str, str] | None:
        assert pixels[:8] == b"\x89PNG\r\n\x1a\n"
        calls.append(mode)
        if condition == "error":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if condition == "no_match":
            return None
        if condition == "mixed" or (condition == "conflict" and mode == "11"):
            return {**JOB, "company": "آوای نور"}
        return JOB

    monkeypatch.setattr(recovery, "_read_job", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    snapshot = doc.model_dump()
    changed = recovery.image_resume(doc, _png())
    assert doc.model_dump() == snapshot
    assert changed.pages == doc.pages
    if condition == "agree":
        assert calls == ["6", "11"]
        assert changed.fields["experience"].value == [JOB]
        assert changed.fields["experience"].confidence < 0.7
        assert changed.fields["email"] == doc.fields["email"]
    else:
        assert changed == doc
        if condition in {"manual", "supplied", "pages", "method"}:
            assert not calls


def test_work_evidence_must_retain_confirmed_dates_employer_or_role() -> None:
    assert recovery._consistent(None, JOB, "کارفرما: آوای سپید\nمدت اشتغال: ۱۳۹۱ تا ۱۳۹۴")
    for page in [
        "آوای سپید ۱۳۹۱",
        "آوای سپید ۱۳۹۱ تا ۱۳۹۳",
        "موج ۱۳۹۱ تا ۱۳۹۴",
        "آوای سپید ۱۳۹۱ تا ۱۳۹۴ و ۱۳۹۵",
    ]:
        assert not recovery._consistent(None, JOB, page)
    for original in [
        {**JOB, "company": "عصر سپید"},
        {**JOB, "company": "abc سپید", "to": "1395"},
        {**JOB, "company": "abc سپید", "title": "ارشد خرید"},
        {**JOB, "company": "API سپید"},
        {**JOB, "company": "abc"},
    ]:
        assert not recovery._consistent(original, JOB, ORIGINAL)


@pytest.mark.parametrize(
    ("heading", "accepted"),
    [
        ("تجربه کاری", True),
        ("تجربیات شغلی:", True),
        ("تجربه‌های کاری", True),
        ("Work experience", True),
        ("تجربه آموزشی", False),
        ("تحصیلات", False),
        ("تجربه کاری\nآموزش", False),
        ("تجربه کاری\nمهارت‌ها", False),
        ("درباره تجربه کاری", False),
    ],
)
def test_exact_work_heading_allows_two_ocr_confirmations_only_inside_its_section(
    heading: str, *, accepted: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    doc.pages = [heading + "\nکارشناس خرید آوای سپید ۱۳۹۱ تا ۱۳۹۴"]
    calls = []

    def read_job(_: ParsedDocument, pixels: bytes, mode: str) -> dict[str, str]:
        calls.append(mode)
        return JOB

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read_job", read_job)
    monkeypatch.setattr(recovery, "_header_name", lambda *_: pytest.fail("unrelated name OCR"))
    updated = recovery.image_resume(doc, _png())
    assert updated.pages == doc.pages
    if accepted:
        assert calls == ["6", "11"]
        assert updated.fields["experience"].value == [JOB]
        assert updated.fields["experience"].confidence < 0.7
        assert updated.fields["email"] == doc.fields["email"]
    else:
        assert not calls
        assert updated == doc


def _header_png(enlarged: bool = True) -> bytes:
    im = Image.new("L", (580, 990), 255)
    paint = ImageDraw.Draw(im)
    paint.rectangle((180, 18, 548, 58 if enlarged else 38), fill=0)
    paint.rectangle((298, 110, 548, 131), fill=0)
    stream = io.BytesIO()
    im.save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize("label", ["کارفرما: آوای سپید", "سمت: مهندس فروش"])
@pytest.mark.parametrize(
    "case",
    [
        "explicit",
        "retained_year",
        "retained_year_no_label",
        "retained_year_competing_name",
        "blank_second",
        "blank_first",
        "wrong_first",
        "wrong_alternate",
        "different_name",
        "new_label",
        "no_label",
        "no_contact",
        "education",
        "interruption",
        "no_period",
        "other_name",
        "second_person",
        "duplicate_header",
        "same_as_work",
        "manual",
        "timeout",
    ],
)
def test_labelled_header_when_a_damaged_year_prevents_job_recovery(
    label: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    title = "تحصیلات" if case == "education" else "تجربه کاری"
    period = "بازه زمانی: ۱۳ تا ۱۴"
    rows = ["ناخوانا", title, label, period]
    if case.startswith("retained_year"):
        rows = ["ناخوانا", "سوابق کاری", label, "۱۳۹۰ تا ۱۴"]
    if case == "retained_year_competing_name":
        rows.append("طرف قرارداد: پریا جمشیدی")
    if case == "no_period":
        rows[-1] = "اطلاعات تکمیلی"
    if case == "interruption":
        rows.insert(2, "پروژه‌ها")
    if case == "duplicate_header":
        rows.append("تجربه کاری")
    if case == "no_contact":
        doc.fields = {}
    if case == "manual":
        doc.fields["name"] = ParsedField(value="آرین آذر", source="manual", confidence=1)
    if case == "other_name":
        rows.extend(["نام کامل: سپیده آذر", "نام: پریا جمشیدی"])
    if case == "second_person":
        rows.append("طرف قرارداد: پریا جمشیدی")
    doc.pages = ["\n".join(rows)]
    before = doc.model_dump()
    calls: list[str] = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        if case == "blank_first" and mode == "7":
            return ""
        if case == "wrong_first" and mode == "7":
            return "نام: نیلوفر دانش"
        if case in {"blank_second", "wrong_alternate", "timeout"} and mode == "6":
            return ""
        if case == "wrong_alternate" and mode == "8":
            return "نام: نیلوفر دانش"
        if case == "timeout" and mode == "13":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if case == "different_name" and mode == "6":
            return "نام: نرگس داوری"
        if case == "new_label" and mode == "6":
            return "نام کامل: پریا جمشیدی"
        if case == "same_as_work":
            return "نام: " + label.partition(": ")[-1]
        if case in {"no_label", "retained_year_no_label"}:
            return "پریا جمشیدی"
        return "نام: پریا جمشیدی"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    result = recovery.image_resume(doc, _header_png())
    assert doc.model_dump() == before
    assert result.pages == doc.pages
    assert len(calls) <= 4
    if case in {"explicit", "blank_first", "blank_second", "retained_year"}:
        assert result.fields["name"].value == "پریا جمشیدی"
        assert result.fields["name"].source == "ocr-header"
        assert result.fields["name"].confidence <= 0.5
        assert {k: v for k, v in result.fields.items() if k != "name"} == doc.fields
    else:
        assert result == doc


@pytest.mark.parametrize(
    "case",
    [
        "matches",
        "empty_first",
        "different",
        "title",
        "company",
        "manual",
        "text",
        "untitled",
        "unclear",
        "no_contact",
        "no_header",
        "too_small",
        "timeout",
        "another_role",
    ],
)
def test_name_recognition_requires_a_distinct_header_and_two_readings(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    role = "کارشناس خرید"
    original = "آرزو نیکنام"
    current = "درباره من"
    if case == "no_header":
        current = "مدارک"
    if case == "untitled":
        current = role
    if case == "text":
        doc.method = "text"
    if case == "manual":
        doc.fields["name"] = ParsedField(value="حامد کریمی", confidence=1, source="manual")
    if case == "no_contact":
        doc.fields = {}
    doc.pages = [current + "\nسوابق کاری\n" + role + " | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"]
    calls = []

    def read(data: bytes, mode: str) -> str:
        calls.append(mode)
        assert data.startswith(b"\x89PNG")
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if case == "empty_first" and mode == "7":
            return ""
        if case == "different" and mode == "6":
            return "آرزو نیا"
        if case == "title":
            return role
        if case == "company":
            return "آوای سپید"
        if case == "another_role":
            return "پژوهشگر شبکه"
        if case == "unclear":
            return "abc نیکنام"
        return original

    monkeypatch.setattr(recovery, "_read", read)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    snapshot = doc.model_dump()
    result = recovery.image_resume(doc, _header_png(case != "too_small"))
    assert doc.model_dump() == snapshot
    assert doc.pages == result.pages
    if case in {"matches", "empty_first", "untitled"}:
        assert calls == (["7", "13", "8"] if case == "empty_first" else ["7", "6"])
        assert result.fields["name"].value == original
        assert result.fields["name"].source == "ocr-header"
        assert result.fields["name"].confidence < 0.7
    else:
        assert result == doc
        if case in {"too_small", "text", "manual", "no_contact"}:
            assert not calls


@pytest.mark.parametrize(
    ("native", "scaled", "ok"),
    [
        ([None], [JOB, JOB], True),
        ([JOB, None], [JOB, None], True),
        ([JOB, None], [None, JOB], True),
        ([None], [JOB, None], False),
        ([None], [JOB, {**JOB, "to": "1395"}], False),
        ([JOB, None], [JOB, {**JOB, "to": "1395"}], False),
        ([JOB, {**JOB, "company": "آوای سپید نو"}], [JOB, JOB], False),
        ([None], [{**JOB, "from": "1387"}] * 2, False),
        ([None], [{**JOB, "company": "شرکت نور"}] * 2, False),
    ],
)
def test_layout_retry_needs_agreement_without_competing_evidence(
    monkeypatch: pytest.MonkeyPatch,
    native: list[dict[str, str] | None],
    scaled: list[dict[str, str] | None],
    ok: bool,
) -> None:
    doc = _document()
    source = recovery._single_job(doc)
    assert source
    gray = Image.new("L", (120, 160), 0)
    calls: list[tuple[int, str]] = []

    def read(_: ParsedDocument, pixels: bytes, mode: str) -> dict[str, str] | None:
        with Image.open(io.BytesIO(pixels)) as view:
            width = view.width
        calls.append((width, mode))
        return (native if width == 160 else scaled)[0 if mode == "6" else 1]

    monkeypatch.setattr(recovery, "_read_job", read)
    field = recovery._history(gray, doc, source, ORIGINAL)
    assert len(calls) <= 4
    if ok:
        assert field
        assert field.value == [JOB]
        assert field.confidence < 0.7
        assert field.source == "ocr-layout"
        assert any(width > 160 for width, _ in calls)
    else:
        assert field is None


def test_layout_retry_limits_enlarged_pixels_and_preserves_valid_native_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = _document()
    calls = []

    def read(_: ParsedDocument, pixels: bytes, mode: str) -> None:
        with Image.open(io.BytesIO(pixels)) as view:
            calls.append(view.size)

    monkeypatch.setattr(recovery, "_read_job", read)
    image = Image.new("L", (1450, 1600), 0)
    assert recovery._history(image, doc, None, ORIGINAL) is None
    assert calls == [(1490, 1640)]


@pytest.mark.parametrize(
    ("heading", "row", "recoverable"),
    [
        ("سوابف کاری", "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", True),
        ("سوابغ شغلی", "کارشناس خرید در آوای سپید از ۱۳۹۱ تا ۱۳۹۴", True),
        ("abc حرفه‌ای", "کارشناس خرید | aaa سپید | ۱۳۹۱ تا ۱۳۹۴", True),
        ("آموزش حرفه‌ای", "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("آموزش کاری", "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "کارشناس فروش | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "کارشناس خرید ارشد | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "کارشناس خرید | صنایع آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "کارشناس خرید | آوای سپید | ۱۳۹۰ تا ۱۳۹۴", False),
        ("سوابف کاری", "آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "تحصیلات\nکارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
        ("سوابف کاری", "ت" * 400 + "\nکارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴", False),
    ],
)
def test_damaged_heading_requires_visible_employer_role_period_and_layout_confirmation(
    heading: str, row: str, *, recoverable: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    doc.pages = [heading + "\n" + row]
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read_job", lambda *_: JOB)
    resolved = recovery.image_resume(doc, _png())
    if recoverable:
        assert resolved.fields["experience"].value == [JOB]
        assert resolved.fields["experience"].source == "ocr-layout"
    else:
        assert resolved == doc
    assert doc.pages == [heading + "\n" + row]


@pytest.mark.parametrize("dates", ["۱۳۹۱ تا ۱۳۹۴", "۱۳۹۴ – ۱۳۹۱"])
def test_scanned_rtl_date_first_needs_both_fields_on_the_same_row(dates: str) -> None:
    row = f"{dates}  آوای سپید  کارشناس خرید"
    assert recovery._consistent(None, JOB, "سوابق کاری\n" + row)
    for text in (
        f"{dates} آوای سپید",
        f"{dates} آوای سپید\nکارشناس خرید",
        f"{dates} سازمان دیگر کارشناس خرید",
        f"{dates} آوای سپید کارشناس حسابداری",
        f"{dates} آوای سپید کارشناس خرید ۱۳۹۵",
        f"{dates} آوای سپید کارشناس خرید ارشد",
        "۱۳۹۱ و ۱۳۹۴ آوای سپید کارشناس خرید",
    ):
        assert not recovery._consistent(None, JOB, "سوابق کاری\n" + text)


def test_a_header_timeout_does_not_discard_confirmed_employment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = _document()

    def timeout(*args: object, require_label: bool = False) -> None:
        raise subprocess.TimeoutExpired("tesseract", 2)

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_header_name", timeout)
    monkeypatch.setattr(recovery, "_read_job", lambda *_: JOB)
    result = recovery.image_resume(doc, _png())
    assert result.fields["experience"].value == [JOB]
    assert result.fields["experience"].confidence < 0.7
    assert "name" not in result.fields
    assert result.pages == doc.pages
    assert "experience" not in doc.fields


@pytest.mark.parametrize(
    ("first", "second", "accepted"),
    [
        ("سوابق کاری", "سوابقق کاری", True),
        ("سواب کاری", "سوابق کاری", True),
        ("آموزش کاری", "آموزش کاری", False),
        ("سواب آموزشی", "سواب آموزشی", False),
        ("سوابقق کاری", "تحصیلات", False),
    ],
)
def test_independent_scan_readings_with_a_dropped_or_doubled_heading_letter(
    first: str, second: str, *, accepted: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    row = "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"
    doc.pages = ["سوابقق کاری\n" + row]
    readings = []

    def read(image: bytes, mode: str) -> str:
        readings.append(mode)
        return (first if len(readings) == 1 else second) + "\n" + row

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    snapshot = doc.model_dump()
    updated = recovery.image_resume(doc, _png())
    if accepted:
        assert readings == ["6", "11"]
        assert updated.fields["experience"].value == [JOB]
        assert updated.fields["experience"].source == "ocr-layout"
        assert updated.fields["experience"].confidence < 0.7
    else:
        assert "experience" not in updated.fields
    assert snapshot == doc.model_dump()
    assert updated.pages == doc.pages


@pytest.mark.parametrize(
    "row",
    [
        "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴\nسال ۱۴۰۲",
        "کارشناس خرید | آوای سپید",
        "تحصیلات\nکارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴",
        "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴\nسوابق کاری\nطراح | موج | ۱۳۹۲ تا ۱۳۹۵\nمدرس | شب | ۱۳۹۷ تا ۱۴۰۱",
    ],
)
def test_an_approximate_scan_heading_cannot_resolve_conflicting_rows(
    row: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recovery, "_read", lambda *_: "سوابقق کاری\n" + row)
    assert recovery._read_job(_document(), _png(), "6") is None


@pytest.mark.parametrize(
    "case",
    [
        "aligned",
        "earlier_line_missing",
        "missing_label",
        "conflicting_roles",
        "conflicting_employer",
        "wrong_dates",
        "different_heading",
        "different_section_role",
        "two_companies",
        "supplied",
        "timeout",
    ],
)
def test_recover_only_a_labelled_role_between_known_heading_and_employer(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    text = "سوابق کاری\nکارفرما: آوای سپید\nمدت اشتغال: ۱۳۹۱ تا ۱۳۹۴"
    doc.pages = [text]
    if case == "two_companies":
        doc.pages[0] += "\nکارفرما: شرق"
    if case == "supplied":
        doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    doc.fields["name"] = ParsedField(value="نوشین مقدم", source="manual", confidence=1)
    before = doc.model_dump()
    bitmap = Image.new("L", (300, 450), 255)
    paint = ImageDraw.Draw(bitmap)
    lines = 5 if case == "earlier_line_missing" else 4
    for i in range(lines):
        paint.rectangle((20, 50 * i + 20, 210, 50 * i + 44), fill=0)
    calls = []

    def read(_data: bytes, mode: str) -> str:
        calls.append(mode)
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if mode == "6":
            if case == "earlier_line_missing" and len(calls) == 1:
                return "درباره من\nسوابق کاری"
            if case == "wrong_dates":
                return text.replace("۱۳۹۴", "۱۳۹۵")
            if case == "different_heading":
                return text.replace("سوابق کاری", "تحصیلات")
            if case == "conflicting_employer":
                return text.replace("آوای سپید", "موج نو")
            if case == "different_section_role":
                return text.replace("\nکارفرما", "\nنقش: آموزگار\nکارفرما")
            return text
        if mode != "13":
            return ""
        if case == "missing_label":
            return "کارشناس خرید"
        if case == "conflicting_roles" and calls.count("13") == 2:
            return "نقش: کارشناس فروش"
        return "نقش: کارشناس خرید"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    changed = recovery.image_resume(doc, recovery._image_bytes(bitmap))
    assert doc.model_dump() == before
    assert doc.pages == changed.pages
    assert doc.fields["name"] == changed.fields["name"]
    assert doc.fields["email"] == changed.fields["email"]
    assert len(calls) <= 4
    if case in {"aligned", "earlier_line_missing"}:
        assert calls[-2:] == ["13", "13"]
        assert changed.fields["experience"].value == [JOB]
        assert changed.fields["experience"].source == "ocr-layout"
        assert changed.fields["experience"].confidence < 0.7
    else:
        assert changed == doc


@pytest.mark.parametrize(
    ("heading", "case", "accepted"),
    [
        ("ame کاری", "agreement", True),
        ("تجریه کاری", "agreement", True),
        ("OOo شغلی", "agreement", True),
        ("آموزش کاری", "agreement", False),
        ("پروژه‌ها", "agreement", False),
        ("training کاری", "agreement", False),
        ("ame کاری", "unconfirmed", False),
        ("ame کاری", "mixed_scope", False),
        ("ame کاری", "wrong_heading", False),
        ("ame کاری", "conflict", False),
        ("ame کاری", "wrong_date", False),
        ("ame کاری", "extra_year", False),
        ("ame کاری", "timeout", False),
        ("ame کاری", "second_row", False),
    ],
)
def test_damaged_work_heading_needs_two_exact_scoped_readings(
    heading: str, case: str, *, accepted: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"
    doc = _document()
    doc.pages = [f"{heading}\n{row}" + ("\nسال ۱۳۹۰" if case == "extra_year" else "")]
    calls: list[str] = []

    def read(_: bytes, mode: str) -> str:
        calls.append(mode)
        prefix = "سوابق کاری" if heading.endswith("کاری") else "سوابق شغلی"
        if mode == "11":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 1)
            if case == "unconfirmed":
                return row
            if case == "mixed_scope":
                return f"{prefix}\nتحصیلات\n{row}"
            if case == "wrong_heading":
                return f"تجربه کاری\n{row}"
            if case == "conflict":
                return prefix + "\n" + row.replace("خرید", "فروش")
            if case == "wrong_date":
                return prefix + "\n" + row.replace("۱۳۹۱", "۱۳۹۰")
            if case == "second_row":
                return f"{prefix}\n{row}\n{row}"
        return f"{prefix}\n{row}"

    before = doc.model_dump()
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    result = recovery.image_resume(doc, _png())
    if accepted:
        assert calls == ["6", "11"]
        assert result.fields["experience"].value == [JOB]
        assert result.fields["experience"].source == "ocr-layout"
        assert result.fields["experience"].confidence <= 0.5
    else:
        assert "experience" not in result.fields
    assert doc.model_dump() == before


@pytest.mark.parametrize(
    "case",
    [
        "employer_first",
        "employer_first_missing_line",
        "shifted_band",
        "isolated_date_disagrees",
        "isolated_date_unreadable",
        "multiple_sections",
        "role_missing_label",
        "ambiguous_employer",
        "second_employer",
        "employer_disagrees",
        "dates_disagree",
        "title_disagrees",
        "conflicting_order",
        "different_section",
        "different_job",
        "year_elsewhere",
        "non_role",
        "same_title_company",
        "manual",
        "slow",
    ],
)
def test_an_employer_followed_by_a_dropped_role(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _document()
    heading = "تجربه کاری"
    employer = "سازمان: آوای سپید"
    title = "نقش: کارشناس خرید"
    dates = "زمان: ۱۳۹۱ تا ۱۳۹۴"
    section = [heading, employer, dates]
    if case == "second_employer":
        section.append("کارفرما: بهار")
    if case == "multiple_sections":
        section.append("سوابق کاری")
    if case == "shifted_band":
        section.append("مهارت‌ها")
    if case == "year_elsewhere":
        section.append("سال ۱۴۰۳")
    doc.pages = ["\n".join(section)]
    doc.fields["name"] = ParsedField(value="آزاده حیدری", source="manual", confidence=1)
    if case == "manual":
        doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    original = doc.model_dump()
    gray = Image.new("L", (340, 300), 255)
    draw = ImageDraw.Draw(gray)
    widths = [160, 205, 132, 177]
    if case == "shifted_band":
        widths.insert(0, 250)
    for y, size in enumerate(widths):
        draw.rectangle((20, 55 * y + 20, 20 + size, 55 * y + 42), fill=0)
    calls = []

    def read(data: bytes, mode: str) -> str:
        calls.append(mode)
        if case == "slow":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if mode == "6":
            with Image.open(io.BytesIO(data)) as block:
                if block.width == 285:
                    return "تماس\nتجربه کاری\nسازمان: آوای سپید"
            current = [heading, employer, title, dates]
            if case in {"employer_first_missing_line", "ambiguous_employer"}:
                current.pop(2)
            if case == "employer_disagrees":
                current[1] = "شرکت: افق"
            if case == "dates_disagree":
                current[3] = "زمان: ۱۳۹۱ تا ۱۳۹۵"
            if case == "title_disagrees":
                current[2] = "نقش: مدیر خرید"
            if case == "conflicting_order":
                current[2] = "شرکت: افق"
            if case == "different_section":
                current[0] = "مهارت‌ها"
            if case == "different_job":
                current[2] = "مدت همکاری: ۱۳۹۴ تا ۱۳۹۵"
            return "\n".join(current)
        if mode != "13":
            return ""
        with Image.open(io.BytesIO(data)) as crop:
            width = crop.width
        if width == 212:
            if case == "isolated_date_unreadable":
                return ""
            return "زمان: ۱۳۹۲ تا ۱۳۹۴" if case == "isolated_date_disagrees" else dates
        if width == 240:
            return "سازمان: بهار" if case == "ambiguous_employer" else employer
        if width not in {167, 300}:
            return ""
        if case == "role_missing_label":
            return "کارشناس خرید"
        if case == "non_role":
            return "نقش: a@b.c"
        if case == "same_title_company":
            return "نقش: آوای سپید"
        return title

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    result = recovery.image_resume(doc, recovery._image_bytes(gray))
    assert original == doc.model_dump()
    assert result.pages == doc.pages
    assert result.fields["name"] == doc.fields["name"]
    assert result.fields["email"] == doc.fields["email"]
    if case in {"employer_first", "employer_first_missing_line", "shifted_band"}:
        assert calls[-2:] == ["13", "13"]
        field = result.fields["experience"]
        assert field.source == "ocr-layout"
        assert field.confidence <= 0.5
        assert field.value == [JOB]
    else:
        assert result == doc


@pytest.mark.parametrize(
    "case",
    [
        "missing_digit",
        "extra_digit",
        "other_employer",
        "other_work_row",
        "label_without_value",
        "extra_output_row",
        "skill_columns",
        "labeled",
        "employer_first",
        "sentence",
        "double_preposition",
        "duplicate_label",
        "section_in_labels",
        "changed_label",
        "work_before_fragment",
        "oversized_gap",
        "date_first",
        "gregorian",
        "role_changed",
        "employer_changed",
        "partial_second",
        "conflicting_year",
        "full_invalid_year",
        "full_conflicting_year",
        "two_damaged",
        "different_partial",
        "different_era",
        "reversed_order",
        "date_position",
        "another_heading",
        "page_heading",
        "section_break",
        "another_date",
        "duplicate_line",
        "other_document",
        "untouched_source",
        "blank",
        "timeout",
    ],
)
def test_read_one_damaged_year_only_from_two_identical_work_rows(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    row = "کارشناس خرید | آوای سپید | "
    heading = "تجربه کاری"
    correct = row + "۱۳۹۱ تا ۱۳۹۴"
    damaged = row + "۳۹۱ تا ۱۳۹۴"
    expected = JOB
    if case == "extra_digit":
        damaged = row + "۱۳۹۱ تا ۱۳۹۴۴"
    if case == "other_employer":
        damaged += "\nکارفرما: آفتاب نو"
    if case == "other_work_row":
        damaged += "\nمدیر تولید | باران | ۱۱"
    if case == "skill_columns":
        damaged += "\nمهارت‌ها\nخرید | برنامه‌ریزی"
    if case == "label_without_value":
        correct = correct.replace("آوای سپید", "کارفرما")
        damaged = damaged.replace("آوای سپید", "کارفرما")
    if case == "date_first":
        correct = "۱۳۹۱ تا ۱۳۹۴ | آوای سپید | کارشناس خرید"
        damaged = "۱۳۹۱ تا ۱۳۹ | آوای سپید | کارشناس خرید"
    if case == "gregorian":
        correct = row + "2019 to 2022"
        damaged = row + "209 to 2022"
        expected = {**JOB, "from": "2019", "to": "2022"}
    if case in {
        "labeled",
        "employer_first",
        "duplicate_label",
        "section_in_labels",
        "changed_label",
    }:
        titles = ["سمت: کارشناس خرید", "کارفرما: آوای سپید"]
        if case == "employer_first":
            titles.reverse()
        prefix = "\n".join(titles) + "\nزمان: "
        correct = prefix + "۱۳۹۱ تا ۱۳۹۴"
        damaged = prefix + "۳۹۱ تا ۱۳۹۴"
        if case == "duplicate_label":
            damaged = damaged.replace("کارفرما:", "سمت:")
        if case == "section_in_labels":
            damaged = damaged.replace("زمان:", "تحصیلات\nزمان:")
    if case in {"sentence", "double_preposition"}:
        prefix = "کارشناس خرید در آوای سپید از "
        correct = prefix + "۱۳۹۱ تا ۱۳۹۴"
        damaged = prefix + "۳۹۱ تا ۱۳۹۴"
        if case == "double_preposition":
            damaged = damaged.replace("در", "در واحد در")
    if case == "work_before_fragment":
        damaged = "سمت: تولید\n" + damaged
    if case == "oversized_gap":
        correct = row + "۱۳۰۱ تا ۱۳۹۴"
        damaged = row + "۳۰۱ تا ۱۳۹۴"
    if case == "full_invalid_year":
        damaged = row + "1291 تا 1394"
    if case == "full_conflicting_year":
        damaged = row + "1392 تا 1394"
    if case == "two_damaged":
        damaged = row + "391 تا 394"
    if case == "different_partial":
        damaged = row + "528 تا 1394"
    if case == "another_heading":
        heading = "تحصیلات"
    if case == "section_break":
        damaged = "مهارت‌ها\n" + damaged
    if case == "another_date":
        damaged += "\nسال ۱۳۹۵"
    if case == "duplicate_line":
        damaged += "\n" + damaged
    if case == "other_document":
        doc.method = "text"
    if case == "untouched_source":
        doc.fields["experience"] = ParsedField(value=[], confidence=1, source="manual")
    doc.pages = [f"{heading}\n{damaged}"]
    doc.fields["name"] = ParsedField(value="نسرین بهار", source="manual", confidence=1)
    calls = []

    def read(pixels: bytes, mode: str) -> str:
        assert pixels.startswith(b"\x89PNG")
        calls.append(mode)
        observed = "تجربه کاری\n" + correct
        if mode == "11":
            if case == "changed_label":
                return observed.replace("زمان:", "تاریخ:")
            if case == "extra_output_row":
                return observed + "\nمدیر تولید | باران | ۱۱"
            if case == "role_changed":
                return observed.replace("خرید", "فروش")
            if case == "employer_changed":
                return observed.replace("سپید", "نو")
            if case == "partial_second":
                return "تجربه کاری\n" + damaged
            if case == "page_heading":
                return "تحصیلات\n" + correct
            if case == "blank":
                return ""
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
        if case == "conflicting_year":
            return observed.replace("۱۳۹۴", "۱۳۹۵")
        if case == "different_era":
            return observed.replace("۱۳۹۱", "۱۹۳۱")
        if case == "reversed_order":
            return observed.replace("۱۳۹۱ تا ۱۳۹۴", "۱۳۹۴ تا ۱۳۹۱")
        if case == "date_position":
            return "تجربه کاری\n۱۳۹۱ تا ۱۳۹۴ | آوای سپید | کارشناس خرید"
        return observed

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    before = doc.model_dump()
    result = recovery.image_resume(doc, _png())
    assert doc.model_dump() == before
    assert result.pages == doc.pages
    assert result.fields["name"] == doc.fields["name"]
    assert result.fields["email"] == doc.fields["email"]
    if case in {
        "missing_digit",
        "extra_digit",
        "date_first",
        "gregorian",
        "skill_columns",
        "labeled",
        "employer_first",
        "sentence",
    }:
        assert calls == ["6", "11"]
        field = result.fields["experience"]
        assert field.source == "ocr-layout"
        assert field.confidence <= 0.5
        assert field.value == [expected]
    else:
        assert result == doc


@pytest.mark.parametrize(
    ("first", "section"),
    [
        ("مشخصات فردی", "تجربه کاری"),
        ("درباره من", "تجربیات شغلی"),
        ("اطلاعات تماس", "Work Experience"),
        ("کارشناس خرید", "تجربه‌های کاری"),
        ("کارشناس خرید", "تجربه کاری"),
    ],
)
def test_recover_header_over_an_unambiguous_existing_job(
    first: str, section: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    doc.pages = [first + "\n" + section + "\nکارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"]
    calls = []

    def read(data: bytes, mode: str) -> str:
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        calls.append(mode)
        return "نام: پریسا خادم"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    before = doc.model_dump()
    result = recovery.image_resume(doc, _header_png())
    assert doc.model_dump() == before
    assert calls == ["7", "6"]
    name = result.fields["name"]
    assert name.value == "پریسا خادم"
    assert name.source == "ocr-header"
    assert name.confidence < 0.7
    assert result.fields["email"] == doc.fields["email"]
    assert recovery.resume_fields(result)["experience"].value == [JOB]


@pytest.mark.parametrize(
    "case",
    [
        "conflicting_labels",
        "two_names",
        "wrong_role",
        "identical_to_employer",
        "different_name",
        "insufficient_contacts",
        "no_work",
        "template_heading",
        "preexisting_name",
    ],
)
def test_header_requires_two_readings_and_no_competing_identity(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    heading = "اطلاعات تماس"
    row = "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"
    name = "پریسا خادم"
    if case == "conflicting_labels":
        heading += "\nنام: ندا اسدی\nنام کامل: سارا نادری"
    if case == "wrong_role":
        name = "کارشناس خرید"
    if case == "identical_to_employer":
        name = "آوای سپید"
    if case == "template_heading":
        name = "مشخصات فردی"
    if case == "insufficient_contacts":
        doc.fields = {}
    if case == "preexisting_name":
        doc.fields["name"] = ParsedField(value="آوا دارا", confidence=1, source="manual")
    doc.pages = [heading + "\nتجربه کاری\n" + row]
    if case == "no_work":
        doc.pages = ["مشخصات فردی\nتحصیلات\n" + row]
    if case == "conflicting_labels":
        doc.pages = [heading + "\nسوابق کاری\n" + row]
    before = doc.model_dump()

    def read(_: bytes, mode: str) -> str:
        if case == "different_name" and mode == "6":
            return "نام: ترانه باقری"
        if case == "two_names":
            return "نام: پریسا خادم\nنام: ندا اسدی"
        return "نام: " + name

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    assert recovery.image_resume(doc, _header_png()).model_dump() == before


@pytest.mark.parametrize(
    "case",
    [
        "verified_job",
        "unreadable_heading",
        "lost_role",
        "empty_first",
        "different_names",
        "different_labels",
        "plain_name",
        "employer",
        "title",
        "name_elsewhere",
        "unrelated",
        "explicit",
        "first_line_is_employer",
        "no_contact",
        "small",
        "timeout",
    ],
)
def test_missing_name_on_a_scan_with_work_structure_requires_repeated_labels(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _document()
    heading = "تجربه کاری"
    row = "کارشناس خرید | آوای سپید | ۱۳۹۱ تا ۱۳۹۴"
    first = "ناخوانا"
    identity = "نام کامل: نرگس دارابی"
    if case == "unreadable_heading":
        heading = "ناخوانا"
    if case == "lost_role":
        row = "شرکت: آوای سپید\nبازه: ۱۳۹۱ تا ۱۳۹۴"
    if case == "name_elsewhere":
        first += "\nنام: پگاه علوی\nنام: پریا سهرابی"
    if case == "unrelated":
        heading = "تحصیلات"
    if case == "first_line_is_employer":
        first = "شرکت: آوای سپید"
    if case == "plain_name":
        identity = "نرگس دارابی"
    if case == "title":
        identity = "نام کامل: کارشناس خرید"
    if case == "employer":
        identity = "نام کامل: آوای سپید"
    if case == "explicit":
        doc.fields["name"] = ParsedField(value="بهار سمیعی", confidence=1, source="manual")
    if case == "no_contact":
        doc.fields = {}
    doc.pages = [f"{first}\n{heading}\n{row}"]
    before = doc.model_dump()
    calls = []

    def read(data: bytes, mode: str) -> str:
        with Image.open(io.BytesIO(data)) as crop:
            if crop.height > 160:
                return ""
        calls.append(mode)
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        if case == "empty_first" and mode == "7":
            return ""
        if case == "different_labels" and mode == "6":
            return identity.replace("نام کامل:", "نام:")
        if case == "different_names" and mode == "6":
            return identity.replace("دارابی", "علوی")
        return identity

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", read)
    result = recovery.image_resume(doc, _header_png(case != "small"))
    assert doc.model_dump() == before
    assert result.pages == doc.pages
    if case in {"verified_job", "unreadable_heading", "lost_role", "empty_first"}:
        assert calls[-2:] == (["13", "8"] if case == "empty_first" else ["7", "6"])
        field = result.fields["name"]
        assert field.value == "نرگس دارابی"
        assert field.source == "ocr-header"
        assert field.confidence <= 0.5
        assert {k: v for k, v in result.fields.items() if k != "name"} == doc.fields
    else:
        assert result == doc
