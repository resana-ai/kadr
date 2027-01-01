from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from kadr_common.text import to_ascii_digits
from kadr_intake.image_contacts import (
    _SYSTEM_FONTS,
    _alphabets,
    _distance,
    _nearest,
    _runs,
    _sample,
    _scaled_digits,
)
from kadr_intake.resume_fields import _period

type Interval = tuple[str, str]
type Band = tuple[int, int, int, int]

_MAX_DIGIT_ERROR = 0.28
_ARABIC_FONTS = tuple(
    Path("/usr/share/fonts/truetype/noto") / f"{family}-Regular.ttf"
    for family in ("NotoSansArabic", "NotoNaskhArabic", "NotoKufiArabic")
)


class _InconclusiveMaskError(Exception):
    pass


def _years(tiles: list[Image.Image], height: int) -> set[Interval]:
    matches: set[Interval] = set()
    first = _sample(tiles[0])
    for chars in ("0123456789", "۰۱۲۳۴۵۶۷۸۹", "٠١٢٣٤٥٦٧٨٩"):
        models = list(_alphabets(chars))
        for font in _SYSTEM_FONTS + (() if chars.isascii() else _ARABIC_FONTS):
            models.extend(_scaled_digits(font, chars, height))
        for model in models:
            if not any(
                _distance(first, shape) <= _MAX_DIGIT_ERROR
                for char, shape in model
                if char in chars[1:3]
            ):
                continue
            numbers = []
            total = 0.0
            for index, tile in enumerate(tiles):
                char, error, margin = _nearest(tile, model)
                if error > _MAX_DIGIT_ERROR or margin < 0.06:
                    break
                if (tile.height < 0.7 * height) != (char in "۰٠"):
                    break
                digit = to_ascii_digits(char)
                if index in (0, 4) and digit not in "12":
                    break
                numbers.append(digit)
                total += error
            if len(numbers) != 8 or total / 8 > 0.16:
                continue
            dates = _period(f"{''.join(numbers[:4])} to {''.join(numbers[4:])}")
            if dates and dates[0] != dates[1]:
                matches.add(dates)
                if len(matches) > 1:
                    return matches
    return matches


def _margin_speck(row: Image.Image, bounds: tuple[int, int], gap: int) -> bool:
    left, right = bounds
    if right - left > 2 or gap < row.height:
        return False
    box = row.crop((left, 0, right, row.height)).getbbox()
    return box is not None and box[3] - box[1] <= 2


def _intervals(row: Image.Image) -> Iterator[tuple[int, int, list[Image.Image], int]]:
    columns = list(_runs(row.getprojection()[0]))
    if not 9 <= len(columns) <= 100:
        return
    if len(columns) > 9:
        left_dot = _margin_speck(row, columns[0], columns[1][0] - columns[0][1])
        right_dot = _margin_speck(row, columns[-1], columns[-1][0] - columns[-2][1])
        if left_dot != right_dot:
            columns = columns[1:] if left_dot else columns[:-1]
    crops: dict[tuple[int, int], Image.Image] = {}
    for count in (9, 10, 11):
        if len(columns) < count:
            return
        for start in dict.fromkeys((0, len(columns) - count)):
            span = columns[start : start + count]
            groups = span[:4], span[-4:]
            tiles = []
            for bounds in span[:4] + span[-4:]:
                if bounds not in crops:
                    left, right = bounds
                    cell = row.crop((left, 0, right, row.height))
                    crops[bounds] = cell.crop(cell.getbbox())
                tiles.append(crops[bounds])
            height = max(tile.height for tile in tiles)
            if not 10 <= height <= 75 or min(tiles[0].height, tiles[4].height) < 0.7 * height:
                continue
            if any(tile.width > 1.2 * height for tile in tiles):
                continue
            if not 0.55 * height <= span[-4][0] - span[3][1] <= 5 * height:
                continue
            if any(not 1.1 * height <= g[-1][1] - g[0][0] <= 5.3 * height for g in groups):
                continue
            if any(g[i + 1][0] - g[i][1] > 0.65 * height for g in groups for i in range(3)):
                continue
            yield span[0][0], span[-1][1], tiles, height


def _find(gray: Image.Image, cutoff: int) -> tuple[Band, Interval] | None:
    mask = gray.point(lambda level: 255 if level < cutoff else 0)
    found = None
    checked = 0
    for number, (top, bottom) in enumerate(
        _runs(mask.getprojection()[1], max(3, mask.height // 245))
    ):
        if number >= 40:
            raise _InconclusiveMaskError
        if not 10 <= bottom - top <= 115:
            continue
        row = mask.crop((0, top, mask.width, bottom))
        for left, right, tiles, height in _intervals(row):
            checked += 1
            if checked > 25:
                raise _InconclusiveMaskError
            for pair in _years(tiles, height):
                if found is not None:
                    raise _InconclusiveMaskError
                found = (left, top, right, bottom), pair
    return found


def printed_period(gray: Image.Image, *, corroborate: bool = False) -> tuple[Band, Interval] | None:
    if gray.mode != "L" or max(gray.size) > 6000 or gray.width * gray.height > 10000000:
        return None
    first: tuple[Band, Interval] | None = None
    matches = 0
    try:
        for cutoff in (120, 155, 180, 100, 138, 168, 90, 195, 110, 130, 147, 161, 175, 185, 82):
            if cutoff == 180 and first is None:
                levels = gray.histogram()
                if not any(levels[:155]) or not any(levels[180:]):
                    return None
            found = _find(gray, cutoff)
            if not found:
                continue
            matches += 1
            if first is None:
                first = found
                continue
            if first[1] != found[1]:
                return None
            if any(abs(a - b) > 3 for a, b in zip(first[0], found[0], strict=True)):
                return None
            if not corroborate or matches >= 3:
                return found
    except _InconclusiveMaskError:
        return None
    return None


def printed_years(gray: Image.Image) -> tuple[Image.Image, Interval] | None:
    result = printed_period(gray)
    if not result:
        return None
    (_, top, _, bottom), dates = result
    band = gray.crop((0, top, gray.width, bottom))
    box = band.point(lambda level: 255 if level < 155 else 0).getbbox()
    if not box or box[2] - box[0] > 2200:
        return None
    return band.crop(box), dates
