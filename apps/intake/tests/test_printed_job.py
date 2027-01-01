import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from kadr_intake import ocr, printed_job
from kadr_intake.printed_job import can_confirm_job, confirm_printed_job
from kadr_intake.printed_rows import lettering, split_rtl

TITLE = "سرپرست تعمیرات"
COMPANY = "تجهیزات مهتاب"
NAME = "شادی کیانی"
HEAD = "تجربه کاری"
ROLE = f"نقش: {TITLE}"
PLACE = f"نام شرکت: {COMPANY}"
PAGE = f"{NAME}\n{HEAD}\nنقش: ؟\n{PLACE}\nمدت فعالیت: ۱۳۹۶ تا ۱۴\nمهارت‌ها"


def _scan(*, sidebar: bool = False, duplicate: bool = False) -> Image.Image:
    source = Path(__file__).resolve().parents[2] / "platform/src/kadr_platform/web/static/fonts"
    font = ImageFont.truetype(source / "Sora-Latin.woff2", 32)
    page = Image.new("L", (960, 500), 255)
    draw = ImageDraw.Draw(page)
    draw.rectangle((470, 120, 770, 142), fill=0)
    for top in (180, 235):
        if sidebar:
            draw.rectangle((18, top, 165, top + 23), fill=77)
        draw.rectangle((360, top, 600, top + 23), fill=0)
        draw.rectangle((620, top, 780, top + 23), fill=0)
        for delta in (4, 14):
            draw.rectangle((610, top + delta, 612, top + delta + 2), fill=0)
    draw.text((410, 295), "1401-1396", font=font, fill=0)
    if duplicate:
        draw.text((410, 400), "1401-1396", font=font, fill=0)
    return page


def _group(views: list[str]) -> list[str]:
    full, scaled, tag, value, enlarged = views
    return [full, scaled, "", "", "", tag, "", "", value, enlarged, "", "", ""]


@pytest.mark.parametrize("sidebar", [False, True])
@pytest.mark.parametrize("reversed_rows", [False, True])
def test_confirm_single_job_from_two_dates_and_independent_value_crops(
    sidebar: bool, reversed_rows: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    scan = _scan(sidebar=sidebar)
    before = scan.tobytes()
    role = ["نقش: ؟", "نقش: ؟", "نقش", TITLE, TITLE.replace("ی", "ي")]
    company = [PLACE, PLACE, "نام شرکت", COMPANY, COMPANY]
    replies = _group(company) + _group(role) if reversed_rows else _group(role) + _group(company)

    def batch(tiles: list[Image.Image]) -> list[str]:
        calls.append("cells")
        assert len(tiles) == len(replies)
        for tile in tiles:
            assert tile.mode == "L"
            assert tile.width <= 880
            assert 77 not in set(tile.tobytes()) or len(set(tile.tobytes())) > 8
        return replies

    monkeypatch.setattr(printed_job, "read_cells", batch)
    calls = []

    def read(pixels: bytes, mode: str) -> str:
        calls.append(mode)
        with Image.open(io.BytesIO(pixels)) as crop:
            assert crop.width * crop.height <= 1600000
            assert crop.width <= 668
            if mode == "6":
                assert 77 not in set(crop.tobytes())
        if mode != "7":
            return f"{HEAD}\n{PLACE}" if mode == "6" else HEAD
        pytest.fail("single cell read")

    result = confirm_printed_job(scan, PAGE, NAME, read)
    assert result is not None
    assert result.value == [{"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}]
    assert result.source == "ocr-layout"
    assert result.confidence <= 0.4
    assert calls == ["6", "11", "cells"]
    assert scan.tobytes() == before


def _unused(_: bytes, mode: str) -> str:
    pytest.fail(f"unexpected OCR pass in mode {mode}")


@pytest.mark.parametrize(
    "merged",
    [
        f"{ROLE} ایمیل: editor@example.test",
        f"{TITLE} :نقش editor@example.test :ایمیل",
        f"۰۹۰۰۰۰۰۰۰۰۰ :موبایل {TITLE} :نقش",
        f"{ROLE} | موبایل: ۰۹۰۰۰۰۰۰۰۰۰",
    ],
)
def test_read_the_job_column_when_the_contact_cell_is_on_either_side(
    merged: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = f"{NAME}\n{HEAD} اطلاعات تماس\n{merged}\n{PLACE}\n۱۳۹۶ تا ۱۴۰۱"
    scope = printed_job._scope(page)
    assert HEAD in scope
    assert printed_job._frame(scope) == {"title": TITLE, "company": COMPANY}
    replies = _group([ROLE, ROLE, "نقش", TITLE, TITLE]) + _group(
        [PLACE, PLACE, "نام شرکت", COMPANY, COMPANY]
    )
    monkeypatch.setattr(printed_job, "read_cells", lambda _: replies)
    result = confirm_printed_job(_scan(sidebar=True), page, NAME, lambda *_: PLACE)
    assert result is not None
    assert result.value == [{"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}]
    changed = page.replace(TITLE, "طراح صنعتی")
    assert confirm_printed_job(_scan(sidebar=True), changed, NAME, lambda *_: PLACE) is None


def test_a_merged_employer_still_conflicts_with_a_second_employer() -> None:
    page = PAGE.replace(PLACE, f"{COMPANY} :کارفرما | email: editor@example.test")
    assert printed_job._frame(printed_job._scope(page)) == {"title": "؟", "company": COMPANY}
    assert not can_confirm_job(page + "\nنام سازمان: دفتر دیگر")


@pytest.mark.parametrize(
    "side",
    [
        "موبایل: ۱۳۹۶ تا ۱۴۰۱",
        "موبایل: ۱۲۳",
        "ایمیل: ناقص",
        "آموزش: editor@example.test",
        "تلفن همراه: ۰۹۰۰۰۰۰۰۰۰۰",
        "سمت: مسئول فروش",
        "نام سازمان: شرکت دیگر",
        "ایمیل: editor@example.test سمت: مسئول فروش",
    ],
)
def test_a_second_column_cannot_hide_other_fields_or_ambiguous_text(side: str) -> None:
    page = PAGE.replace("نقش: ؟", f"{ROLE} {side}")
    assert not can_confirm_job(page)
    assert confirm_printed_job(_scan(sidebar=True), page, NAME, _unused) is None


@pytest.mark.parametrize(
    "text",
    [
        PAGE + "\n" + PAGE,
        PAGE + "\n" + PLACE,
        PAGE + "\n" + ROLE,
        PAGE + "\nمدت اشتغال: ۱۳۸۹ تا ۱۳۹۵",
        PAGE + "\n۲۰۲۲ تا ۲۰۲۳",
        PAGE + "\n" + "الف" * 150,
        PAGE.replace(HEAD, "سوابق تحصیلی"),
        PAGE.replace(PLACE, "مهارت‌ها\n" + PLACE),
        PAGE.replace(PLACE, PLACE + ":نقش: مدیر"),
        NAME + "\nتحصیلات\nتاریخ: ۱۳۹۵ تا ۱۳۹۷",
        "الف\n" * 210 + PAGE,
        "الف" * 7000 + PAGE,
    ],
)
def test_unscoped_or_multiple_jobs_do_not_launch_recognition(text: str) -> None:
    assert not can_confirm_job(text)
    assert confirm_printed_job(Image.new("L", (300, 500)), text, NAME, _unused) is None


def test_ambiguous_or_conflicting_calendar_has_no_field_reads() -> None:
    assert can_confirm_job(PAGE)
    assert confirm_printed_job(_scan(duplicate=True), PAGE, NAME, _unused) is None
    assert confirm_printed_job(_scan(), PAGE.replace("۱۳۹۶", "۱۳۹۸"), NAME, _unused) is None
    assert confirm_printed_job(_scan(), PAGE.replace("۱۴\n", "اکنون\n"), NAME, _unused) is None
    assert confirm_printed_job(Image.new("RGB", (200, 400)), PAGE, NAME, _unused) is None
    assert confirm_printed_job(Image.new("L", (6001, 10)), PAGE, NAME, _unused) is None
    assert confirm_printed_job(Image.new("L", (600, 900), 255), PAGE, NAME, _unused) is None


@pytest.mark.parametrize("case", ["weak", "two", "absent", "dotted_word"])
def test_value_boundary_must_be_a_single_stable_colon(case: str) -> None:
    row = Image.new("L", (280, 24), 255)
    draw = ImageDraw.Draw(row)
    draw.rectangle((0, 0, 140, 23), fill=0)
    draw.rectangle((180, 0, 279, 23), fill=0)
    if case != "absent":
        for x in (150, 160) if case == "two" else (150,):
            for y in (4, 9, 14) if case == "dotted_word" else (4, 14):
                draw.rectangle((x, y, x + 2, y + 2), fill=140 if case == "weak" else 0)
    assert split_rtl(row) is None


@pytest.mark.parametrize(
    "case",
    [
        "other_section",
        "other_calendar",
        "repeated_company",
        "role_disagreement",
        "source_disagreement",
        "isolated_disagreement",
        "only_one_read",
        "same_label_twice",
        "changing_label",
        "applicant",
        "same_value",
        "no_label",
        "no_values",
    ],
)
def test_conflicts_and_single_readings_cannot_supply_a_record(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        printed_job, "printed_period", lambda _: ((410, 300, 580, 324), ("1396", "1401"))
    )
    panel = {
        "other_section": "تحصیلات",
        "other_calendar": "دوره خدمت: ۱۳۸۰ تا ۱۳۸۵",
        "repeated_company": f"{PLACE}\n{PLACE}",
        "role_disagreement": "نقش: حسابدار",
    }.get(case, HEAD)
    role = {
        "isolated_disagreement": [ROLE, ROLE, "نقش", "حسابدار", "حسابدار"],
        "only_one_read": [ROLE, "", "", "", ""],
        "same_label_twice": [PLACE, PLACE, "نام شرکت", COMPANY, COMPANY],
        "changing_label": [ROLE, ROLE, "نام شرکت", TITLE, TITLE],
        "same_value": [f"نقش: {COMPANY}"] * 2 + ["نقش", COMPANY, COMPANY],
        "no_label": ["", "", "", TITLE, TITLE],
        "no_values": ["نقش: ؟", "نقش: ؟", "نقش", "؟", "؟"],
    }.get(case, [ROLE, ROLE, "نقش", TITLE, TITLE])
    replies = _group(role) + _group([PLACE, PLACE, "نام شرکت", COMPANY, COMPANY])
    monkeypatch.setattr(printed_job, "read_cells", lambda _: replies)

    def read(_: bytes, mode: str) -> str:
        assert mode in {"6", "11"}
        return panel

    name = TITLE if case == "applicant" else NAME
    page = PAGE.replace("نقش: ؟", "نقش: نویسنده") if case == "source_disagreement" else PAGE
    assert confirm_printed_job(_scan(), page, name, read) is None


@pytest.mark.parametrize("boundary", ["آموزش", "مهارت‌ها", ""])
def test_inline_history_is_not_a_labeled_column_panel(boundary: str) -> None:
    page = f"{HEAD}\n{boundary}\n{TITLE} {COMPANY} ۱۳۹۶ تا ۱۴۰۱"
    assert not can_confirm_job(page)
    assert confirm_printed_job(_scan(), page, NAME, _unused) is None


@pytest.mark.parametrize("suffix", [b"", b"\f"])
def test_cell_reader_encodes_only_pixels_in_order(
    suffix: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = Image.new("L", (90, 40), 10)
    first.info["icc_profile"] = b"private-data"
    tiles = [first, Image.new("L", (126, 50), 170), Image.new("L", (212, 80), 255)]

    def invoke(
        command: list[str], *, input: bytes, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        assert command == ["/usr/bin/tesseract", "stdin", "stdout", "-l", "fas", "--psm", "7"]
        assert kwargs["check"] is True
        assert kwargs["timeout"] == 2
        assert kwargs["env"] == {"LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"}
        assert b"private-data" not in input
        with Image.open(io.BytesIO(input), formats=["TIFF"]) as packed:
            for index, tile in enumerate(tiles):
                packed.seek(index)
                assert packed.size == tile.size
                assert packed.tobytes() == tile.tobytes()
        return subprocess.CompletedProcess(command, 0, b"A\n\f\fB\n" + suffix)

    monkeypatch.setattr(subprocess, "run", invoke)
    assert ocr.read_cells(tiles) == ["A", "", "B"]
    assert first.info["icc_profile"] == b"private-data"


@pytest.mark.parametrize("result", [b"one", b"one\ftwo\fthree\f", b"\xff\fB\f"])
def test_cell_alignment_is_required(result: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 0, result)
    )
    assert ocr.read_cells([Image.new("L", (18, 60))] * 2) == []


def test_oversized_or_color_batches_do_not_launch_ocr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("unexpected recognition"))
    for batch in (
        [],
        [Image.new("RGB", (100, 20))],
        [Image.new("L", (20, 30))] * 37,
        [Image.new("L", (1601, 1000))],
        [Image.new("L", (1000, 1000))] * 8,
    ):
        assert ocr.read_cells(batch) == []


def test_readings_cannot_cross_an_empty_or_multiline_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    group = _group([ROLE, ROLE, "نقش", TITLE, TITLE])
    batch = group + _group([PLACE, PLACE, "نام شرکت", COMPANY, COMPANY])
    for malformed in (batch[:-1], [*batch[1:], "", ""], [f"{ROLE}\n{PLACE}"] * len(batch)):
        monkeypatch.setattr(printed_job, "read_cells", lambda _, answers=malformed: answers)
        assert confirm_printed_job(_scan(), PAGE, NAME, lambda *_: HEAD) is None


@pytest.mark.parametrize(
    ("word", "kind"), [("سمت", "title"), ("نام کارفرما", "company"), ("تحصیلات", "")]
)
def test_bold_labels_use_the_printed_weight_without_guessing_unknown_words(
    word: str, kind: str
) -> None:
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    if not path.is_file():
        pytest.skip("Run on the intake image with system typefaces")
    font = ImageFont.truetype(path, 40)
    page = Image.new("L", (480, 96), 255)
    ImageDraw.Draw(page).text((10, 12), word, fill=0, font=font, direction="rtl")
    box = ImageOps.invert(page).getbbox()
    assert box is not None
    row = page.filter(ImageFilter.GaussianBlur(0.6)).crop(box)
    score = lettering(row, word, label=True)
    assert score is not None
    assert score < 0.1
    assert printed_job._ink_label(row) == kind


def test_only_a_confident_label_shape_can_replace_an_unreadable_tag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cell = Image.new("L", (160, 28), 255)

    def distance(_: Image.Image, word: str, *, label: bool) -> float | None:
        assert label
        return {"سمت": 0.26, "نام شرکت": 0.29}.get(word)

    monkeypatch.setattr(printed_job, "lettering", distance)
    assert printed_job._ink_label(cell) == ""
    monkeypatch.setattr(
        printed_job, "lettering", lambda _, text, **kwargs: 0.22 if text == "سمت" else None
    )
    assert printed_job._ink_label(cell) == "title"


def test_extra_cells_can_confirm_a_partial_reading_but_cannot_swap_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _group([ROLE, "", "نقش", "", ""]) + _group(
        [PLACE, PLACE, "نام شرکت", COMPANY, COMPANY]
    )
    detail = [ROLE, "", "نقش", TITLE, "", PLACE, "", "نام شرکت", COMPANY, ""]
    for conflicting in (False, True):
        other = list(detail)
        if conflicting:
            other[2] = "نام شرکت"
        answers = iter([original, other])
        monkeypatch.setattr(printed_job, "read_cells", lambda _, batches=answers: next(batches))
        found = confirm_printed_job(_scan(), PAGE, NAME, lambda *_: HEAD)
        if conflicting:
            assert found is None
        else:
            assert found is not None
            assert found.value == [
                {"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}
            ]


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize(
    "case", ["confirmed", "conflict", "no_label", "duplicate", "no_value", "count_once"]
)
def test_a_late_label_uses_earlier_values_only_from_its_own_row(
    index: int, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = PAGE.replace(PLACE, "نام شرکت: ؟")
    rows = [(ROLE, "نقش", TITLE), (PLACE, "نام شرکت", COMPANY)]
    first = [_group([line, line, tag, word, word]) for line, tag, word in rows]
    detail = [[""] * 5 for _ in rows]
    line, tag, word = rows[index]
    isolated = "پژوهشگر" if case == "conflict" else word
    first[index] = _group(["", "", "", isolated, isolated])
    if case == "count_once":
        first[index] = _group(["", "", tag, word, ""])
    detail[index] = {
        "confirmed": [line, "", "", "", ""],
        "conflict": [line, line, tag, "", ""],
        "no_label": ["", "", "", word, word],
        "duplicate": [rows[1 - index][0], "", "", "", ""],
        "no_value": ["", "", tag, "", ""],
        "count_once": ["", "", tag, "", ""],
    }[case]
    batches = [first[0] + first[1], detail[0] + detail[1]]

    def batch(views: list[Image.Image]) -> list[str]:
        replies = batches.pop(0)
        assert len(views) == len(replies)
        return replies

    monkeypatch.setattr(printed_job, "read_cells", batch)
    monkeypatch.setattr(printed_job, "lettering", lambda *args, **kwargs: None)
    result = confirm_printed_job(_scan(sidebar=True), page, NAME, lambda *_: HEAD)
    assert not batches
    if case == "confirmed":
        assert result is not None
        assert result.value == [{"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}]
    else:
        assert result is None


@pytest.mark.parametrize(
    "history",
    [
        "مدت فعالیت: ۱۳۹۸ تا ۱۴۰۱",
        "مدت فعالیت: ۱۳۹۸ تا ۱۴",
        "مدت فعالیت: ۱۳۹۶ تا امروز",
        "مدت فعالیت: ۱۳۹۸ ت ۱۴۰۱ کنون",
        "مدت فعالیت: ۱۳۹۸ تا ۱۴۰\nتاریخ: ۱۳۹۸",
        "مدت فعالیت: ۱۳۹۸ تا ۱۴۰\nسال ۱۳۹۹",
        "مدت فعالیت: ۲۰۲۱ تا ۲۰۲۲",
        "مدت فعالیت: ۱۳۸۷ ت ۱۴۰۱",
        "۱۳۹۸ ت ۱۴۰۱",
    ],
)
def test_do_not_reconcile_unrelated_or_competing_dates(history: str) -> None:
    assert not printed_job._damaged_period(history.splitlines(), ("1396", "1401"))


@pytest.mark.parametrize("damaged", ["۱۳۹۸ ت ۱۴۰۱", "۱۴۰۱ ت ۱۳۹۸", "۱۳۹۸ تا ۱۴۰"])
def test_corrupt_unparseable_date_text_requires_the_printed_dates(
    damaged: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = _group([ROLE, ROLE, "نقش", TITLE, TITLE]) + _group(
        [PLACE, PLACE, "نام شرکت", COMPANY, COMPANY]
    )
    monkeypatch.setattr(printed_job, "read_cells", lambda _: replies)
    text = PAGE.replace("۱۳۹۶ تا ۱۴", damaged)
    result = confirm_printed_job(_scan(), text, NAME, lambda *args: HEAD)
    assert result is not None
    assert result.value == [{"title": TITLE, "company": COMPANY, "from": "1396", "to": "1401"}]
    assert result.confidence <= 0.4


@pytest.mark.parametrize(
    ("period", "section", "allowed"),
    [
        ("مدت فعالیت: ۱۳۹۶ تا ۱۴۰۱", "", True),
        ("۱۳۹۶ تا ۱۴۰۱", HEAD, True),
        ("۱۳۹۶ تا ۱۴۰۱", "", False),
        ("مدت فعالیت: ۱۳۹۶ تا ۱۴۰۱", "مهارت‌ها", False),
        ("مدت فعالیت: ۱۳۹۶ تا اکنون", HEAD, False),
        ("مدت فعالیت: ۱۳۹۸ تا ۱۴۰۱", HEAD, False),
    ],
)
def test_recover_an_independent_job_anchor_from_one_column(
    monkeypatch: pytest.MonkeyPatch, period: str, section: str, allowed: bool
) -> None:
    image = _scan(sidebar=True)
    found = printed_job.printed_period(image)
    assert found is not None
    band, dates = found
    rows = printed_job.above_period(image, band)

    def batch(tiles: list[Image.Image]) -> list[str]:
        assert len(tiles) == 8
        assert all(tile.width <= 860 for tile in tiles)
        return [period] * 4 + [section] * 4

    monkeypatch.setattr(printed_job, "read_cells", batch)
    assert printed_job._printed_anchor(image, band, rows, dates) == allowed


def test_damaged_history_heading_requires_a_complete_local_panel() -> None:
    local = f"نقش: {TITLE}\nسازنان: {COMPANY}\nمدت: ۱۳۹۶ تا ۱۴۰۱"
    assert can_confirm_job(local)
    assert not can_confirm_job(local.replace("۱۳۹۶ تا ۱۴۰۱", "۱۳۹۶"))
    assert not can_confirm_job(local.replace("سازنان:", "سازنان"))
    assert not can_confirm_job(local.replace("سازنان:", "مهارت‌ها\nسازنان:"))


@pytest.mark.parametrize(
    ("history", "matches"),
    [
        ("مدت فعالیت: ۱۳۹۶ ت ۱۴۰۰۱", True),
        ("مدت فعالیت: ۱۴۰۱ ت ۱۳۶۹۶", True),
        ("مدت فعالیت: ۱۳۹۶ ت ۲۴۰۸", True),
        ("مدت فعالیت: ۱۳۹۶ ت ۱۴۵۲", False),
        ("مدت فعالیت: ۱۳۹۶ ت ۲۰۲۲", False),
        ("مدت فعالیت: ۱۳۹۶ تا اکنون", False),
        ("مدت فعالیت: ۱۳۹۶ ت ۱۴۰۰۱ امروز", False),
        ("مدت فعالیت: ۱۳۹۶ ت ۱۴۰۰۱\n۱۳۹۲ تا ۱۳۹۴", False),
    ],
)
def test_only_a_damaged_single_calendar_can_have_a_spurious_digit(
    history: str, matches: bool
) -> None:
    assert printed_job._damaged_period(history.splitlines(), ("1396", "1401")) is matches


@pytest.mark.parametrize(
    "change",
    [
        "confirmed",
        "short",
        "two_employers",
        "unrelated",
        "other_title",
        "wrong_date",
        "candidate",
        "clean_employer",
        "no_isolated",
        "no_labeled",
        "competing",
        "single_vote",
    ],
)
def test_rescue_an_ocr_fragment_only_with_two_independent_company_readings(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = "تجهیزات xzz"
    if change == "short":
        old = "ت xy"
    elif change == "unrelated":
        old = "وزارت rs"
    elif change == "clean_employer":
        old = "تجهیزات باران"
    text = f"{NAME}\n{HEAD}\n{ROLE}\nنام شرکت: {old}\nمدت فعالیت: ۱۳۹۶ تا ۱۴۰۱"
    if change == "two_employers":
        text += "\n" + PLACE
    original = {"title": TITLE, "company": old, "from": "1396", "to": "1401"}
    if change == "wrong_date":
        original["to"] = "1402"
    item = _group([ROLE, ROLE, "نقش", TITLE, TITLE])
    if change == "other_title":
        item = _group(["نقش: مسئول دفتر", "نقش: مسئول دفتر", "نقش", "مسئول دفتر", "مسئول دفتر"])
    firm = _group([PLACE, PLACE, "نام شرکت", COMPANY, COMPANY])
    if change == "no_isolated":
        firm[8:10] = ["", ""]
    elif change == "no_labeled":
        firm[:2] = ["", ""]
    elif change == "competing":
        firm[10:12] = ["تجهیزات باران", "تجهیزات باران"]
    elif change == "single_vote":
        firm[9] = ""

    def read(cells: list[Image.Image]) -> list[str]:
        return item + firm if len(cells) == 26 else [""] * len(cells)

    monkeypatch.setattr(printed_job, "read_cells", read)
    before = original.copy()
    result = printed_job.recheck_employer(
        _scan(), text, COMPANY if change == "candidate" else NAME, original
    )
    assert original == before
    if change == "confirmed":
        assert result is not None
        assert result.value == [{**original, "company": COMPANY}]
        assert result.source == "ocr-layout"
        assert result.confidence <= 0.4
    else:
        assert result is None
