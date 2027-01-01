from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from kadr_intake import printed_years as visual

_FONTS = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
_DATES = ("1392", "1396")
_ROW = (75, 60, 265, 90)


def _persian_dates(level: int) -> Image.Image:
    font = ImageFont.truetype(_FONTS / "Vazirmatn-Arabic.woff2", 40)
    page = Image.new("L", (620, 180), 255)
    draw = ImageDraw.Draw(page)
    x = 75
    for year in ("۱۳۹۶", "۱۳۹۲"):
        for digit in year:
            left, _, right, _ = draw.textbbox((0, 0), digit, font=font)
            draw.text((x - left, 40), digit, fill=0, font=font)
            x += right - left + 3
        if year == "۱۳۹۶":
            draw.rectangle((x + 3, 68, x + 18, 70), fill=0)
            x += 25
    return page.point(lambda value: level if value < 143 else 255)


@pytest.mark.parametrize("ink", [0, 135])
def test_faded_and_dark_persian_dates_keep_chronological_order(ink: int) -> None:
    page = _persian_dates(ink)
    seen = visual.printed_years(page)
    assert seen is not None
    assert seen[1] == _DATES
    assert seen[0].getextrema() == (ink, 255)


def test_only_one_readable_mask_is_insufficient() -> None:
    assert visual.printed_period(_persian_dates(165)) is None


@pytest.mark.parametrize("side", ["left", "right"])
def test_lone_margin_speck_preserves_the_years_when_a_label_abuts_the_other_edge(
    side: str,
) -> None:
    page = _persian_dates(0)
    draw = ImageDraw.Draw(page)
    if side == "left":
        draw.rectangle((390, 59, 550, 74), fill=0)
        draw.point((8, 66), fill=0)
    else:
        draw.rectangle((3, 59, 47, 74), fill=0)
        draw.point((545, 66), fill=0)
    found = visual.printed_period(page)
    assert found is not None
    assert found[1] == _DATES
    assert found[0][0] > 47
    assert found[0][2] < 390


@pytest.mark.parametrize("extra", ["digit", "two_specks", "another_row"])
def test_margin_tolerance_never_discards_a_digit_or_chooses_between_dates(extra: str) -> None:
    page = Image.new("L", (620, 400), 255)
    page.paste(_persian_dates(0), (0, 0))
    draw = ImageDraw.Draw(page)
    draw.rectangle((390, 59, 550, 74), fill=0)
    if extra == "digit":
        draw.rectangle((9, 55, 13, 76), fill=0)
    else:
        draw.point((8, 66), fill=0)
        if extra == "two_specks":
            draw.point((23, 66), fill=0)
        else:
            page.paste(_persian_dates(0), (0, 180))
    assert visual.printed_period(page) is None


@pytest.mark.parametrize("extra_y", [60, 64])
@pytest.mark.parametrize("extra_dates", [_DATES, ("1392", "1397")])
@pytest.mark.parametrize("missing", [120, 155])
def test_an_extra_reading_requires_same_years_in_the_same_place(
    monkeypatch: pytest.MonkeyPatch, missing: int, extra_dates: visual.Interval, extra_y: int
) -> None:
    extra = (75, extra_y, 265, 90), extra_dates
    visited: list[int] = []

    def observe(_: Image.Image, cutoff: int) -> tuple[visual.Band, visual.Interval] | None:
        visited.append(cutoff)
        if cutoff == missing:
            return None
        return extra if cutoff == 180 else (_ROW, _DATES)

    monkeypatch.setattr(visual, "_find", observe)
    result = visual.printed_period(Image.new("L", (400, 200)))
    assert result == (extra if extra == (_ROW, _DATES) else None)
    assert visited == [120, 155, 180]


@pytest.mark.parametrize("case", ["blank", "agree", "disagree", "repeat", "too_many_rows"])
def test_clear_conflicting_and_incomplete_scans_do_not_trigger_a_third_pass(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    page = Image.new("L", (620, 500), 255)
    if case in {"agree", "repeat", "too_many_rows"}:
        page.paste(_persian_dates(0), (0, 0))
    if case == "repeat":
        page.paste(_persian_dates(135), (0, 180))
    if case == "too_many_rows":
        draw = ImageDraw.Draw(page)
        for y in range(180, 480, 7):
            draw.line((50, y, 140, y), fill=135)
    read = visual._find
    visited: list[int] = []

    def observe(image: Image.Image, cutoff: int) -> tuple[visual.Band, visual.Interval] | None:
        visited.append(cutoff)
        if case == "disagree":
            return _ROW, _DATES if cutoff == 120 else ("1392", "1397")
        return read(image, cutoff)

    monkeypatch.setattr(visual, "_find", observe)
    assert (visual.printed_period(page) is not None) == (case == "agree")
    assert visited == [120, 155]


@pytest.mark.parametrize("changed", [False, True])
def test_broken_edges_need_two_matching_observations_in_the_same_row(
    monkeypatch: pytest.MonkeyPatch, changed: bool
) -> None:
    observed: list[int] = []

    def irregular(_: Image.Image, cutoff: int) -> tuple[visual.Band, visual.Interval] | None:
        observed.append(cutoff)
        if cutoff == 100:
            return _ROW, _DATES
        if cutoff == 168:
            return _ROW, (("1391", "1396") if changed else _DATES)
        return None

    monkeypatch.setattr(visual, "_find", irregular)
    result = visual.printed_period(_persian_dates(0))
    assert result == (None if changed else (_ROW, _DATES))
    assert observed == [120, 155, 180, 100, 138, 168]


@pytest.mark.parametrize(
    "third", [None, (_ROW, _DATES), ((75, 100, 265, 130), _DATES), (_ROW, ("1392", "1399"))]
)
def test_damaged_line_needs_a_third_read_in_place(
    monkeypatch: pytest.MonkeyPatch, third: tuple[visual.Band, visual.Interval] | None
) -> None:
    def observe(_: Image.Image, cutoff: int) -> tuple[visual.Band, visual.Interval] | None:
        if cutoff in {120, 155}:
            return _ROW, _DATES
        return third if cutoff == 138 else None

    monkeypatch.setattr(visual, "_find", observe)
    result = visual.printed_period(_persian_dates(0), corroborate=True)
    assert result == ((_ROW, _DATES) if third == (_ROW, _DATES) else None)
