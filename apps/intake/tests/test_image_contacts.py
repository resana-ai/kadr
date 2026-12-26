import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import to_fa_digits
from kadr_intake.image_contacts import _single_address, image_contacts

FONTS = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"


def _card(address: str, phones: tuple[str, ...] = (), *, file_format: str = "PNG") -> bytes:
    latin = ImageFont.truetype(FONTS / "Sora-Latin.woff2", 30)
    fa = ImageFont.truetype(FONTS / "Vazirmatn-Arabic.woff2", 32)
    canvas = Image.new("RGB", (800, 620), "white")
    pen = ImageDraw.Draw(canvas)
    pen.text((32, 112), address, fill="black", font=latin)
    for i, phone in enumerate(phones):
        for index, c in enumerate(to_fa_digits(phone)):
            pen.text((32 + 28 * index, 52 + i * 120), c, fill="black", font=fa)
    data = io.BytesIO()
    canvas.save(data, file_format, quality=94)
    return data.getvalue()


def _core(address: str) -> ParsedDocument:
    return ParsedDocument(
        document_id="scan",
        method="ocr",
        status="parsed",
        pages=["نام: پریا احمدی\n\u200e" + address + "\u200f\nخلاصه"],
        fields={"email": ParsedField(source="pattern", confidence=0.98, value=address)},
    )


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_isolated_mobile_is_tentative_and_original_text_survives(fmt: str) -> None:
    original = _core("user@example.net")
    doc = image_contacts(original, _card("user@example.net", ("09124567893",), file_format=fmt))
    assert doc.fields["phone"].value == "+989124567893"
    assert doc.fields["phone"].confidence < 0.7
    assert doc.fields["phone"].source == "ocr-glyph"
    assert "phone" not in original.fields
    assert original.pages == doc.pages


def test_visual_evidence_for_digit_requires_a_reference_letter() -> None:
    original = _core("amirl23@example.net")
    doc = image_contacts(original, _card("amir123@example.net"))
    assert doc.fields["email"].value == "amir123@example.net"
    assert doc.fields["email"].confidence < 0.7
    uncertain = _core("renel23@org.net")
    assert image_contacts(uncertain, _card("rene123@org.net")).fields == uncertain.fields


@pytest.mark.parametrize(
    "user", ["miral42", "louise65", "ria.s56", "jo.oo90", "li.14", "riley", "account99"]
)
def test_legitimate_letters_are_preserved(user: str) -> None:
    address = f"{user}@example.com"
    doc = _core(address)
    assert image_contacts(doc, _card(address)).fields == doc.fields


@pytest.mark.parametrize(
    "phones", [("09124567893", "09124567894"), ("02136548724",), ("09325600",), ("095555555555",)]
)
def test_multiple_or_unrecognized_lines_do_not_supply_a_number(phones: tuple[str, ...]) -> None:
    address = "rina@example.org"
    doc = _core(address)
    assert "phone" not in image_contacts(doc, _card(address, phones)).fields


def test_invalid_input_and_untrusted_sources_preserve_the_original() -> None:
    doc = _core("nidal71@example.org")
    raw = _card("nida171@example.org", ("09120003333",))
    assert image_contacts(doc, b"not an image").fields == doc.fields
    assert image_contacts(doc, raw[:150]).fields == doc.fields
    for changes in (
        {"status": "failed"},
        {"method": "text"},
        {"pages": ["two@users.org\nnidal71@example.org"]},
    ):
        conflict = doc.model_copy(update=changes)
        assert image_contacts(conflict, raw).fields == doc.fields
    doc.fields["email"].source = "manual"
    assert image_contacts(doc, raw).fields == doc.fields
    doc.fields["email"].source = "pattern"
    doc.fields["phone"] = ParsedField(value="+989120004444", source="manual", confidence=1)
    assert image_contacts(doc, raw).fields["phone"] == doc.fields["phone"]


@pytest.mark.parametrize(
    "family",
    ["dejavu/DejaVuSans", "dejavu/DejaVuSansMono", "freefont/FreeSerif"],
)
@pytest.mark.parametrize("persian", [False, True])
def test_system_font_mobile_is_review_only(family: str, *, persian: bool) -> None:
    path = Path("/usr/share/fonts/truetype") / f"{family}.ttf"
    if not path.is_file():
        pytest.skip("Run on the intake image with system typefaces")
    font = ImageFont.truetype(path, 34)
    canvas = Image.new("RGB", (960, 780), "white")
    pen = ImageDraw.Draw(canvas)
    email = "worker@example.net"
    phone = "09124567893"
    digits = to_fa_digits(phone) if persian else phone
    pen.text((54, 72), digits, font=font, fill="black")
    pen.text((54, 134), email, font=font, fill="black")
    data = io.BytesIO()
    canvas.save(data, "PNG")
    original = _core(email)
    result = image_contacts(original, data.getvalue())
    assert result.fields["email"] == original.fields["email"]
    assert result.fields["phone"].value == "+989124567893"
    assert result.fields["phone"].confidence < 0.7
    assert "phone" not in original.fields


@pytest.mark.parametrize("prefix", ["+98", "+44", "-98", "098"])
def test_intl_mobile_requires_a_visible_plus_and_the_country_code(prefix: str) -> None:
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not path.is_file():
        pytest.skip("Run on the intake image with system typefaces")
    font = ImageFont.truetype(path, 36)
    image = Image.new("RGB", (980, 720), "white")
    pen = ImageDraw.Draw(image)
    address = "reviewer@example.org"
    pen.text((42, 66), address, font=font, fill="black")
    pen.text((42, 132), prefix + " 912 456 7893", font=font, fill="black")
    data = io.BytesIO()
    image.save(data, "PNG")
    result = image_contacts(_core(address), data.getvalue())
    if prefix == "+98":
        assert result.fields["phone"].value == "+989124567893"
        assert result.fields["phone"].source == "ocr-glyph"
    else:
        assert "phone" not in result.fields


@pytest.mark.parametrize("second", [False, True])
def test_english_crop_can_supply_one_missing_address_for_review(*, second: bool) -> None:
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not (path.is_file() and Path("/usr/bin/tesseract").is_file()):
        pytest.skip("Run on the intake image with the English OCR engine")
    font = ImageFont.truetype(path, 32)
    image = Image.new("RGB", (1024, 860), "white")
    pen = ImageDraw.Draw(image)
    pen.text((54, 65), "Career profile", font=font, fill="black")
    pen.text((54, 112), "jessica@example.org", font=font, fill="black")
    if second:
        pen.text((54, 165), "other@example.org", font=font, fill="black")
    data = io.BytesIO()
    image.save(data, "PNG")
    doc = _core("jessica@example.org")
    doc.pages = ["نام: بهار شادی"]
    doc.fields = {}
    checked = image_contacts(doc, data.getvalue())
    if second:
        assert "email" not in checked.fields
    else:
        assert checked.fields["email"].value == "jessica@example.org"
        assert checked.fields["email"].confidence < 0.7
        assert not doc.fields


@pytest.mark.parametrize(
    "text",
    [
        "john example@example.net",
        "Applicant john@example.net",
        "john@example.net and references",
        "john@example.net\nreferences@example.net",
        "john@",
        "john@example",
        "john@example..net",
        "CANDIDATE.0O12@EXAMPLE.ORG",
        "Applicant_OOO55@example.net",
        "test.l1@example.net",
        "ricol9@example.net",
        "roland9l@example.net",
        "job" * 30 + "@example.net",
    ],
)
def test_header_address_rejects_partial_conflicting_and_unbounded_text(text: str) -> None:
    assert _single_address(text) is None


def test_only_punctuation_spacing_can_be_normalized() -> None:
    text = "Candidate\nWORKER+6 @ MAIL . EXAMPLE . ORG"
    assert _single_address(text) == "worker+6@mail.example.org"
