import io
import math
import re
import subprocess
from collections.abc import Iterator
from functools import cache, lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageFont

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import clean_fa, normalize_email, normalize_phone, to_ascii_digits
from kadr_intake.ocr import read_png

_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_ASCII = "0123456789"
_LOCAL_LEN = 11
_INTERNATIONAL_LEN = 13
_MOBILE_LENGTHS = {_LOCAL_LEN, _INTERNATIONAL_LEN}
_SYSTEM_FONTS = tuple(
    Path("/usr/share/fonts/truetype") / family
    for family in (
        "dejavu/DejaVuSans.ttf",
        "dejavu/DejaVuSansMono.ttf",
        "freefont/FreeSerif.ttf",
    )
)
_TILE = (15, 20)
type Shape = tuple[float, Image.Image]
type Alphabet = list[tuple[str, Shape]]


def _sample(image: Image.Image) -> Shape:
    return image.width / image.height, image.resize(_TILE, Image.Resampling.BILINEAR)


def _references(path: Path, chars: str, size: int = 40) -> Alphabet:
    if not path.is_file():
        return []
    try:
        font = ImageFont.truetype(path, size)
        model = []
        for letter in chars:
            mask = font.getmask(letter, mode="L")
            outline = mask.getbbox()
            if not outline:
                return []
            bitmap = Image.frombytes("L", mask.size, bytes(mask)).crop(outline)
            binary = bitmap.point(lambda px: 255 if px > 112 else 0)
            if path in _SYSTEM_FONTS:
                binary = binary.crop(binary.getbbox())
            model.append((letter, _sample(binary)))
    except OSError, ValueError:
        return []
    return model


@cache
def _alphabets(chars: str) -> tuple[Alphabet, ...]:
    bundled = Path("/app/ocr-fonts")
    apps = Path(__file__).resolve().parents[3]
    default = apps / "platform/src/kadr_platform/web/static/fonts"
    fonts = [
        default / ("Vazirmatn-Arabic.woff2" if chars == _DIGITS else "Sora-Latin.woff2"),
        apps / "web/public/fonts/Estedad.woff2",
    ]
    return tuple(
        model
        for font in fonts
        if (model := _references(bundled / font.name if bundled.is_dir() else font, chars))
    )


@lru_cache(maxsize=128)
def _scaled_digits(path: Path, chars: str, height: int) -> tuple[Alphabet, ...]:
    if not path.is_file():
        return ()
    try:
        font = ImageFont.truetype(path, 40)
        box = font.getmask(chars[9], mode="L").getbbox()
        if not box:
            return ()
        size = round(height * 40 / (box[3] - box[1]))
    except OSError, ValueError:
        return ()
    return tuple(_references(path, chars, px) for px in range(size - 2, size + 3))


def _distance(observed: Shape, expected: Shape) -> float:
    ratio, pixels = observed
    width, reference = expected
    error: float = sum(ImageChops.difference(pixels, reference).tobytes()) / (
        255 * _TILE[0] * _TILE[1]
    )
    return error + min(0.4, 0.18 * abs(math.log(ratio / width)))


def _nearest(image: Image.Image, model: Alphabet) -> tuple[str, float, float]:
    sample = _sample(image)
    best, runner_up = sorted((_distance(sample, target), char) for char, target in model)[:2]
    return best[1], best[0], runner_up[0] - best[0]


def _runs(flags: list[int], gap: int = 0) -> Iterator[tuple[int, int]]:
    start = end = -1
    for i, value in enumerate(flags):
        if not value:
            continue
        if start != -1 and i - end > gap:
            yield start, end
            start = -1
        if start == -1:
            start = i
        end = i + 1
    if start != -1:
        yield start, end


type Row = tuple[list[Image.Image], Image.Image]


def _rows(header: Image.Image, threshold: int) -> list[Row]:
    ink = header.point(lambda px: 255 if px < threshold else 0)
    rows = []
    for top, bottom in _runs(ink.getprojection()[1], max(2, header.height // 350)):
        if bottom - top < 5:
            continue
        band = ink.crop((0, top, ink.width, bottom))
        glyphs = []
        for left, right in _runs(band.getprojection()[0]):
            glyph = band.crop((left, 0, right, band.height))
            glyphs.append(glyph.crop(glyph.getbbox()))
            if len(glyphs) > 128:
                break
        rows.append((glyphs, band.crop(band.getbbox())))
        if len(rows) >= 12:
            break
    return rows


def _mobile(glyphs: list[Image.Image]) -> str | None:
    if len(glyphs) not in _MOBILE_LENGTHS:
        return None
    height = max(c.height for c in glyphs)
    if not 10 <= height <= 90:
        return None
    international = len(glyphs) == _INTERNATIONAL_LEN
    if international:
        chars = _ASCII + "+"
    else:
        chars = _DIGITS if glyphs[0].height / height < 0.7 else _ASCII
    models = list(_alphabets(chars))
    for path in _SYSTEM_FONTS:
        models.extend(_scaled_digits(path, chars, height))
    options = set()
    for model in models:
        if not model:
            continue
        reads = []
        for c in glyphs:
            char, error, margin = _nearest(c, model)
            if error > 0.34 or margin < 0.06:
                break
            reads.append((char, error, margin))
        if len(reads) != len(glyphs):
            continue
        if sum(error for _, error, _ in reads) / len(reads) > 0.19:
            continue
        if any(
            (glyph.height / height < 0.7) != (char == "۰")
            for glyph, (char, _, _) in zip(glyphs, reads, strict=True)
        ):
            continue
        digits = to_ascii_digits("".join(char for char, _, _ in reads))
        prefix = "+989" if international else "09"
        if digits.startswith(prefix) and digits[len(prefix) :].isdigit():
            options.add(digits)
    return normalize_phone(options.pop()) if len(options) == 1 else None


def _email_line(glyphs: list[Image.Image], address: str) -> bool:
    if len(glyphs) != len(address):
        return False
    height = max(c.height for c in glyphs)
    at = glyphs[address.index("@")]
    if height < 12 or at.height < 0.85 * height or at.width < 0.72 * height:
        return False
    return all(
        glyphs[i].height < height * 0.4 and glyphs[i].width < height * 0.4
        for i, character in enumerate(address)
        if character == "."
    )


def _checked_email(glyphs: list[Image.Image], address: str) -> str | None:
    local = address.split("@", 1)[0]
    suffix = re.search(r"[los0-9]+$", local)
    if not suffix or not any(c.isdigit() for c in suffix[0]):
        return None
    digits = [i for i in range(suffix.start(), len(local)) if local[i].isdigit()]
    suspects = [i for i in range(suffix.start(), len(local)) if not local[i].isdigit()]
    if not 1 <= len(suspects) <= 2:
        return None
    result = list(address)
    for index in suspects:
        original = address[index]
        forms = {"l": "1liI", "o": "0oO", "s": "5sS"}[original]
        expected = forms[0]
        if not all(0.85 <= glyphs[index].height / glyphs[j].height <= 1.15 for j in digits):
            return None
        for alphabet in _alphabets(forms):
            char, error, margin = _nearest(glyphs[index], alphabet)
            if char != expected or error > 0.14 or margin < 0.10:
                continue
            if original == "l":
                other = [
                    _nearest(glyphs[i], alphabet)
                    for i, c in enumerate(address)
                    if i not in suspects and c == original
                ]
                if not any(
                    ref == original and err < 0.15 and gap > 0.07 for ref, err, gap in other
                ):
                    continue
            elif len(digits) < 2:
                continue
            result[index] = expected
            break
        if result[index] == original:
            return None
    return "".join(result)


def _matches_address(row: Image.Image, address: str) -> bool:
    if not 12 <= row.height <= 96 or len(address) > 64:
        return False
    tile = (min(512, len(address) * 12), 28)
    observed = row.resize(tile, Image.Resampling.BILINEAR)
    for path in _SYSTEM_FONTS:
        if not path.is_file():
            continue
        try:
            font = ImageFont.truetype(path, 40)
            for line in (address, address.upper()):
                mask = font.getmask(line, mode="L")
                box = mask.getbbox()
                if not box:
                    continue
                aspect = (box[2] - box[0]) / (box[3] - box[1])
                if abs(row.width / row.height / aspect - 1) > 0.12:
                    continue
                ref = Image.frombytes("L", mask.size, bytes(mask)).crop(box)
                ref = ref.resize(tile, Image.Resampling.BILINEAR)
                error = sum(ImageChops.difference(observed, ref).tobytes())
                if error / (255 * tile[0] * tile[1]) < 0.14:
                    return True
        except OSError, ValueError:
            continue
    return False


def _read(
    rows: list[Row], address: str, *, missing_phone: bool, recovered: bool
) -> tuple[str | None, str | None]:
    anchors = [i for i, (row, _) in enumerate(rows) if _email_line(row, address)]
    segmented = bool(anchors)
    if not segmented and (missing_phone or recovered):
        anchors = [
            i
            for i, (row, band) in enumerate(rows)
            if (
                recovered
                or any(
                    0 <= n < len(rows) and len(rows[n][0]) in _MOBILE_LENGTHS
                    for n in (i - 1, i + 1)
                )
            )
            and len(address) // 2 <= len(row) <= len(address)
            and _matches_address(band, address)
        ]
    if len(anchors) != 1:
        return None, None
    anchor = anchors[0]
    email = address if recovered else None
    if segmented and not recovered:
        email = _checked_email(rows[anchor][0], address)
    phones = set()
    if missing_phone:
        for i in (anchor - 1, anchor + 1):
            if 0 <= i < len(rows) and (phone := _mobile(rows[i][0])):
                phones.add(phone)
    return email, phones.pop() if len(phones) == 1 else None


def _single_address(text: str) -> str | None:
    if text.count("@") != 1:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    line = next((line for line in lines[:12] if "@" in line), "")
    if not line.isascii() or len(line) > 160:
        return None
    value = re.sub(r"\s*([.@])\s*", r"\1", line).lower()
    if not re.fullmatch(
        r"[a-z0-9_%+-]+(?:\.[a-z0-9_%+-]+)*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,24}", value
    ):
        return None
    local = value.split("@", 1)[0]
    suffix = re.search(r"(?:^|[._+-])([los0-9]+)$", local)
    if suffix and not suffix[1].isdigit() and not suffix[1].isalpha():
        return None
    if re.search(r"(?:l[0-9]|[0-9]l)[los0-9]*$", local):
        return None
    return value if len(value) <= 64 else None


def _recover_address(header: Image.Image) -> str | None:
    if not Path("/usr/bin/tesseract").is_file():
        return None
    stream = io.BytesIO()
    header.save(stream, format="PNG")
    expected = None
    try:
        for mode in ("6", "11"):
            result = read_png(stream.getvalue(), "eng", mode)
            value = _single_address(result.decode("utf-8", errors="replace"))
            if value is None or (expected and value != expected):
                return None
            expected = value
    except OSError, subprocess.SubprocessError:
        return None
    return expected


def image_contacts(doc: ParsedDocument, raw: bytes) -> ParsedDocument:
    if (
        doc.status != "parsed"
        or doc.method != "ocr"
        or not doc.pages
        or len(raw) > 10 * 1024 * 1024
    ):
        return doc
    field = doc.fields.get("email")
    lines = [clean_fa(s).casefold() for s in doc.pages[0][:4000].splitlines() if s.strip()]
    missing_phone = "phone" not in doc.fields
    if sum(s.count("@") for s in lines) > 1:
        return doc
    address = None
    if field is not None:
        if field.source != "pattern" or not isinstance(field.value, str):
            return doc
        address = normalize_email(field.value)
        if not address or not address.isascii() or len(address) > 128 or address not in lines[:12]:
            return doc
        if not missing_phone and not re.search(r"(?:[los]\d|\d[los])", address.split("@", 1)[0]):
            return doc
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG"]) as image:
            if image.width * image.height > 10_000_000 or max(image.size) > 6000:
                return doc
            header = image.crop((0, 0, image.width, image.height // 2)).convert("L")
        if address is None:
            address = _recover_address(header)
            if not address:
                return doc
            original = _single_address("\n".join(lines))
            if original and original != address:
                return doc
        reads = [
            _read(
                _rows(header, cutoff), address, missing_phone=missing_phone, recovered=field is None
            )
            for cutoff in (90, 120, 150, 180)
        ]
    except OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning:
        return doc
    fields = dict(doc.fields)
    for index, key in enumerate(("email", "phone")):
        values = [pair[index] for pair in reads if pair[index]]
        if len(values) >= 2 and len(set(values)) == 1:
            fields[key] = ParsedField(value=values[0], confidence=0.55, source="ocr-glyph")
    return doc.model_copy(update={"fields": fields})
