import io
import re
from collections.abc import Callable
from itertools import pairwise

from PIL import Image, ImageOps

from kadr_common.text import clean_fa, compact_key, normalize_fa
from kadr_intake.image_contacts import (
    _ASCII,
    _SYSTEM_FONTS,
    _alphabets,
    _nearest,
    _runs,
    _scaled_digits,
)
from kadr_intake.resume_fields import _period

_MARKER = r"(?:\d|[^\w\s:|–—-])"
_COLUMN = r"([آ-ی ‌]{3,120})"
_POSSIBLE_BULLETS = re.compile(rf"(\d{{1,4}} تا \d{{1,4}}) {_MARKER} {_COLUMN} {_MARKER} {_COLUMN}")


def dotted_columns(row: str) -> tuple[str, str, str] | None:
    match = _POSSIBLE_BULLETS.fullmatch(row)
    if not match or row.count("•") == 2:
        return None
    return match[3].strip(), match[2].strip(), match[1]


def align_text(gray: Image.Image) -> Image.Image:
    if gray.width * gray.height > 3600000:
        return gray
    mask = gray.point(lambda px: 255 if px < 145 else 0)
    box = mask.getbbox()
    if not box or box[2] - box[0] < 240 or box[3] - box[1] < 120:
        return gray
    mask = mask.crop(box)
    mask.thumbnail((730, 730))

    def contrast(angle: float) -> int:
        tilted = mask.rotate(angle, expand=True, fillcolor=0)
        weights = tilted.resize((1, tilted.height), Image.Resampling.BOX).tobytes()
        return sum((a - b) ** 2 for a, b in pairwise(weights))

    coarse = max((step / 4 for step in range(-12, 13)), key=contrast)
    angle = max((coarse + step / 20 for step in range(-3, 4)), key=contrast)
    if abs(angle) < 0.3 or contrast(angle) < 1.18 * contrast(0):
        return gray
    return gray.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=255)


def _dot_cells(
    row: Image.Image, read: Callable[[bytes, str, str], bytes], title: str, employer: str
) -> bool:
    ink = row.point(lambda px: 255 if px < 136 else 0)
    cols = list(_runs(ink.getprojection()[0]))
    dots = []
    for index, (start, end) in enumerate(cols[:-9]):
        piece = ink.crop((start, 0, end, row.height))
        box = piece.getbbox()
        if not box:
            continue
        _, top, _, bottom = box
        size = bottom - top
        if (
            max(3, 0.10 * row.height) <= size <= 0.40 * row.height
            and 0.65 * size <= end - start <= 1.4 * size
            and 0.5 * row.height < top + bottom < 1.5 * row.height
            and (index == 0 or start - cols[index - 1][1] >= 0.20 * row.height)
            and cols[index + 1][0] - end >= 0.20 * row.height
            and sum(piece.tobytes()) >= 0.5 * 255 * size * (end - start)
        ):
            dots.append((index, top, bottom))
    if len(dots) != 2:
        return False
    (i, top1, bottom1), (j, top2, bottom2) = dots
    if (
        i == 0
        or j != len(cols) - 10
        or j - i < 2
        or max(abs(top1 - top2), abs(bottom1 - bottom2)) > 2
    ):
        return False
    for start, end, expected in ((0, i, title), (i + 1, j, employer)):
        image = row.crop((cols[start][0], 0, cols[end - 1][1], row.height))
        if not 24 <= image.width <= 1800:
            return False
        enlarged = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
        pixels = io.BytesIO()
        ImageOps.expand(enlarged, border=20, fill=255).save(pixels, format="PNG")
        raw = read(pixels.getvalue(), "fas", "8")
        if len(raw) > 700 or len(raw.strip().splitlines()) != 1:
            return False
        observed = clean_fa(raw.decode("utf-8", errors="replace"))
        if not all(c.isalpha() or c in " ‌" for c in observed) or compact_key(
            observed
        ) != compact_key(expected):
            return False
    return True


def _visual_years(glyphs: list[Image.Image]) -> tuple[str, str] | None:
    height = max(g.height for g in glyphs)
    if not 10 <= height <= 75 or any(
        g.height < 0.8 * height or not 0.08 * height <= g.width < height for g in glyphs
    ):
        return None
    models = list(_alphabets(_ASCII))
    for path in _SYSTEM_FONTS:
        models.extend(_scaled_digits(path, _ASCII, height))
    matches = set()
    for model in models:
        if not model:
            continue
        numbers = []
        errors = []
        for glyph in glyphs:
            digit, error, margin = _nearest(glyph, model)
            if error > 0.28 or margin < 0.06:
                break
            numbers.append(digit)
            errors.append(error)
        if len(numbers) != 8 or sum(errors) / 8 > 0.16:
            continue
        end, start = "".join(numbers[:4]), "".join(numbers[4:])
        matches.add((start, end))
    if len(matches) != 1:
        return None
    start, end = matches.pop()
    return (start, end) if start < end and _period(f"{start} to {end}") == (start, end) else None


def _calendar(row: Image.Image) -> tuple[int, int, tuple[str, str]] | None:
    columns = list(_runs(row.getprojection()[0]))
    if not 12 <= len(columns) <= 120:
        return None
    dates = columns[-9:]
    glyphs = []
    for lo, hi in dates[:4] + dates[-4:]:
        cell = row.crop((lo, 0, hi, row.height))
        glyphs.append(cell.crop(cell.getbbox()))
    height = max(g.height for g in glyphs)
    if not 0.55 * height <= dates[5][0] - dates[3][1] <= 4 * height:
        return None
    if columns[-10][1] + height * 0.35 > dates[0][0]:
        return None
    for group in (dates[:4], dates[-4:]):
        if not 1.25 * height <= group[3][1] - group[0][0] <= 5.3 * height:
            return None
        if any(group[j + 1][0] - group[j][1] > 0.6 * height for j in range(3)):
            return None
    recognized = _visual_years(glyphs)
    if not recognized:
        return None
    return dates[0][0], dates[-1][1], recognized


def right_edge_period(
    gray: Image.Image,
    text: str,
    read: Callable[[bytes, str, str], bytes],
    *,
    bullets: bool = False,
) -> tuple[str, str] | None:
    lines = [normalize_fa(line).strip() for line in text.splitlines() if line.strip()]
    marked = [
        i for i, line in enumerate(lines) if re.search(r"(?<!\d)(?:1[34]|19|20)\d{2}(?!\d)", line)
    ]
    if len(marked) != 1:
        return None
    ink = gray.point(lambda value: 255 if value < 136 else 0)
    bounds = ink.getbbox()
    if not bounds:
        return None
    left, top, _, _ = bounds
    mask = ink.crop(bounds)
    rows = [
        (a, b) for a, b in _runs(mask.getprojection()[1], max(2, mask.height // 190)) if b - a >= 4
    ]
    if abs(len(rows) - len(lines)) > 4:
        return None
    expected = len(rows) - len(lines) + marked[0]
    region = None
    for slot in range(max(1, expected - 1), min(len(rows), expected + 2)):
        a, b = rows[slot]
        if not 10 <= b - a <= 120:
            continue
        band = mask.crop((0, a, mask.width, b))
        candidate = _calendar(band)
        if not candidate:
            continue
        if region is not None:
            return None
        x, y, pair = candidate
        box = band.getbbox()
        if not box:
            return None
        context = gray.crop((left + box[0], top + a, left + box[2], top + b))
        region = gray.crop((left + x, top + a, left + y, top + b)), pair, context
    if not region:
        return None
    crop, (start, end), context = region
    pixels = io.BytesIO()
    ImageOps.expand(context, border=24, fill=255).save(pixels, format="PNG")
    observed = read(pixels.getvalue(), "fas", "6")
    if len(observed) > 2400 or len(observed.strip().splitlines()) != 1:
        return None
    observed_row = normalize_fa(observed.decode("utf-8", errors="replace")).strip()
    if bullets:
        fields = dotted_columns(lines[marked[0]])
        if (
            not fields
            or dotted_columns(observed_row) != fields
            or not _dot_cells(context, read, fields[0], fields[1])
        ):
            return None
    elif observed_row != lines[marked[0]]:
        return None
    for scale, mode in ((1, "6"), (2, "11")):
        image = (
            crop
            if scale == 1
            else crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
        )
        pixels = io.BytesIO()
        ImageOps.expand(image, border=20, fill=255).save(pixels, format="PNG")
        result = read(pixels.getvalue(), "eng", mode)
        if len(result) > 80:
            return None
        output = result.decode("utf-8", errors="replace").strip()
        if not re.fullmatch(rf"{end}[ \t]*[A-Za-z&–—−-]{{1,2}}[ \t]*{start}", output):
            return None
    return start, end
