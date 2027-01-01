import io
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageFont

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import to_fa_digits
from kadr_intake import image_contacts as contacts
from kadr_intake import image_resume
from kadr_intake.image_contacts import image_contacts

FONTS = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
ADDRESS = "user@example.net"


def _doc(text: str, address: str = ADDRESS) -> ParsedDocument:
    return ParsedDocument(
        document_id="visual",
        status="parsed",
        method="ocr",
        pages=[text],
        fields={"email": ParsedField(value=address, source="pattern", confidence=0.9)},
    )


def _photo(
    phone: str, *, labeled: bool = False, faint: bool = False, sideways: bool = False
) -> bytes:
    font = ImageFont.truetype(FONTS / "Sora-Latin.woff2", 30)
    digits = ImageFont.truetype(FONTS / "Vazirmatn-Arabic.woff2", 32)
    page = Image.new("L", (840, 760), 255)
    pen = ImageDraw.Draw(page)
    if labeled:
        pen.text((40, 64), "Phone:", font=font, fill=0)
        pen.text((40, 130), "Email:", font=font, fill=0)
    for i, char in enumerate(to_fa_digits(phone)):
        x = 180 + 28 * i
        if char == "-":
            pen.rectangle((x, 82, x + 11, 84), fill=0)
        else:
            pen.text((x, 60), char, font=digits, fill=0)
    pen.text((180, 130), ADDRESS, font=font, fill=0)
    if faint:
        page = page.point(lambda x: 185 + x * 70 // 255)
    data = io.BytesIO()
    if sideways:
        photo = page.transpose(Image.Transpose.ROTATE_90)
        orientation = Image.Exif()
        orientation[274] = 6
        photo.save(data, "JPEG", quality=96, exif=orientation)
    else:
        page.save(data, "PNG")
    return data.getvalue()


@pytest.mark.parametrize("case", ["groups", "sideways", "faint"])
def test_bounded_photo_contact_recovers_only_a_tentative_mobile(case: str) -> None:
    doc = _doc(f"اطلاعات تماس\n{ADDRESS}\nمهارت‌ها")
    before = doc.model_dump()
    pixels = _photo(
        "0912-456-7893" if case == "groups" else "09124567893",
        faint=case == "faint",
        sideways=case == "sideways",
    )
    result = image_contacts(doc, pixels)
    assert result.fields["phone"].value == "+989124567893"
    assert result.fields["phone"].source == "ocr-glyph"
    assert result.fields["phone"].confidence < 0.7
    assert result.fields["email"] == doc.fields["email"]
    assert result.pages == doc.pages
    assert doc.model_dump() == before


@pytest.mark.parametrize(
    ("label", "recognized", "accepted"),
    [
        ("Phone", "0912 - ?? - 7893", True),
        ("تلفن همراه", "۰۹۱۲ ۴۵۶", True),
        ("Phone", "0913 - ?? - 7893", False),
        ("Mobile", "0912", False),
        ("Reference", "0912 - ?? - 7893", False),
        ("Mobile", "0912 456\nPhone: 0912 456", False),
    ],
)
def test_labeled_phone_requires_colon_pixels_and_confirming_digits(
    label: str, recognized: str, *, accepted: bool
) -> None:
    doc = _doc(f"{label}: {recognized}\nEmail: {ADDRESS}")
    pixels = _photo("09124567893", labeled=True)
    result = image_contacts(doc, pixels)
    if accepted:
        assert result.fields["phone"].value == "+989124567893"
        assert result.fields["phone"].confidence <= 0.55
        assert result.fields["email"] == doc.fields["email"]
    else:
        assert result == doc
    assert image_contacts(doc, _photo("09124567893")) == doc
    doc.fields["phone"] = ParsedField(value="+989123334444", confidence=1, source="manual")
    assert image_contacts(doc, pixels) == doc


@pytest.mark.parametrize(
    "phone", ["091-24567893", "0912--456-7893", "0912-456-78931", "-9124567893"]
)
def test_nonstandard_splits_do_not_lose_a_digit_or_supply_a_prefix(phone: str) -> None:
    doc = _doc(ADDRESS)
    assert image_contacts(doc, _photo(phone)) == doc


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("0098 912 456 7893", "+989124567893"),
        ("0098-912-456-7893", "+989124567893"),
        ("٠٩١٢٤٥٦٧٨٩٣", "+989124567893"),
        ("0044 912 456 7893", None),
        ("0098 212 456 7893", None),
        ("0098 912 456 789", None),
        ("0098 912 456 78934", None),
        ("00-989124567893", None),
    ],
)
def test_explicit_international_prefix_and_arabic_indic_digits(
    number: str, expected: str | None
) -> None:
    doc = _doc(ADDRESS)
    result = image_contacts(doc, _photo(number))
    if expected:
        assert result.fields["phone"].value == expected
        assert result.fields["phone"].confidence < 0.7
        assert result.fields["phone"].source == "ocr-glyph"
    else:
        assert result == doc


@pytest.mark.parametrize("prefix", ["0098", "0044"])
def test_country_code_in_labeled_hint_must_agree_with_the_scan(prefix: str) -> None:
    doc = _doc(f"تلفن همراه: {prefix} 912 456\nپست الکترونیکی: {ADDRESS}")
    result = image_contacts(doc, _photo("0098 912 456 7893", labeled=True))
    if prefix == "0098":
        assert result.fields["phone"].value == "+989124567893"
        assert result.fields["phone"].confidence <= 0.55
    else:
        assert result == doc


@pytest.mark.parametrize(
    ("printed", "line"),
    [
        ("0912 456 7893", "شماره همراه: 7893 456 0912"),
        ("0912-456-7893", "۷۸۹۳-۴۵۶-۰۹۱۲ :تلفن همراه"),
        ("0098 912 456 7893", "موبایل: ٧٨٩٣ ٤٥٦ ٩١٢ ٠٠٩٨"),
    ],
)
def test_rtl_phone_requires_the_complete_printed_number(printed: str, line: str) -> None:
    doc = _doc(f"{line}\nایمیل: {ADDRESS}")
    before = doc.model_dump()
    result = image_contacts(doc, _photo(printed, labeled=True))
    assert result.fields["phone"].value == "+989124567893"
    assert result.fields["phone"].source == "ocr-glyph"
    assert result.fields["phone"].confidence <= 0.5
    assert result.fields["email"] == doc.fields["email"]
    assert result.pages == doc.pages
    assert doc.model_dump() == before
    assert image_contacts(doc, _photo("09124567894", labeled=True)) == doc
    assert image_contacts(doc, _photo(printed)) == doc


@pytest.mark.parametrize(
    "line",
    [
        "موبایل: ۷۸۹۳ ۴۵۶ ۹۱۲",
        "موبایل: ۷۸۹۳ ۴۵۶ ۹۱۲ ۰۰۴۴",
        "موبایل: ۷۸۹۳ ۴۵۶ ۰۹۱۲\nهمراه: ۷۸۹۳ ۴۵۶ ۰۹۱۲",
        "موبایل: ۷۸۹۳ ۴۵۶ ۰۹۱۲\n021 1234 5678",
        "موبایل: ۰۹۱۳ ۴۵۶ ۰۹۱۲",
        "شماره سفارش: ۷۸۹۳ ۴۵۶ ۰۹۱۲",
        "Phone: 7893 456 0912",
    ],
)
def test_ambiguous_and_unrelated_groups_do_not_start_a_second_pass(line: str) -> None:
    assert contacts._rtl_mobile(line.splitlines()) is None


def test_reordered_number_must_be_reread_in_print_order(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _doc(f"شماره تماس: 7893 456 0912\nEmail: {ADDRESS}")
    raw = _photo("09124567893", labeled=True)
    calls: list[str] = []

    def read(data: bytes, language: str, mode: str) -> bytes:
        with Image.open(io.BytesIO(data)) as strip:
            assert strip.height <= 122
            assert strip.width <= 1232
        calls.append(language)
        return ("۰۹۱۲ ۴۵۶ ۷۸۹۳" if language == "fas" else "unknown").encode()

    monkeypatch.setattr(contacts, "_mobile", lambda *_: None)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(contacts, "read_png", read)
    assert image_contacts(doc, raw).fields["phone"].value == "+989124567893"
    assert calls == ["eng", "fas"]
    monkeypatch.setattr(contacts, "read_png", lambda *_: b"7893 456 0912")
    assert image_contacts(doc, raw) == doc
    monkeypatch.setattr(contacts, "read_png", lambda *_: b"09124567894")
    assert image_contacts(doc, raw) == doc
    doc.fields["phone"] = ParsedField(value="+989120000000", confidence=1, source="manual")
    monkeypatch.setattr(contacts, "read_png", lambda *_: pytest.fail("already supplied"))
    assert image_contacts(doc, raw) == doc


@pytest.mark.parametrize(
    ("line", "pattern", "printed"),
    [
        ("۰۹۱۲ ۴۵۶ ۷۸۹۴", "+989124567894", "09124567893"),
        ("۰۹۱۳ ۴۵۶ ۰۹۱۲", "+989134560912", "09124560913"),
        ("۰۹۱۲ ۴۵۶ 7894", "+989124567894", "09124567893"),
    ],
)
def test_conflicting_image_pattern_is_a_review_only_proposal(
    line: str, pattern: str, printed: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _doc(f"همراه: {line}\nایمیل: {ADDRESS}")
    doc.fields["phone"] = ParsedField(value=pattern, source="pattern", confidence=0.95)
    before = doc.model_dump()
    calls: list[str] = []

    def read(data: bytes, language: str, mode: str) -> bytes:
        calls.append(language)
        assert mode == "7"
        with Image.open(io.BytesIO(data)) as crop:
            assert crop.width <= 1232
            assert crop.height <= 122
        return to_fa_digits(printed).encode()

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(contacts, "read_png", read)
    proposed = image_contacts(doc, _photo(printed, labeled=True))
    assert calls == ["fas"]
    assert proposed.fields["phone"].value == "+98" + printed[1:]
    assert proposed.fields["phone"].source == "ocr"
    assert proposed.fields["phone"].confidence <= 0.45
    assert proposed.fields["email"] == doc.fields["email"]
    assert proposed.pages == doc.pages
    assert doc.model_dump() == before


@pytest.mark.parametrize(
    "case",
    ["manual", "text", "unrelated", "another", "unreadable", "conflict", "timeout", "unchanged"],
)
def test_pattern_dispute_never_replaces_supplied_or_unconfirmed_contacts(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _doc(f"همراه: ۰۹۱۲ ۴۵۶ ۷۸۹۴\nایمیل: {ADDRESS}")
    doc.fields["phone"] = ParsedField(
        value="+989124567894", source="manual" if case == "manual" else "pattern", confidence=0.95
    )
    if case == "text":
        doc.method = "text"
    if case == "another":
        doc.pages[0] += "\nتلفن همراه: ۰۹۱۳ ۴۵۶ ۷۸۹۴"
    printed = {"unchanged": "09124567894", "unrelated": "09125670123"}.get(case, "09124567893")

    def read(*_: object) -> bytes:
        if case == "timeout":
            raise OSError
        if case == "unreadable":
            return b""
        if case == "conflict":
            return b"09124567899"
        pytest.fail("A supplied, unrelated or consistent number needs no further OCR")

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(contacts, "read_png", read)
    assert image_contacts(doc, _photo(printed, labeled=True)) == doc


def _identity(*, divider: bool = False, small: bool = False) -> bytes:
    page = Image.new("L", (750, 920), 255)
    pen = ImageDraw.Draw(page)
    pen.rectangle((64, 35, 440, 56 if small else 74), fill=195)
    if divider:
        pen.rectangle((48, 81, 701, 84), fill=195)
    pen.rectangle((64, 105, 394, 127), fill=195)
    stream = io.BytesIO()
    page.save(stream, "PNG")
    return stream.getvalue()


@pytest.mark.parametrize("heading", ["راه‌های ارتباطی", "تماس با من", "اطلاعات تماس"])
def test_contact_heading_is_not_a_name_and_can_follow_a_prominent_title(
    heading: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _doc(f"{heading}\nتلفن همراه: ۰۹۱۲ ۴۵۶ ۷۸۹۳\nایمیل: {ADDRESS}\nتحصیلات")
    assert "name" not in image_resume.resume_fields(doc)
    before = doc.model_dump()
    calls = []

    def read(data: bytes, mode: str) -> str:
        calls.append(mode)
        with Image.open(io.BytesIO(data)) as crop:
            assert crop.width < (600 if mode == "7" else 1000)
        return "لیلا مهرابی"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(image_resume, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(image_resume, "_read", read)
    result = image_resume.image_resume(doc, _identity(divider=True))
    assert calls == ["7", "6"]
    assert result.fields["name"].value == "لیلا مهرابی"
    assert result.fields["name"].confidence <= 0.5
    assert doc.model_dump() == before


@pytest.mark.parametrize(
    "case", ["small", "conflict", "title", "organization", "competing", "manual", "heading"]
)
def test_divider_does_not_replace_the_second_text_band_or_contact_evidence(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    subject = "اطلاعات تماس"
    if case == "organization":
        subject += "\nشرکت: موج سبز"
    doc = _doc(f"{subject}\nایمیل: {ADDRESS}\nتحصیلات")
    if case == "competing":
        doc.pages[0] += "\nمدرس: لیلا مهرابی"
    if case == "manual":
        doc.fields["email"].source = "manual"

    def read(_: bytes, mode: str) -> str:
        if case == "conflict" and mode == "6":
            return "لیلا مهری"
        if case == "title":
            return "مدیر فروش"
        if case == "heading":
            return "راه‌های ارتباطی"
        return "لیلا مهرابی"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(image_resume, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(image_resume, "_read", read)
    assert image_resume.image_resume(doc, _identity(divider=True, small=case == "small")) == doc


@pytest.mark.parametrize(
    ("source", "line", "expected"),
    [
        ("نام کامل: رویا", "نام کامل: رویا نادری", "رویا نادری"),
        ("نام کامل رویا نادری", "نام کامل: رویا نادری", "رویا نادری"),
        ("نام: رویا", "نام: رعنا نادری", None),
        ("نام: رویا", "نام کامل: رویا نادری", None),
        ("Full name: Marta", "Full name: Marta Hill", "Marta Hill"),
        ("Full name: Marta", "Full name: Maria Hill", None),
        ("Full name: Marta", "Marta Hill", None),
    ],
)
def test_labeled_header_must_preserve_the_visible_fragment(
    source: str, line: str, expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = _doc(f"{source}\n{ADDRESS}\nPortfolio")
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(image_resume, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(image_resume, "read_png", lambda *_: line.encode())
    found = image_resume.image_resume(doc, _identity())
    if expected:
        assert found.fields["name"].value == expected
        assert found.fields["name"].confidence <= 0.5
    else:
        assert found == doc
    assert found.pages == doc.pages
    assert found.fields["email"] == doc.fields["email"]


@pytest.mark.parametrize("case", ["match", "different", "alias", "competing", "manual"])
def test_english_heading_requires_both_readings_and_independent_evidence(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = "marta.hill@example.org" if case != "alias" else "m.hill@example.org"
    doc = _doc(f"Marta Hill\n{address}\nPortfolio", address)
    if case == "competing":
        doc.pages[0] += "\nName: Lydia Powell"
    if case == "manual":
        doc.fields["name"] = ParsedField(value="Marta Green", source="manual", confidence=1)
    original = doc.model_dump()

    def read(_: bytes, language: str, mode: str) -> bytes:
        assert language == "eng"
        return b"Maria Hill" if case == "different" and mode == "11" else b"Marta Hill"

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(image_resume, "image_contacts", lambda doc, _: doc)
    monkeypatch.setattr(image_resume, "read_png", read)
    result = image_resume.image_resume(doc, _identity())
    if case == "match":
        assert result.fields["name"].value == "Marta Hill"
        assert result.fields["name"].source == "ocr-header"
        assert result.fields["name"].confidence <= 0.5
    else:
        assert result == doc
    assert doc.model_dump() == original


@pytest.mark.parametrize(
    ("file", "chars"),
    [
        ("Sora-Latin.woff2", "0123456789"),
        ("Vazirmatn-Arabic.woff2", "۰۱۲۳۴۵۶۷۸۹"),
    ],
)
def test_neighboring_heights_share_only_identical_reference_sizes(
    tmp_path: Path, file: str, chars: str
) -> None:
    path = tmp_path / file
    copyfile(FONTS / file, path)
    font = ImageFont.truetype(path, 40)
    box = font.getmask(chars[9], mode="L").getbbox()
    assert box is not None
    measured = box[3] - box[1]
    heights = [measured, measured + 1, measured - 1, measured]
    centers = [round(h * 40 / measured) for h in heights]
    windows = [range(center - 2, center + 3) for center in centers]
    sizes = {px for window in windows for px in window}
    assert len(sizes) < 5 * len(set(heights))
    expected = {px: contacts._references(path, chars, px) for px in sizes}
    with (
        patch.object(contacts, "_references", wraps=contacts._references) as render,
        patch.object(ImageFont, "truetype", wraps=ImageFont.truetype) as load_font,
    ):
        observed = [contacts._scaled_digits(path, chars, h) for h in heights]
    assert render.call_count == len(sizes)
    assert load_font.call_count == len(sizes) + 1
    for models, window in zip(observed, windows, strict=True):
        for model, px in zip(models, window, strict=True):
            assert len(model) == len(chars)
            for actual, baseline in zip(model, expected[px], strict=True):
                assert actual[0] == baseline[0]
                assert actual[1][0] == baseline[1][0]
                assert actual[1][1].size == baseline[1][1].size
                assert actual[1][1].tobytes() == baseline[1][1].tobytes()


def test_different_alphabets_with_same_probe_keep_their_own_labels(tmp_path: Path) -> None:
    path = tmp_path / "latin.woff2"
    copyfile(FONTS / "Sora-Latin.woff2", path)
    for chars in ("0123456789", "0123456789+", "0123456789"):
        models = contacts._scaled_digits(path, chars, 28)
        assert len(models) == 5
        for model in models:
            assert "".join(label for label, _ in model) == chars


def test_missing_and_unreadable_fonts_decline(tmp_path: Path) -> None:
    missing = tmp_path / "missing.ttf"
    broken = tmp_path / "broken.ttf"
    broken.write_bytes(b"incomplete")
    for path in (missing, broken):
        assert contacts._scaled_digits(path, "0123456789", 27) == ()


def _scan(mode: str, orientation: int) -> bytes:
    source = Image.new("RGB", (235, 177), "white")
    ImageDraw.Draw(source).rectangle((20, 35, 180, 47), fill=(31, 73, 51))
    exif = Image.Exif()
    exif[274] = orientation
    stream = io.BytesIO()
    source.convert(mode).save(stream, "PNG", exif=exif)
    return stream.getvalue()


@pytest.mark.parametrize(("mode", "orientation"), [("L", 1), ("RGB", 6), ("RGBA", 1)])
def test_contacts_and_name_share_one_decoded_page_with_unchanged_crops(
    mode: str, orientation: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _scan(mode, orientation)
    with Image.open(io.BytesIO(raw)) as original:
        aligned = contacts.aligned_scan(original)
        source = aligned or original
        header = source.crop((0, 0, source.width, source.height // 2)).convert("L")
        page = aligned or original.convert("L")
    doc = ParsedDocument(
        document_id="form",
        method="ocr",
        status="parsed",
        pages=["نام:\nresume@example.org\nتحصیلات\nزیست شناسی"],
        fields={"email": ParsedField(value="resume@example.org", confidence=1, source="pattern")},
    )
    before = doc.model_dump()
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    with (
        patch.object(Image, "open", wraps=Image.open) as open_image,
        patch.object(contacts, "aligned_scan", wraps=contacts.aligned_scan) as align,
        patch.object(contacts, "_header_contrast", wraps=contacts._header_contrast) as crop,
        patch.object(contacts, "_read", return_value=(None, None)),
        patch.object(image_resume, "_header_name", return_value=None) as name,
    ):
        result = image_resume.image_resume(doc, raw)
    assert doc.model_dump() == before
    assert result.model_dump() == before
    open_image.assert_called_once()
    align.assert_called_once()
    crop.assert_called_once()
    name.assert_called_once()
    for seen, expected in ((crop.call_args.args[0], header), (name.call_args.args[0], page)):
        assert seen.mode == expected.mode
        assert seen.size == expected.size
        assert seen.tobytes() == expected.tobytes()


def test_decoded_pixels_are_lazy_and_do_not_cross_documents() -> None:
    raw = _scan("RGB", 1)
    with patch.object(Image, "open", wraps=Image.open) as opened:
        first = contacts.ScanPage(raw)
        second = contacts.ScanPage(raw)
        opened.assert_not_called()
        a = first.gray
        assert a is not None
        assert a is first.gray
        opened.assert_called_once()
        b = second.gray
        assert b is not None
        assert a is not b
        assert a.tobytes() == b.tobytes()
        assert opened.call_count == 2


def test_too_many_input_bytes_do_not_open_decoder() -> None:
    with patch.object(Image, "open") as opened:
        assert contacts.ScanPage(bytes(10 * 1024 * 1024 + 1)).gray is None
    opened.assert_not_called()


@pytest.mark.parametrize("size", [(6001, 14), (3500, 3000)])
def test_out_of_bounds_page_never_reaches_alignment(size: tuple[int, int]) -> None:
    stream = io.BytesIO()
    Image.new("1", size).save(stream, "PNG")
    with patch.object(contacts, "aligned_scan") as align:
        assert contacts.ScanPage(stream.getvalue()).gray is None
    align.assert_not_called()
