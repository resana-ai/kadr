import io
import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL.Image import Image as Raster

_MAX_SIDE = 6000
_MAX_PIXELS = 10_000_000


def _fits(width: int, height: int) -> bool:
    return max(width, height) <= _MAX_SIDE and width * height <= _MAX_PIXELS


def _projection_angle(gray: Raster) -> float:
    from PIL import Image, ImageOps

    if min(gray.size) < 300:
        return 0
    scale = min(1.0, 800 / max(gray.size))
    size = round(gray.width * scale), round(gray.height * scale)
    preview = gray.resize(size, Image.Resampling.BOX)
    ink = preview.point(lambda level: 255 if level < 165 else 0)
    frame = ink.getbbox()
    count = ink.histogram()[255]
    if not frame or not 0.002 < count / (ink.width * ink.height) < 0.2:
        return 0
    left, top, right, bottom = frame
    if right - left < ink.width / 4 or bottom - top < ink.height / 6:
        return 0
    border = 32
    probe = ImageOps.expand(ink, border=border)
    middle = border + (top + bottom) // 2

    def projection(angle: float) -> bytes:
        sample = probe.rotate(angle, Image.Resampling.BILINEAR) if angle else probe
        return sample.resize((1, sample.height), Image.Resampling.BOX).tobytes()

    def scores(rows: bytes) -> tuple[int, int]:
        return sum(v * v for v in rows[:middle]), sum(v * v for v in rows[middle:])

    baseline = scores(projection(0))
    if not all(baseline):
        return 0

    def strength(angle: float) -> int:
        return sum(scores(projection(angle)))

    coarse = max((i / 2 for i in range(-6, 7)), key=strength)
    if not coarse or abs(coarse) == 3:
        return 0
    best = max((coarse + i / 6 for i in range(-2, 3)), key=strength)
    if abs(best) < 0.3:
        return 0
    rows = projection(best)
    upper, lower = scores(rows)
    if upper < 1.05 * baseline[0] or lower < 1.05 * baseline[1]:
        return 0
    if upper + lower < 1.1 * sum(baseline):
        return 0
    bands = 0
    last = -10
    for y, level in enumerate(rows):
        if level >= 8:
            if y - last > 3:
                bands += 1
            last = y
    return best if bands >= 4 else 0


def aligned_scan(source: Raster) -> Raster | None:
    from PIL import Image, ImageOps

    if not _fits(*source.size) or source.mode not in {"L", "RGB"} or "transparency" in source.info:
        return None
    oriented = source.getexif().get(274) in range(2, 9)
    gray = source.convert("L")
    if oriented:
        gray = ImageOps.exif_transpose(gray)
    angle = _projection_angle(gray)
    if angle:
        radians = math.radians(abs(angle))
        sine, cosine = math.sin(radians), math.cos(radians)
        width = math.ceil(gray.width * cosine + gray.height * sine) + 2
        height = math.ceil(gray.width * sine + gray.height * cosine) + 2
        if _fits(width, height):
            return gray.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    return gray if oriented else None


def ocr_input(data: bytes) -> bytes:
    from PIL import Image

    if len(data) > 10 * 1024 * 1024:
        return data
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as source:
            aligned = aligned_scan(source)
        if aligned is None:
            return data
        aligned.info.clear()
        stream = io.BytesIO()
        aligned.save(stream, format="PNG", compress_level=1)
    except OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError:
        return data
    return stream.getvalue()
