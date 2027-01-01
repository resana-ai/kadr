import io
import math
import shutil
import struct
from types import SimpleNamespace

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter

from kadr_platform.services import documents


def _pages(*sizes: tuple[int, int]) -> bytes:
    writer = PdfWriter()
    for width, height in sizes:
        writer.add_blank_page(width=width, height=height)
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def _dimensions(png: bytes) -> tuple[int, int]:
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack_from(">II", png, 16)
    return width, height


def test_regular_and_limited_pages_retain_scale_and_order() -> None:
    sizes = [(612, 792), (595, 842), (842, 1191), (612, 1008)]
    data = _pages(*sizes)
    assert [_dimensions(page) for page in documents._pdf_images(data)] == [
        (math.ceil(width * 2.5), math.ceil(height * 2.5)) for width, height in sizes
    ]
    short = _pages(*[(40 + i, 32) for i in range(10)])
    pages = documents._pdf_images(short)
    assert len(pages) == 8
    assert documents._pdf_images(short, 2) == pages[:2]
    assert documents._pdf_images(short, 0) == []


@pytest.mark.parametrize(
    ("width", "height"), [(2700, 140), (140, 2700), (1191, 1684), (1684, 2384)]
)
def test_wide_or_large_page_is_fitted_before_allocating_the_bitmap(
    width: int, height: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = pdfium.PdfPage.render
    calls: list[tuple[int, int]] = []

    def render(page: pdfium.PdfPage, *, scale: float) -> pdfium.PdfBitmap:
        w, h = math.ceil(width * scale), math.ceil(height * scale)
        assert 1.5 <= scale < 2.5
        assert max(w, h) <= 6_000
        assert w * h <= 10_000_000
        calls.append((w, h))
        return original(page, scale=scale)

    monkeypatch.setattr(pdfium.PdfPage, "render", render)
    (image,) = documents._pdf_images(_pages((width, height)))
    assert calls == [_dimensions(image)]


@pytest.mark.parametrize("size", [(5000, 20), (3000, 3000)])
def test_overlarge_second_page_rejects_the_document_instead_of_yielding_partial_ocr(
    size: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _pages((80, 54), size)
    original = pdfium.PdfPage.render

    def render(page: pdfium.PdfPage, *, scale: float) -> pdfium.PdfBitmap:
        assert page.get_size() == (80, 54)
        return original(page, scale=scale)

    monkeypatch.setattr(pdfium.PdfPage, "render", render)
    assert len(documents._pdf_images(data, limit=1)) == 1
    with pytest.raises(ValueError, match="readable OCR dimensions"):
        documents._pdf_images(data)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="requires local Tesseract OCR")
@pytest.mark.parametrize("size", [(2700, 280), (1570, 2230)])
def test_large_image_only_resume_still_enters_the_real_ocr_pipeline(size: tuple[int, int]) -> None:
    page = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=30)
    lines = [
        "Design team",
        "Application review 2837",
        "Education and training",
        "Project portfolio",
    ]
    for index, line in enumerate(lines):
        draw.text((96, 32 + index * 48), line, fill="black", font=font)
    source = io.BytesIO()
    page.save(source, format="PDF", resolution=72)
    raw = source.getvalue()
    assert not "".join(documents._pdf_text(raw)).strip()
    runtime = SimpleNamespace(
        settings=SimpleNamespace(ocr_command="tesseract", ocr_languages="eng")
    )
    pages, method = documents.extract_pages(runtime, raw, "application/pdf")
    assert method == "ocr"
    assert len(pages) == 1
    assert "Application review 2837" in pages[0]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="requires local Tesseract OCR")
def test_phone_photo_orientation_is_applied_before_recognizing_the_scan() -> None:
    page = Image.new("L", (1100, 700), 255)
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=40)
    lines = ["Taylor Brooks", "Operations team", "Project management", "Work history"]
    for i, line in enumerate(lines):
        draw.text((65, 70 + i * 92), line, fill=0, font=font)
    sideways = page.transpose(Image.Transpose.ROTATE_90)
    exif = Image.Exif()
    exif[274] = 6
    photo = io.BytesIO()
    sideways.save(photo, "JPEG", quality=95, exif=exif)
    runtime = SimpleNamespace(
        settings=SimpleNamespace(ocr_command="tesseract", ocr_languages="eng")
    )
    pages, method = documents.extract_pages(runtime, photo.getvalue(), "image/jpeg")
    assert method == "ocr"
    assert len(pages) == 1
    assert "Taylor Brooks" in pages[0]
    assert "Project management" in pages[0]
