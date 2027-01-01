import io
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageFont, ImageOps

from kadr_intake.image_contacts import _SYSTEM_FONTS, _runs
from kadr_intake.printed_years import _ARABIC_FONTS, Band
from kadr_intake.work_block import _lines

type Reader = Callable[[bytes, str], str]

_REGULAR_FONTS = _SYSTEM_FONTS + _ARABIC_FONTS
_LABEL_FONTS = (
    *_REGULAR_FONTS,
    *(path.with_name(path.stem + "-Bold.ttf") for path in _SYSTEM_FONTS[:2]),
    Path("/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"),
    *(path.with_name(path.name.replace("-Regular", "-Bold")) for path in _ARABIC_FONTS),
)


def _reference(label: str, font_path: Path) -> Image.Image | None:
    try:
        font = ImageFont.truetype(font_path, 40)
        ink = font.getmask(label, mode="L", direction="rtl")
        box = ink.getbbox()
        if box is None:
            return None
        return Image.frombytes("L", ink.size, bytes(ink)).crop(box)
    except OSError, KeyError, ValueError:
        return None


@lru_cache(maxsize=384)
def _label_reference(label: str, font_path: Path) -> Image.Image | None:
    return _reference(label, font_path)


def lettering(row: Image.Image, text: str, *, label: bool = False) -> float | None:
    if not 2 <= len(text) <= 80 or not 10 <= row.height <= 96 or not 1 <= row.width <= 1900:
        return None
    target = min(500, row.width), 32
    observed = ImageOps.invert(ImageOps.autocontrast(row)).resize(target, Image.Resampling.BILINEAR)
    ink = sum(observed.tobytes())
    if not ink:
        return None
    best = None
    for path in _LABEL_FONTS if label else _REGULAR_FONTS:
        if not path.is_file():
            continue
        template = _label_reference(text, path) if label else _reference(text, path)
        if template is None:
            continue
        ratio = row.width * template.height / (row.height * template.width)
        if abs(ratio - 1) > 0.12:
            continue
        model = template.resize(target, Image.Resampling.BILINEAR)
        delta = sum(ImageChops.difference(observed, model).tobytes())
        distance = delta / (ink + sum(model.tobytes()))
        best = distance if best is None else min(best, distance)
    return best


def _column(gray: Image.Image, band: Band) -> tuple[Image.Image, int, int, int] | None:
    left, top, right, bottom = band
    height = bottom - top
    y = max(0, top - 13 * height)
    if top <= y:
        return None
    window = gray.crop((0, y, gray.width, min(gray.height, bottom + 5 * height)))
    mask = window.point(lambda level: 255 if level < 125 else 0)
    density = mask.resize((1, mask.height), Image.Resampling.BOX).tobytes()
    for a, b in _runs([int(v > 125) for v in density]):
        if b - a <= height // 4:
            mask.paste(0, (0, a, mask.width, b))
    columns = _runs(mask.getprojection()[0], max(12, height // 2))
    matches = [(a, b) for a, b in columns if a <= left + 3 and b >= right - 3]
    if len(matches) != 1:
        return None
    start, end = matches[0]
    if end - start < 5 * height:
        return None
    return mask, start, end, y


def context_crops(gray: Image.Image, band: Band, rows: list[Image.Image]) -> list[Image.Image]:
    column = _column(gray, band)
    if not column:
        return []
    mask, start, end, y = column
    _, top, _, bottom = band
    box = mask.crop((start, top - y, end, bottom - y)).getbbox()
    if not box or box[2] - box[0] > 1900:
        return []
    date = gray.crop((start + box[0], top, start + box[2], bottom))
    views = []
    for line in [date, rows[0]] if len(rows) == 3 else [date]:
        for scale in (1.0, 1.5, 2.0, 2.5):
            size = round(line.width * scale), round(line.height * scale)
            if size[0] > 4000 or (size[0] + 36) * (size[1] + 36) > 700000:
                return []
            image = (
                line
                if scale == 1
                else ImageOps.autocontrast(line).resize(size, Image.Resampling.LANCZOS)
            )
            views.append(ImageOps.expand(image, 18, fill=255))
    return views


def above_period(gray: Image.Image, band: Band) -> list[Image.Image]:
    column = _column(gray, band)
    if not column:
        return []
    mask, start, end, y = column
    _, top, _, bottom = band
    height = bottom - top
    above = mask.crop((start, 0, end, top - y))
    rows = [
        (a, b)
        for a, b in _runs(above.getprojection()[1], max(3, height // 5))
        if b - a >= 0.38 * height
    ]
    if len(rows) < 2:
        return []
    result = []
    previous = top - y
    for a, b in reversed(rows[-3:]):
        if previous - b > 4 * height or b - a > min(120, 2.4 * height):
            break
        box = above.crop((0, a, above.width, b)).getbbox()
        if not box or not 35 <= box[2] - box[0] <= 1900:
            break
        result.append(gray.crop((start + box[0], y + a, start + box[2], y + b)))
        previous = a
    return result[::-1] if len(result) >= 2 else []


def _colon(row: Image.Image, cutoff: int) -> tuple[int, int] | None:
    mask = row.point(lambda level: 255 if level < cutoff else 0)
    spans = list(_runs(mask.getprojection()[0]))
    candidates = []
    for left, right in spans[1:-1]:
        if right - left > 0.3 * row.height or min(left, row.width - right) < 0.55 * row.height:
            continue
        piece = mask.crop((left, 0, right, row.height))
        dots = list(_runs(piece.getprojection()[1]))
        if len(dots) != 2 or any(b - a > 0.24 * row.height for a, b in dots):
            continue
        if 0.3 <= (dots[1][1] - dots[0][0]) / row.height <= 0.8:
            candidates.append((left, right))
    return candidates[0] if len(candidates) == 1 else None


def split_rtl(row: Image.Image) -> tuple[Image.Image, Image.Image] | None:
    if not 10 <= row.height <= 100 or row.width < 2 * row.height:
        return None
    first, second = _colon(row, 120), _colon(row, 155)
    if not first or not second or any(abs(x - y) > 2 for x, y in zip(first, second, strict=True)):
        return None
    parts = []
    for start, end in ((max(first[1], second[1]), row.width), (0, min(first[0], second[0]))):
        crop = row.crop((start, 0, end, row.height))
        box = crop.point(lambda px: 255 if px < 155 else 0).getbbox()
        if not box or box[3] - box[1] < 0.45 * row.height:
            return None
        parts.append(crop.crop(box))
    return parts[0], parts[1]


def read_rows(parts: list[Image.Image], read: Reader, *, scaled: bool) -> list[str]:
    rows = []
    for part in parts:
        if scaled:
            size = round(part.width * 1.5), round(part.height * 1.5)
            part = ImageOps.autocontrast(part).resize(size, Image.Resampling.LANCZOS)
        rows.append(part)
    width = max(row.width for row in rows) + 36
    height = sum(row.height + 20 for row in rows) + 16
    if width * height > 1600000:
        return []
    panel = Image.new("L", (width, height), 255)
    top = 18
    for row in rows:
        panel.paste(row, (width - row.width - 18, top))
        top += row.height + 20
    buf = io.BytesIO()
    panel.save(buf, format="PNG", compress_level=1)
    mode = "7" if len(rows) == 1 else "11" if scaled else "6"
    lines = _lines(read(buf.getvalue(), mode))
    return lines if len(rows) > 1 or len(lines) == 1 else []


def cell_views(
    rows: list[Image.Image], *, detail: bool = False
) -> list[tuple[int, str, Image.Image]]:
    if len(rows) != 2:
        return []
    views: list[tuple[int, str, Image.Image]] = []
    pixels = 0
    for index, row in enumerate(rows):
        parts = [("row", row)]
        if pair := split_rtl(row):
            parts.extend([("label", pair[0]), ("value", pair[1])])
        for key, part in parts:
            base = ((1.0, False), (1.5, False), (2.0, False), (1.0, True), (2.0, True))
            scales: tuple[tuple[float, bool], ...]
            if detail:
                scales = ((1.0, True),) if key == "label" else ((2.5, False), (3.0, False))
            else:
                scales = base[:3] if key == "label" else base
            for scale, binary in scales:
                size = round(part.width * scale), round(part.height * scale)
                area = (size[0] + 36) * (size[1] + 36)
                pixels += area
                if area > 1_600_000 or pixels > 7_000_000:
                    return []
                crop = part.point(lambda level: 255 if level > 150 else 0) if binary else part
                if size != crop.size:
                    crop = ImageOps.autocontrast(crop).resize(size, Image.Resampling.LANCZOS)
                views.append((index, key, ImageOps.expand(crop, 18, fill=255)))
    return views
