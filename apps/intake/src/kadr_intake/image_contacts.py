import io
import math
import re
import subprocess
from collections.abc import Iterator
from functools import cache, cached_property, lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageFont, ImageOps

from kadr_common.ocr_scan import aligned_scan
from kadr_common.platform import ParsedDocument, ParsedField
from kadr_common.text import clean_fa, normalize_email, normalize_phone, to_ascii_digits
from kadr_intake.ocr import read_png

_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC = "٠١٢٣٤٥٦٧٨٩"
_ASCII = "0123456789"
_LOCAL_LEN = 11
_INTERNATIONAL_LEN = 13
_EXIT_LEN = 14
_MOBILE_PREFIXES = {_LOCAL_LEN: "09", _INTERNATIONAL_LEN: "+989", _EXIT_LEN: "00989"}
_EMAIL_LABELS = {"email", "e-mail", "ایمیل", "رایانامه", "پست الکترونیک", "پست الکترونیکی"}
_PHONE_LABELS = {
    "mobile",
    "phone",
    "cell",
    "tel",
    "mobile number",
    "شماره همراه",
    "تلفن همراه",
    "موبایل",
    "شماره تماس",
    "همراه",
}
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
    regional = chars.startswith((_DIGITS, _ARABIC))
    fonts = [
        default / ("Vazirmatn-Arabic.woff2" if regional else "Sora-Latin.woff2"),
        apps / "web/public/fonts/Estedad.woff2",
    ]
    return tuple(
        model
        for font in fonts
        if (model := _references(bundled / font.name if bundled.is_dir() else font, chars))
    )


@lru_cache(maxsize=32)
def _digit_height(path: Path, probe: str) -> int:
    if not path.is_file():
        return 0
    font = ImageFont.truetype(path, 40)
    box = font.getmask(probe, mode="L").getbbox()
    return box[3] - box[1] if box else 0


@lru_cache(maxsize=640)
def _digit_model(path: Path, chars: str, size: int) -> Alphabet:
    return _references(path, chars, size)


def _scaled_digits(path: Path, chars: str, height: int) -> tuple[Alphabet, ...]:
    try:
        measured = _digit_height(path, chars[9])
    except OSError, ValueError:
        return ()
    if not measured:
        return ()
    size = round(height * 40 / measured)
    return tuple(_digit_model(path, chars, px) for px in range(size - 2, size + 3))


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


def _header_contrast(gray: Image.Image) -> Image.Image:
    histogram = gray.histogram()
    ink = [level for level, count in enumerate(histogram) if count]
    if ink and ink[0] > 120 and ink[-1] - ink[0] >= 40:
        return ImageOps.autocontrast(gray)
    return gray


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


def _digit_row(glyphs: list[Image.Image]) -> list[Image.Image]:
    if not _LOCAL_LEN <= len(glyphs) <= _EXIT_LEN + 3:
        return []
    height = max(c.height for c in glyphs)
    if not 10 <= height <= 90:
        return []
    digits: list[Image.Image] = []
    separators: list[int] = []
    for glyph in glyphs:
        if glyph.height <= 0.24 * height and glyph.width >= max(0.22 * height, 2 * glyph.height):
            separators.append(len(digits))
        else:
            digits.append(glyph)
    if len(digits) not in _MOBILE_PREFIXES or len(separators) != len(set(separators)):
        return []
    offset = len(digits) - 10
    allowed = {offset + 3, offset + 6}
    if len(digits) != _LOCAL_LEN:
        allowed.add(offset)
    return digits if set(separators) <= allowed else []


def _recognize(glyphs: list[Image.Image], chars: str, height: int) -> set[str]:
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
            (glyph.height / height < 0.7) != (char in {"۰", "٠"})
            for glyph, (char, _, _) in zip(glyphs, reads, strict=True)
        ):
            continue
        digits = to_ascii_digits("".join(char for char, _, _ in reads))
        prefix = _MOBILE_PREFIXES[len(glyphs)]
        if digits.startswith(prefix) and digits[len(prefix) :].isdigit():
            options.add(digits)
    return options


def _mobile(glyphs: list[Image.Image]) -> str | None:
    digits = _digit_row(glyphs)
    if not digits:
        return None
    height = max(c.height for c in digits)
    if len(digits) == _INTERNATIONAL_LEN:
        options = _recognize(digits, _ASCII + "+", height)
        options.update(_recognize(digits, _DIGITS + "+", height))
        options.update(_recognize(digits, _ARABIC + "+", height))
    elif digits[0].height / height < 0.7:
        options = _recognize(digits, _DIGITS, height)
        options.update(_recognize(digits, _ARABIC, height))
    else:
        options = _recognize(digits, _ASCII, height)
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


def _label_value(line: str, labels: set[str]) -> str:
    if line.count(":") != 1:
        return ""
    left, right = (part.strip() for part in line.split(":"))
    if left in labels:
        return right
    return left if right in labels else ""


def _rtl_mobile(lines: list[str]) -> str | None:
    numbers: list[str] = []
    for index, line in enumerate(lines):
        if "@" in line:
            continue
        label = _label_value(line.replace("：", ":"), _PHONE_LABELS)
        if not label and sum(c.isdecimal() for c in line) < 9:
            continue
        if not label or index >= 12 or numbers or not re.search("[آ-ی]", line):
            return None
        numbers.append(to_ascii_digits(label))
    if not numbers:
        return None
    text = re.sub(r"[\u061c\u202a-\u202e\u2066-\u2069]", "", numbers[0])
    match = re.fullmatch(
        r"([0-9]{4})[ –‐‑-]+([0-9]{3})[ –‐‑-]+(09[0-9]{2}|9[0-9]{2}[ –‐‑-]+(?:0098|\+98|98\+))",
        text,
    )
    if not match or match[1].startswith("09"):
        return None
    groups = re.findall("[0-9]+", text)
    prefix = "+" if "+" in text else ""
    return prefix + "".join(reversed(groups))


def _value_row(row: Row, minimum: int, maximum: int) -> Row | None:
    glyphs, band = row
    if not minimum + 3 <= len(glyphs) <= maximum + 25 or not 10 <= band.height <= 96:
        return None
    candidates = []
    for index, glyph in enumerate(glyphs):
        if glyph.width > 0.3 * band.height or not 0.3 <= glyph.height / band.height <= 0.8:
            continue
        dots = list(_runs(glyph.getprojection()[1]))
        if len(dots) != 2 or any(end - start > 0.24 * band.height for start, end in dots):
            continue
        if 2 <= index <= 24 and minimum <= len(glyphs) - index - 1 <= maximum:
            candidates.append((index + 1, len(glyphs)))
        if 2 <= len(glyphs) - index - 1 <= 24 and minimum <= index <= maximum:
            candidates.append((0, index))
    if len(candidates) != 1:
        return None
    start, stop = candidates[0]
    spans = list(_runs(band.getprojection()[0]))
    if len(spans) != len(glyphs):
        return None
    value = band.crop((spans[start][0], 0, spans[stop - 1][1], band.height))
    return glyphs[start:stop], value.crop(value.getbbox())


def _number_rows(header: Image.Image, cutoff: int, size: int) -> Iterator[Row]:
    for row in _rows(header, cutoff):
        value = _value_row(row, size - 1, size + 3)
        if not value:
            continue
        glyphs, band = value
        if band.width > 1200 or not 10 <= band.height <= 90:
            continue
        if any(g.width > 1.35 * band.height for g in glyphs):
            continue
        if len(_digit_row(glyphs)) == size:
            yield glyphs, band


def _confirm_order(header: Image.Image, expected: str) -> str | None:
    phone = normalize_phone(expected)
    if not phone:
        return None
    confirmations = 0
    candidates: list[Image.Image] = []
    for cutoff in (120, 150, 90, 180):
        matches = []
        for glyphs, band in _number_rows(header, cutoff, len(expected)):
            if number := _mobile(glyphs):
                if number != phone:
                    return None
                matches.append(number)
            candidates.append(band)
        if len(matches) > 1:
            return None
        confirmations += len(matches)
    if confirmations >= 2:
        return phone
    if not candidates or not Path("/usr/bin/tesseract").is_file():
        return None
    strip = ImageOps.expand(ImageOps.invert(candidates[0]), border=16, fill=255)
    stream = io.BytesIO()
    strip.save(stream, format="PNG", compress_level=1)
    try:
        for language in ("eng", "fas"):
            raw = read_png(stream.getvalue(), language, "6")
            value = clean_fa(raw[:256].decode("utf-8", errors="replace"))
            if re.sub(r"[ -]", "", to_ascii_digits(value)) == expected:
                return phone
    except OSError, subprocess.SubprocessError:
        return None
    return None


def _pattern_number(
    doc: ParsedDocument, lines: list[str], hint: tuple[int, str] | None
) -> str | None:
    phone = doc.fields.get("phone")
    if (
        not phone
        or phone.source != "pattern"
        or not isinstance(phone.value, str)
        or not hint
        or len(doc.pages) != 1
        or not re.search("[۰-۹٠-٩]", hint[1])
    ):
        return None
    numbers = [row for row in lines if "@" not in row and sum(c.isdecimal() for c in row) >= 9]
    if len(numbers) != 1:
        return None
    printed = re.sub(r"[ -]", "", to_ascii_digits(hint[1]))
    if not re.fullmatch(r"(?:0|\+98|0098)9[0-9]{9}", printed):
        return None
    return printed if normalize_phone(printed) == phone.value else None


def _recheck_pattern(header: Image.Image, printed: str, hint: str) -> str | None:
    original = normalize_phone(printed)
    if not original or not Path("/usr/bin/tesseract").is_file():
        return None
    reads: list[tuple[str, Image.Image]] = []
    for cutoff in (120, 150, 90, 180):
        observed = False
        for glyphs, band in _number_rows(header, cutoff, len(printed)):
            if not (candidate := _mobile(glyphs)):
                continue
            if candidate == original or observed or (reads and reads[0][0] != candidate):
                return None
            reads.append((candidate, band))
            observed = True
    if len(reads) < 3:
        return None
    number, crop = reads[0]
    differences = sum(a != b for a, b in zip(original, number, strict=True))
    if differences != 1:
        groups = re.findall(r"[0-9]+", to_ascii_digits(hint))
        if (
            list(map(len, groups)) != [4, 3, 4]
            or not groups[-1].startswith("09")
            or normalize_phone("".join(reversed(groups))) != number
        ):
            return None
    stream = io.BytesIO()
    ImageOps.expand(ImageOps.invert(crop), border=16, fill=255).save(
        stream, format="PNG", compress_level=1
    )
    try:
        raw = read_png(stream.getvalue(), "fas", "7")
    except OSError, subprocess.SubprocessError:
        return None
    text = clean_fa(raw[:256].decode("utf-8", errors="replace"))
    digits = re.sub(r"[ -]", "", to_ascii_digits(text))
    if len(digits) != len(printed) or not re.fullmatch(r"(?:0|\+98|0098)9[0-9]{9}", digits):
        return None
    return number if normalize_phone(digits) == number else None


def _confirms_phone(phone: str, hint: str) -> bool:
    if len(hint) > 32:
        return False
    groups = re.findall(r"[0-9]+", to_ascii_digits(hint))
    if not groups or max(map(len, groups)) < 3 or not 5 <= sum(map(len, groups)) <= _EXIT_LEN:
        return False
    variants = ("00" + phone[1:],) if groups[0].startswith("00") else (phone[1:], "0" + phone[3:])
    for digits in variants:
        for group in groups:
            if group not in digits:
                break
            digits = digits.partition(group)[2]
        else:
            return True
    return False


def _read(
    rows: list[Row],
    address: str,
    *,
    missing_phone: bool,
    recovered: bool,
    labeled_email: bool,
    phone_hint: tuple[int, str] | None,
) -> tuple[str | None, str | None]:
    addresses = {}
    for i, row in enumerate(rows):
        candidate = _value_row(row, len(address) // 2, len(address)) if labeled_email else row
        if candidate:
            addresses[i] = candidate
    anchors = [i for i, (cells, _) in addresses.items() if _email_line(cells, address)]
    segmented = bool(anchors)
    if not segmented and (missing_phone or recovered):
        anchors = [
            i
            for i, (cells, band) in addresses.items()
            if (
                recovered
                or phone_hint
                or any(0 <= n < len(rows) and _digit_row(rows[n][0]) for n in (i - 1, i + 1))
            )
            and len(address) // 2 <= len(cells) <= len(address)
            and _matches_address(band, address)
        ]
    if len(anchors) != 1:
        return None, None
    anchor = anchors[0]
    email = address if recovered else None
    if segmented and not recovered and not labeled_email:
        email = _checked_email(rows[anchor][0], address)
    phones = set()
    if missing_phone and phone_hint:
        offset, text = phone_hint
        if 0 <= anchor + offset < len(rows):
            number = _value_row(rows[anchor + offset], _LOCAL_LEN, _EXIT_LEN + 3)
            if number and (phone := _mobile(number[0])) and _confirms_phone(phone, text):
                phones.add(phone)
    elif missing_phone:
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
    header.save(stream, format="PNG", compress_level=1)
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


class ScanPage:
    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    @cached_property
    def gray(self) -> Image.Image | None:
        if len(self.raw) > 10 * 1024 * 1024:
            return None
        with Image.open(io.BytesIO(self.raw), formats=["PNG", "JPEG"]) as image:
            if image.width * image.height > 10_000_000 or max(image.size) > 6000:
                return None
            return aligned_scan(image) or image.convert("L")


def image_contacts(doc: ParsedDocument, raw: bytes | ScanPage) -> ParsedDocument:
    page = raw if isinstance(raw, ScanPage) else ScanPage(raw)
    if (
        doc.status != "parsed"
        or doc.method != "ocr"
        or not doc.pages
        or len(page.raw) > 10 * 1024 * 1024
    ):
        return doc
    field = doc.fields.get("email")
    lines = [clean_fa(s).casefold() for s in doc.pages[0][:4000].splitlines() if s.strip()]
    missing_phone = "phone" not in doc.fields
    if sum(s.count("@") for s in lines) > 1:
        return doc
    address = None
    labeled_email = False
    phone_hint = None
    existing = None
    reordered = _rtl_mobile(lines) if missing_phone else None
    if field is not None:
        if field.source != "pattern" or not isinstance(field.value, str):
            return doc
        address = normalize_email(field.value)
        if not address or not address.isascii() or len(address) > 128:
            return doc
        visible = next((i for i, row in enumerate(lines[:12]) if "@" in row), None)
        if visible is None:
            return doc
        labeled_email = lines[visible] != address
        if (
            not reordered
            and labeled_email
            and _label_value(lines[visible], _EMAIL_LABELS) != address
        ):
            return doc
        labeled = [
            (i - visible, text)
            for i, line in enumerate(lines[:12])
            if (text := _label_value(line, _PHONE_LABELS))
        ]
        if len(labeled) == 1 and abs(labeled[0][0]) == 1:
            phone_hint = labeled[0]
        elif labeled:
            missing_phone = False
        existing = _pattern_number(doc, lines, phone_hint)
        if (
            not reordered
            and not existing
            and not missing_phone
            and not re.search(r"(?:[los]\d|\d[los])", address.split("@", 1)[0])
        ):
            return doc
    try:
        source = page.gray
        if source is None:
            return doc
        header = _header_contrast(source.crop((0, 0, source.width, source.height // 2)))
        if existing and phone_hint:
            if alternate := _recheck_pattern(header, existing, phone_hint[1]):
                proposed = ParsedField(value=alternate, confidence=0.45, source="ocr")
                doc = doc.model_copy(update={"fields": {**doc.fields, "phone": proposed}})
            if labeled_email:
                return doc
        if reordered:
            phone = _confirm_order(header, reordered)
            if phone:
                recovered = ParsedField(value=phone, confidence=0.5, source="ocr-glyph")
                doc = doc.model_copy(update={"fields": {**doc.fields, "phone": recovered}})
            if address and labeled_email:
                return doc
            missing_phone = False
        if address is None:
            address = _recover_address(header)
            if not address:
                return doc
            original = _single_address("\n".join(lines))
            if original and original != address:
                return doc
        reads = [
            _read(
                _rows(header, cutoff),
                address,
                missing_phone=missing_phone,
                recovered=field is None,
                labeled_email=labeled_email,
                phone_hint=phone_hint,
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
