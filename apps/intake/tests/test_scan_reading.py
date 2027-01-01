import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageOps

from kadr_common.ocr_scan import aligned_scan, ocr_input
from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as recovery


def _page(rows: int) -> Image.Image:
    page = Image.new("L", (900, 1140), 242)
    pen = ImageDraw.Draw(page)
    for row in range(rows):
        y = 90 + row * 56
        for n in range(25 - row % 5):
            x = 810 - 28 * n
            pen.rectangle((x, y + n % 6, x + 12, y + 17), fill=28)
    return page


def _encode(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def _ink_height(page: Image.Image) -> int:
    ink = ImageOps.invert(page).point(lambda level: 255 if level > 130 else 0)
    return sum(ink.getprojection()[1])


@pytest.mark.parametrize("degrees", [-1.8, 2.1])
def test_slanted_rows_become_distinct_without_clipping_the_page(degrees: float) -> None:
    page = _page(14)
    scan = page.rotate(degrees, Image.Resampling.BICUBIC, fillcolor=242)
    original = scan.tobytes()
    corrected = aligned_scan(scan)
    assert corrected is not None
    assert _ink_height(corrected) < 0.8 * _ink_height(scan)
    assert corrected.width > scan.width
    assert corrected.height > scan.height
    assert scan.tobytes() == original


@pytest.mark.parametrize(("rows", "degrees"), [(0, 0), (14, 0), (1, 1.7), (14, 9)])
def test_no_reencoding_without_consistent_small_skew(rows: int, degrees: float) -> None:
    source = _encode(_page(rows).rotate(degrees, fillcolor=242))
    assert ocr_input(source) is source


def test_no_scan_transformation_outside_the_image_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("oversized pixels must not be loaded")

    source = _encode(Image.new("L", (6001, 400)))
    monkeypatch.setattr(Image.Image, "convert", unexpected)
    assert ocr_input(source) is source
    assert ocr_input(b"incomplete") == b"incomplete"


@pytest.mark.parametrize(
    ("prompt", "first", "second", "expected"),
    [
        ("نام کامل:", "نام کامل: الهام رضایی", "نام کامل: الهام رضایی", "الهام رضایی"),
        ("نام:", "نام: آرزو پناهی", "نام: آرزو صلاحی", None),
        ("نام:", "پریسا فرهی", "پریسا فرهی", None),
        ("نام:", "نام کامل: آوا رضوی", "نام کامل: آوا رضوی", None),
        ("نام:", "نام: مهندس خرید", "نام: مهندس خرید", None),
        ("مشخصات فردی", "نام: آوا رضوی", "نام: آوا رضوی", None),
    ],
)
def test_form_rows_require_the_visible_name_label_and_two_matching_reads(
    prompt: str,
    first: str,
    second: str,
    expected: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = _page(8)
    doc = ParsedDocument(
        document_id="form",
        method="ocr",
        status="parsed",
        pages=[f"{prompt}\nresume@example.org\nتحصیلات\nزیست شناسی"],
        fields={"email": ParsedField(value="resume@example.org", confidence=1, source="manual")},
    )
    before = doc.model_dump()
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "_read", lambda data, mode: first if mode == "7" else second)
    result = recovery.image_resume(doc, _encode(image))
    assert doc.model_dump() == before
    if expected:
        name = result.fields["name"]
        assert name.value == expected
        assert name.confidence <= 0.5
        assert name.source == "ocr-header"
        assert result.fields["email"] == doc.fields["email"]
    else:
        assert result == doc


@pytest.mark.parametrize("second", ["Full name: Mina Rivers", "Full name: Mina Reeves", ""])
def test_a_missing_english_value_uses_english_crop_modes(
    second: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = ParsedDocument(
        document_id="form",
        status="parsed",
        method="ocr",
        pages=["Full name:\nresume@example.org\nProfile\nVisual arts"],
        fields={"email": ParsedField(value="resume@example.org", confidence=1, source="manual")},
    )
    calls: list[tuple[str, str]] = []

    def read(pixels: bytes, language: str, mode: str) -> bytes:
        assert pixels.startswith(b"\x89PNG")
        calls.append((language, mode))
        return b"Full name: Mina Rivers" if mode == "6" else second.encode()

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(recovery, "read_png", read)
    result = recovery.image_resume(doc, _encode(_page(8)))
    assert calls == [("eng", "6"), ("eng", "11")]
    if second == "Full name: Mina Rivers":
        assert result.fields["name"].value == "Mina Rivers"
    else:
        assert result == doc
