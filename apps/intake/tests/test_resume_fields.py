import pytest

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake.handler import RESUME_TYPES, contact_from, fields_payload, resume_image


def document(text: str, **fields: ParsedField) -> ParsedDocument:
    return ParsedDocument(document_id="doc", status="parsed", pages=[text], fields=fields)


def test_labeled_name_and_positions_have_evidence_and_need_review() -> None:
    doc = document(
        "نام و نام خانوادگی: مهسا گودرزی\n"
        "سوابق حرفه‌ای\n"
        "طراح وب | آسمان | ۱۳۹۸ تا ۱۴۰۱\n"
        "تحلیلگر در نیلوفر از ۱۴۰۱ تا اکنون\n"
        "تحصیلات\nکارشناسی | دانشگاه | ۱۳۹۲ تا ۱۳۹۶"
    )
    name, emails, phones = contact_from(doc)
    assert (name, emails, phones) == ("مهسا گودرزی", [], [])
    fields = fields_payload(doc)
    assert fields["name"]["confidence"] < 0.7
    assert fields["experience"]["confidence"] < 0.7
    assert fields["experience"]["value"] == [
        {"title": "طراح وب", "company": "آسمان", "from": "1398", "to": "1401"},
        {"title": "تحلیلگر", "company": "نیلوفر", "from": "1401", "to": "اکنون"},
    ]
    assert not doc.fields


def test_reverse_pdf_labels_are_handled_without_guessing_numbers() -> None:
    doc = document(
        "کیوان شادی:نام\n۴۹۰۰۰۰۰۰۰۹۰\nسوابق شغلی\n۹۹۳۱ تا ۲۰۴۱— سازمان — کارشناس برنامه‌ریزی",
        phone=ParsedField(value="+989000000090", confidence=0.95, source="pattern"),
    )
    assert contact_from(doc) == ("کیوان شادی", [], ["+989000000094"])
    assert fields_payload(doc)["experience"]["value"] == [
        {"title": "کارشناس برنامه‌ریزی", "company": "سازمان", "from": "1399", "to": "1402"},
    ]
    assert fields_payload(doc)["phone"]["confidence"] < 0.7


@pytest.mark.parametrize(
    "row",
    [
        "مهندس شبکه | سپهر | ۱۳۹۶ - ۱۴۰۱",
        "مهندس شبکه — سپهر — ۱۳۹۶—۱۴۰۱",
        "مهندس شبکه - سپهر - ۱۳۹۶ – ۱۴۰۱",
        "۱۴۰۱ − ۱۳۹۶ • سپهر • مهندس شبکه",
        "۱۳۹۶ – ۱۴۰۱ | سپهر | مهندس شبکه",
    ],
)
@pytest.mark.parametrize("method", ["text", "ocr"])
def test_year_dashes_are_distinct_from_work_history_columns(row: str, method: str) -> None:
    page = f"سوابق کاری\n{row}\nتحصیلات\nمهندس شبکه | دانشگاه | ۱۳۹۲ - ۱۳۹۵"
    doc = document(page)
    doc.method = method
    field = fields_payload(doc)["experience"]
    assert field["value"] == [
        {"title": "مهندس شبکه", "company": "سپهر", "from": "1396", "to": "1401"}
    ]
    assert field["confidence"] < 0.7
    assert doc.pages == [page]
    assert not doc.fields


@pytest.mark.parametrize(
    "range_text", ["1396 | 1401", "1396 • 1401", "1396 – 2020", "1396 – 1401 | 1403"]
)
def test_ambiguous_columns_cannot_become_a_date_range(range_text: str) -> None:
    doc = document(f"سوابق کاری\nمهندس شبکه | سپهر | {range_text}")
    doc.method = "ocr"
    assert "experience" not in fields_payload(doc)


@pytest.mark.parametrize(
    "text",
    [
        "سوابق کاری\nتوسعه خدمات مشتری\nمدیریت فروش",
        "نام: سارا رضایی\nنام: ندا نوروزی",
        "تاریخ تولد: ۱۳۶۵\nتحصیلات\nمهندس | دانشگاه | ۱۳۸۹ تا ۱۳۹۳",
        "نام: علی <script>\nسوابق کاری\nکارشناس | ناشناس | ۱۳۹۰ تا ۲۰۲۰",
        "مهندس صنایع\n۴۹۰۰۰۰۰۰۰۹۰",
        "رزومه کاری\nسوابق شغلی\nبرنامه‌نویس در شرکت از ۱۳۹۶",
    ],
)
def test_unrelated_sections_and_ambiguous_names_are_not_imported(text: str) -> None:
    doc = document(text, email=ParsedField(value="a@example.org", confidence=0.95))
    assert set(fields_payload(doc)) == {"email"}


def test_supplied_values_and_failed_documents_are_not_reinterpreted() -> None:
    doc = document(
        "سارا کرمی:نام\n۴۹۰۰۰۰۰۰۰۹۰\nسمت: طراح\nشرکت: باران\nبازه: ۱۳۹۸ تا ۱۴۰۲",
        name=ParsedField(value="نگار هاشمی", confidence=0.8),
        phone=ParsedField(value="+989000000090", confidence=0.99),
        experience=ParsedField(value=[{"title": "توسعه دهنده"}], confidence=0.8),
    )
    assert contact_from(doc) == ("نگار هاشمی", [], ["+989000000090"])
    assert fields_payload(doc)["experience"]["value"] == [{"title": "توسعه دهنده"}]
    broken = ParsedDocument(document_id="x", status="failed", pages=["نام: امید کریمی"])
    assert fields_payload(broken) == {}


def test_image_archives_require_real_file_signatures() -> None:
    assert RESUME_TYPES[".png"] == "image/png"
    assert RESUME_TYPES[".jpg"] == RESUME_TYPES[".jpeg"] == "image/jpeg"
    assert not resume_image(".png", b"note")
    assert not resume_image(".png", b"\x89PNG")
    assert resume_image(".png", b"\x89PNG\r\n\x1a\n")
    assert resume_image(".jpeg", b"\xff\xd8\xff\xe1")
    assert not resume_image(".jpg", b"%PDF")


@pytest.mark.anyio
async def test_broken_zip_entry_does_not_abort_later_validation() -> None:
    import io
    import zipfile
    from unittest.mock import AsyncMock

    from kadr_intake.handler import Intake

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("bad.pdf", b"corrupt-this-entry")
        bundle.writestr("bad.png", b"plain text")
    platform = AsyncMock()
    platform.download.return_value = archive.getvalue().replace(
        b"corrupt-this-entry", b"corrupt-that-entry"
    )
    internal = AsyncMock()
    await Intake(platform, internal, AsyncMock()).import_zip("org", "batch", "job", "file")
    internal.post.assert_awaited_once()
    path, result = internal.post.await_args.args
    assert path == "/imports/batch"
    assert result["total"] == result["failed"] == 2
    assert [entry["error"] for entry in result["errors"]] == [
        "unreadable ZIP entry",
        "invalid image signature",
    ]


@pytest.mark.parametrize("heading", ["سوابق حرفه‌ای", "سوابق حرفهای", "سوابق حرفه ای"])
@pytest.mark.parametrize(
    "line",
    [
        "1390 تا 1388 | رنگین کمان | توسعه دهنده وب",
        "توسعه دهنده وب در رنگین کمان از ۸۸۳۱ تا ۰۹۳۱",
    ],
)
def test_pdf_heading_with_lost_joiner_keeps_job_boundaries(heading: str, line: str) -> None:
    text = (
        f"مهارتها\nارتباطات\n{heading}\n{line}\nتحصیلات\nمهندسی عمران | دانشگاه هنر | ۱۳۸۲ تا ۱۳۸۶"
    )
    fields = fields_payload(document(text))
    assert fields["experience"]["value"] == [
        {"title": "توسعه دهنده وب", "company": "رنگین کمان", "from": "1388", "to": "1390"}
    ]
    assert fields["experience"]["confidence"] < 0.7


@pytest.mark.parametrize("range_prefix", ["1396 تا1392", "۶۹۳۱ تا ۲۹۳۱"])
def test_pdf_date_range_before_labeled_role(range_prefix: str) -> None:
    line = f"{range_prefix} هماهنگ کننده در امید سبز از"
    assert fields_payload(document("سوابق حرفه ای\n" + line))["experience"]["value"] == [
        {"title": "هماهنگ کننده", "company": "امید سبز", "from": "1392", "to": "1396"}
    ]
    assert "experience" not in fields_payload(document("تحصیلات\n" + line))


def test_a_job_title_cannot_substitute_for_a_missing_header_name() -> None:
    doc = document(
        "توسعه دهنده وب\nکارنامه\nسوابق شغلی\nتوسعه دهنده وب | امید سبز | ۱۳۸۱ تا ۱۳۸۳",
        email=ParsedField(value="someone@example.com", confidence=0.9),
    )
    assert contact_from(doc)[0] is None
    assert fields_payload(doc)["experience"]["value"][0]["company"] == "امید سبز"


def test_scan_label_confusion_does_not_change_company_or_contact_text() -> None:
    text = "نقش: مترجم\nکارقرما: گلستان\nمدت اشتغال: ۱۳۹۶ تا ۱۳۹۹"
    doc = document(text)
    assert "experience" not in fields_payload(doc)
    doc.method = "ocr"
    assert fields_payload(doc)["experience"]["value"] == [
        {"title": "مترجم", "company": "گلستان", "from": "1396", "to": "1399"}
    ]
    assert doc.pages == [text]


def test_trailing_country_plus_recovers_legacy_truncated_pattern_only() -> None:
    text = "سوابق کاری\n989000000172+\nname@example.org"
    doc = document(
        text, phone=ParsedField(value="+989890000001", confidence=0.95, source="pattern")
    )
    assert contact_from(doc)[2] == ["+989000000172"]
    assert fields_payload(doc)["phone"]["confidence"] < 0.7
    assert doc.fields["phone"].value == "+989890000001"
    doc.fields["phone"].source = "manual"
    assert contact_from(doc)[2] == ["+989890000001"]
    doc.fields["phone"].source = "pattern"
    doc.pages = [text + "\n989000000136+"]
    assert contact_from(doc)[2] == ["+989890000001"]


@pytest.mark.parametrize(
    "lines",
    [
        "سوابق شغلی\nتوسعه‌دهنده وب - هنرهای نو - ۱۳۹۱ تا ۱۳۹۴",
        "سوابق شغلی\nتوسعه‌دهنده وب – هنرهای نو – ۱۳۹۱ تا ۱۳۹۴",
        "نقش: توسعه‌دهنده وب\nکارفرما: هنرهای نو\nمدت اشتفال: ۱۳۹۱ تا ۱۳۹۴",
        "مهارت‌ها\nناشری\nxyz حرفه‌ای\nتوسعه‌دهنده وب در هنرهای نو از ۱۳۹۱ تا ۱۳۹۴",
    ],
)
def test_scan_job_with_damaged_labels_or_separators(lines: str) -> None:
    doc = document(lines)
    doc.method = "ocr"
    item = fields_payload(doc)["experience"]
    assert item["confidence"] < 0.7
    assert item["value"] == [
        {"title": "توسعه‌دهنده وب", "company": "هنرهای نو", "from": "1391", "to": "1394"}
    ]
    assert doc.pages == [lines]


@pytest.mark.parametrize(
    "lines",
    [
        "آموزش حرفه‌ای\nکارآموز در هنرهای نو از ۱۳۹۱ تا ۱۳۹۴",
        "xyz حرفه‌ای\nشرح دوره\nکارآموز در هنرهای نو از ۱۳۹۱ تا ۱۳۹۴",
        "تحصیلات\nدکتری - هنرهای نو - ۱۳۹۱ تا ۱۳۹۴",
        "سوابق کاری\nتوسعه‌دهنده-هنرهای نو-۱۳۹۱ تا ۱۳۹۴",
        "سوابق کاری\nکارفرما: هنرهای نو\nمدت اشتفال: ۱۳۹۱ تا ۱۳۹۴",
    ],
)
def test_damage_rules_do_not_invent_a_missing_role_or_section(lines: str) -> None:
    doc = document(lines)
    doc.method = "ocr"
    assert "experience" not in fields_payload(doc)


def test_scan_rules_do_not_change_undamaged_text_layers() -> None:
    doc = document("xyz حرفه‌ای\nتوسعه‌دهنده وب در هنرهای نو از ۱۳۹۱ تا ۱۳۹۴")
    assert "experience" not in fields_payload(doc)


@pytest.mark.parametrize(
    ("method", "source", "confidence", "review"),
    [
        ("text", "pdf-layout", 0.65, True),
        ("text", "pattern", 0.95, False),
        ("text", None, 0.60, True),
        ("ocr", "ocr", 0.55, False),
    ],
)
def test_zip_marks_recovered_layout_contacts_for_review(
    method: str, source: str | None, confidence: float, review: bool
) -> None:
    from kadr_intake.handler import phone_from_layout

    doc = document(
        "نام و نام خانوادگی: بهار نظری",
        phone=ParsedField(value="+989120000096", source=source, confidence=confidence),
    )
    doc.method = method
    assert phone_from_layout(doc) is review


@pytest.mark.parametrize("method", ["text", "ocr"])
@pytest.mark.parametrize(
    "row",
    [
        "کارفرما: شرکت نمونه\nبازه: ۱۳۹۶ تا ۱۴۰۱\nعنوان شغلی: حسابرس",
        "۱۳۹۶ تا ۱۴۰۱ :تاریخ\nحسابرس :سمت\nشرکت نمونه :محل کار",
        "Employer: شرکت نمونه\nJob title: حسابرس\nDates: ۱۳۹۶ تا ۱۴۰۱",
    ],
)
def test_complete_labeled_history_can_start_with_the_employer_or_dates(
    row: str, method: str
) -> None:
    text = "سوابق کاری\n" + row
    doc = document(text)
    doc.method = method
    result = fields_payload(doc)["experience"]
    assert result["value"] == [
        {"title": "حسابرس", "company": "شرکت نمونه", "from": "1396", "to": "1401"}
    ]
    assert result["confidence"] < 0.7
    assert doc.pages == [text]
    assert doc.fields == {}


@pytest.mark.parametrize(
    "pages",
    [
        ["سوابق کاری\nسمت: پژوهشگر", "کارفرما: فرهنگ\nبازه: ۱۳۹۷ تا ۱۴۰۱"],
        ["سوابق کاری\nسمت: پژوهشگر\n" + "x" * 410 + "\nکارفرما: فرهنگ\nبازه: ۱۳۹۷ تا ۱۴۰۱"],
        ["سوابق کاری\nسمت: پژوهشگر\nسمت: حسابرس\nکارفرما: فرهنگ\nبازه: ۱۳۹۷ تا ۱۴۰۱"],
        ["تحصیلات\nکارفرما: فرهنگ\nسمت: پژوهشگر\nبازه: ۱۳۹۷ تا ۱۴۰۱"],
        ["کارفرما: فرهنگ\nسمت: پژوهشگر\nبازه: ۱۳۹۷ تا ۱۴۰۱"],
        ["سوابق کاری\nکارفرما: فرهنگ\nسمت: پژوهشگر\nبازه: ۱۳۹۷ تا 2020"],
    ],
)
def test_incomplete_or_conflicting_positions_are_not_stitched_together(pages: list[str]) -> None:
    doc = ParsedDocument(document_id="doc", status="parsed", pages=pages, method="ocr")
    assert "experience" not in fields_payload(doc)


def test_an_employer_heading_is_not_a_persons_contact_name() -> None:
    doc = document(
        "راه روشن\nسوابق کاری\nحسابرس | راه روشن | ۱۳۹۷ تا ۱۴۰۱",
        email=ParsedField(value="applicant@example.com", confidence=0.9),
    )
    assert contact_from(doc)[0] is None
    assert fields_payload(doc)["experience"]["value"][0]["company"] == "راه روشن"


def test_multiple_work_pages_keep_distinct_rows_without_repeating_the_same_job() -> None:
    first = "تجربه کاری\nشرکت: راه روشن\nسمت: حسابرس\nتاریخ: ۱۳۹۷ تا ۱۴۰۱"
    second = "Work experience\nCompany: Elm\nRole: Accountant\nDates: 2021 to 2023"
    doc = ParsedDocument(document_id="doc", status="parsed", pages=[first, first, second])
    assert [job["company"] for job in fields_payload(doc)["experience"]["value"]] == [
        "راه روشن",
        "Elm",
    ]


@pytest.mark.parametrize("method", ["text", "ocr"])
@pytest.mark.parametrize(
    ("dates", "start", "end"),
    [
        ("از ۱۳۹۹ تا کنون", "1399", "اکنون"),
        ("۱۳۹۹ تاکنون", "1399", "اکنون"),
        ("از ١٣٩٨ تا ١٤٠٠", "1398", "1400"),
        ("From 2019 to 2022", "2019", "2022"),
        ("from 2020 to present", "2020", "present"),
    ],
)
def test_labeled_years_remain_reviewable_during_ongoing_employment(
    method: str, dates: str, start: str, end: str
) -> None:
    text = (
        f"سوابق کاری\nسمت: نقشه‌بردار\nکارفرما: باغ نو\nبازه: {dates}\n"
        "تحصیلات\nدانشجو | دانشگاه تهران | از ۱۳۹۰ تا ۱۳۹۴"
    )
    doc = document(text)
    doc.method = method
    result = fields_payload(doc)["experience"]
    assert result["value"] == [
        {"title": "نقشه‌بردار", "company": "باغ نو", "from": start, "to": end}
    ]
    assert result["confidence"] < 0.7
    assert doc.pages == [text]
    assert doc.fields == {}


@pytest.mark.parametrize(
    "row",
    [
        "سوابق کاری\nمسئول دفتر | آبی | از ۱۳۹۸ تا 2022",
        "سوابق کاری\nمسئول دفتر | آبی | از ۱۳۹۸ تا کنون به مدت ۵ سال",
        "سوابق کاری\nمسئول دفتر | آبی | از ۱۳۹ تا کنون",
        "تحصیلات\nمحصل | دانشگاه | از ۱۳۹۸ تا کنون",
        "Education\nStudent | College | from 2022 to present",
        "Experience\nResearch | Workshop | from 1000 to present",
    ],
)
def test_dated_rows_do_not_infer_mixed_calendars_damaged_years_or_degrees(row: str) -> None:
    assert "experience" not in fields_payload(document(row))


@pytest.mark.parametrize("method", ["ocr", "text"])
@pytest.mark.parametrize(
    "rows",
    [
        "عنوان شغلی: آمارگر | نام شرکت: باران | بازه زمانی: ۱۳۹۶ تا ۱۴۰۰",
        "سمت:\nآمارگر\nکارفرما:\nباران\nتاریخ:\n۱۳۹۶ – ۱۴۰۰",
        "Employer: باران • Dates: 1396-1400 • Job title: آمارگر",
        "مدت اشتغال: ۱۳۹۶ تا ۱۴۰۰\nکارفرما: باران نقش: آمارگر",
        "۱۴۰۰ تا ۱۳۹۶ : زمان | شرکت: باران | عنوان شغلی: آمارگر",
        "۰۰۴۱ تا ۶۹۳۱: زمان| باران: شرکت| آمارگر:عنوان شغلی",
        "باران:کارفرما\n:بازه زمانی\n1400 تا1396\nآمارگر:نقش",
        "1396-1400: Dates • Company: باران • آمارگر: Job Title",
    ],
)
def test_preserve_external_labels_wrapped_across_a_single_work_section(
    method: str, rows: str
) -> None:
    text = "سوابق کاری\n" + rows + "\nتحصیلات\nزبان انگلیسی"
    doc = document(text)
    doc.method = method
    field = fields_payload(doc)["experience"]
    assert field["value"] == [{"title": "آمارگر", "company": "باران", "from": "1396", "to": "1400"}]
    assert field["confidence"] < 0.7
    assert doc.pages == [text]
    assert not doc.fields


@pytest.mark.parametrize("method", ["text", "ocr"])
@pytest.mark.parametrize("separator", ["—", " — ", "–", " – "])
@pytest.mark.parametrize(
    ("heading", "columns", "expected"),
    [
        (
            "سوابق شغلی",
            ("سمت: مدیر مالی", "شرکت: کاوش", "بازه: ۱۳۹۹ تا ۱۴۰۱"),
            {"title": "مدیر مالی", "company": "کاوش", "from": "1399", "to": "1401"},
        ),
        (
            "تجربه کاری",
            ("١٣٩٧ — ١٤٠٠ :تاریخ", "شهر آبی :کارفرما", "کارشناس آموزش :عنوان شغلی"),
            {"title": "کارشناس آموزش", "company": "شهر آبی", "from": "1397", "to": "1400"},
        ),
        (
            "Work Experience",
            ("Employer: Field-West", "Dates: 2017–2021", "Role: Co-founder"),
            {"title": "Co-founder", "company": "Field-West", "from": "2017", "to": "2021"},
        ),
        (
            "Employment history",
            ("Period: 2022 — Present", "Position: Staff Writer", "Company: River Press"),
            {"title": "Staff Writer", "company": "River Press", "from": "2022", "to": "Present"},
        ),
    ],
)
def test_dashes_separate_complete_labeled_work_fields(
    method: str, separator: str, heading: str, columns: tuple[str, ...], expected: dict[str, str]
) -> None:
    doc = document(heading + "\n" + separator.join(columns))
    doc.method = method
    original = doc.model_dump()
    field = fields_payload(doc)["experience"]
    assert field["value"] == [expected]
    assert field["confidence"] <= 0.6
    assert doc.model_dump() == original


@pytest.mark.parametrize(
    "text",
    [
        "تحصیلات\nسمت: مدیر مالی—شرکت: کاوش—بازه: ۱۳۹۹ تا ۱۴۰۱",
        "Role: Analyst—Employer: Atoll—Dates: 2017 to 2021",
        "سوابق کاری\nنقش: مترجم—سمت: مدیر—بازه: ۱۳۹۹ تا ۱۴۰۱",
        "سوابق کاری\nسمت: مدیر مالی—شرکت: کاوش—بازه: ۱۳۹۹ تا ۲۰۲۲",
        "سوابق کاری\nسمت: مدیر مالی—شرکت: کاوش—بازه: ۱۳۹ تا ۱۴۰۱",
        "Experience\nRole: Analyst—Employer: Atoll–Dates: 2017 to 2021",
        "Experience\nRole: Analyst—Employer: Atoll—Dates: 2017 to 2021 and 2023",
        "Experience\nRole: Analyst—Employer: Atoll—Dates: 2017 to\n2021",
        "Experience\nRole: Analyst—Employer: Atoll—Dates: 2017 to 2021—Notes",
    ],
)
def test_ambiguous_labeled_dash_rows_cannot_supply_work_history(text: str) -> None:
    assert "experience" not in fields_payload(document(text))


def test_dash_rows_keep_neighboring_jobs_and_do_not_replace_supplied_fields() -> None:
    doc = document(
        "سوابق کاری\n"
        "سمت: تحلیلگر | شرکت: رادین–شرق | تاریخ: ۱۳۹۳ تا ۱۳۹۵\n"
        "بازه: ۱۳۹۶ تا ۱۴۰۰—کارفرما: خانه فردا—نقش: حسابدار\n"
        "سمت: مدیر مالی\nشرکت: کاوش\nتاریخ: ۱۴۰۱ تا اکنون"
    )
    assert fields_payload(doc)["experience"]["value"] == [
        {"title": "تحلیلگر", "company": "رادین–شرق", "from": "1393", "to": "1395"},
        {"title": "حسابدار", "company": "خانه فردا", "from": "1396", "to": "1400"},
        {"title": "مدیر مالی", "company": "کاوش", "from": "1401", "to": "اکنون"},
    ]
    doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    assert fields_payload(doc)["experience"] == {"value": [], "confidence": 1}


@pytest.mark.parametrize(
    "rows",
    [
        "سمت: آمارگر کارفرما: باران تاریخ: ۱۳۹۶ تا ۱۴۰۰",
        "تحصیلات\nسمت: آمارگر کارفرما: باران تاریخ: ۱۳۹۶ تا ۱۴۰۰",
        "سوابق کاری\nسمت:\nآمارگر\nکارفرما:\nتحصیلات\nتاریخ: ۱۳۹۶ تا ۱۴۰۰",
        "تحصیلات\n۱۴۰۰ تا ۱۳۹۶ : زمان | شرکت: باران | عنوان شغلی: آمارگر",
        "سوابق کاری\n۱۴۰۰ تا ۱۳۹۶ : زمان | شرکت: باران | عنوان شغلی: نقش",
        "سوابق کاری\n۱۴۰۰ تا ۱۳۹۶ : زمان | شرکت: باران | سپید:شرکت",
        "سوابق کاری\n۱۴۰۰ تا : زمان | شرکت: باران | عنوان شغلی: آمارگر\n۱۳۹۶",
        "سوابق کاری\nباران:کارفرما\n:بازه زمانی\nتحصیلات\n۱۴۰۰ تا ۱۳۹۶\nآمارگر:نقش",
        "سوابق شغلی\nسمت: آمارگر سمت: مدرس\nکارفرما: باران\nتاریخ: ۱۳۹۶ تا ۱۴۰۰",
        "سوابق کاری\nسمت:\nآمارگر\nکارفرما:\njob@example.org\nتاریخ: ۱۳۹۶ تا ۱۴۰۰",
        "سوابق کاری\nسمت: آمارگر کارفرما: باران تاریخ: ۱۳۹۶ تا ۲۰۲۰",
        "سوابق کاری\nسمت:\nآمارگر\nکارفرما:\n" + "ن" * 407 + "\nباران\nتاریخ: ۱۳۹۶ تا ۱۴۰۰",
    ],
)
def test_do_not_infer_a_work_row_from_unscoped_or_ambiguous_labels(rows: str) -> None:
    doc = document(rows)
    doc.method = "ocr"
    assert "experience" not in fields_payload(doc)
    assert doc.pages == [rows]


def test_wrapped_labels_never_merge_across_pages_or_replace_provided_data() -> None:
    doc = document("سوابق کاری\nنقش: آمارگر کارفرما: باران\nتاریخ:")
    doc.pages.append("۱۳۹۶ تا ۱۴۰۰")
    assert "experience" not in fields_payload(doc)
    doc.pages = ["\n".join(doc.pages)]
    doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    assert fields_payload(doc)["experience"]["value"] == []


@pytest.mark.parametrize(
    "line",
    ["۰۹۱۲۳۴۵۶۷۹۰", "٠٩١٢٣٤٥٦٧٩٠", "۰۹۱۲ ۳۴۵ ۶۷۹۰", "موبایل: ۰۹۱۲۳۴۵۶۷۹۰"],
)
@pytest.mark.parametrize("header", ["نام: نادر", "نادر:نام"])
def test_direction_ambiguous_pattern_keeps_digits_and_requires_review(
    line: str, header: str
) -> None:
    from kadr_intake.handler import phone_from_layout

    original = ParsedField(value="+989123456790", confidence=0.95, source="pattern")
    doc = document(f"{header}\n{line}", phone=original)
    doc.method = "text"
    assert contact_from(doc)[2] == [original.value]
    assert phone_from_layout(doc)
    assert fields_payload(doc)["phone"]["confidence"] < 0.7
    assert doc.fields["phone"].confidence == 0.95


@pytest.mark.parametrize(
    ("line", "source", "phone", "held"),
    [
        ("۰۹۱۲۳۴۵۶۷۹۰", "manual", "+989123456790", False),
        ("۰۹۱۲۳۴۵۶۷۹۰", "pattern", "+989123456791", False),
        ("۰۹۱۲۳۴۵۶۷۹۱", "pattern", "+989123456791", False),
        ("۰۹۱۲۳۴۳۲۱۹۰", "pattern", "+989123432190", False),
        ("۲۹۰۹۱۲۳۴۵۶۷۹۰۷", "pattern", "+989123456790", False),
        ("۰۹۱۲۳۴۵۶۷۹۰", None, "+989123456790", True),
        ("۰۹۱۲۳۴۵۶۷۹۰", "pattern", "+989765432190", True),
    ],
)
def test_mobile_review_only_applies_to_the_ambiguous_extraction(
    line: str, source: str | None, phone: str, held: bool
) -> None:
    from kadr_intake.handler import phone_from_layout

    doc = document("مشخصات", phone=ParsedField(value=phone, confidence=0.95, source=source))
    doc.method = "text"
    doc.pages.append(line)
    assert phone_from_layout(doc) is held
    assert contact_from(doc)[2] == [phone]


@pytest.mark.parametrize(("page_count", "length"), [(9, 1), (1, 11000)])
def test_late_pattern_mobile_needs_the_same_review(page_count: int, length: int) -> None:
    from kadr_intake.handler import phone_from_layout

    selected = ParsedField(value="+989123456790", confidence=0.95, source="pattern")
    doc = document("مشخصات", phone=selected)
    doc.method = "text"
    doc.pages = ["متن"] * (page_count - 1) + ["متن" * length + "\nموبایل: ۰۹۱۲-۳۴۵-۶۷۹۰"]
    assert phone_from_layout(doc)
    assert contact_from(doc)[2] == [selected.value]


@pytest.mark.parametrize(
    ("dates", "start", "end"),
    [
        ("۱۴۰۰ ۸۹۳۱ تا", "1398", "1400"),
        ("۱۴۰۴ ۱۰۴۱ تا", "1401", "1404"),
        ("١٤٠٣ ٩٩٣١ تا", "1399", "1403"),
    ],
)
def test_displaced_rtl_year_marker_in_text_layer_is_reviewable(
    dates: str, start: str, end: str
) -> None:
    text = f"سابقه کاری\nحسابدار| بهار| {dates}\nتحصیلات\nفیزیک| دانشگاه| {dates}"
    doc = document(text)
    doc.method = "text"
    result = fields_payload(doc)["experience"]
    assert result["value"] == [{"title": "حسابدار", "company": "بهار", "from": start, "to": end}]
    assert result["confidence"] < 0.7
    assert doc.pages == [text]
    assert not doc.fields


@pytest.mark.parametrize(
    ("method", "heading", "dates"),
    [
        ("ocr", "سوابق کاری", "۱۴۰۰ ۸۹۳۱ تا"),
        (None, "سوابق کاری", "۱۴۰۰ ۸۹۳۱ تا"),
        ("text", "مدیر", "۱۴۰۰ ۸۹۳۱ تا"),
        ("text", "تحصیلات", "۱۴۰۰ ۸۹۳۱ تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۱۳۹۸ تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۱۳۳۱ تا"),
        ("text", "سوابق شغلی", "1400 8931 تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ 8931 تا"),
        ("text", "سوابق شغلی", "۲۰۲۳ ۸۹۳۱ تا"),
        ("text", "سوابق شغلی", "۱۴۰۴ ۲۰۴۱ تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۹۰۴۱ تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۱۰۳۱ تا"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۸۹۳۱ تا ۱۴۰۱"),
        ("text", "سوابق شغلی", "۱۴۰۰ ۸۹۳۱"),
    ],
)
def test_displaced_year_requires_unambiguous_text_evidence(
    method: str | None, heading: str, dates: str
) -> None:
    doc = document(f"{heading}\nمدیر| بهار| {dates}")
    doc.method = method
    assert "experience" not in fields_payload(doc)


@pytest.mark.parametrize(
    "heading",
    [
        "مشخصات فردی",
        "اطلاعات شخصی",
        "مشخصات تماس",
        "اطلاعات فردی",
        "مشخصات شخصی",
        "نام و نام خانوادگی",
        "مدارک تحصیلی",
        "نام کامل",
        "درباره من",
    ],
)
def test_contact_headings_are_not_person_names(heading: str) -> None:
    doc = document(
        heading + "\nتبریز\nسوابق کاری\nپشتیبان بازار | رویش | ۱۳۹۹ تا ۱۴۰۱",
        email=ParsedField(value="review@example.org", confidence=1, source="manual"),
    )
    doc.method = "ocr"
    assert contact_from(doc) == (None, ["review@example.org"], [])
    assert "name" not in fields_payload(doc)


@pytest.mark.parametrize("key", ["title", "company"])
def test_recovered_work_evidence_prevents_naming_someone_after_an_employer_or_role(
    key: str,
) -> None:
    item = {"title": "پشتیبان بازار", "company": "نیروی کوهستان", "from": "1399", "to": "1401"}
    doc = document(
        item[key] + "\nتبریز\nسابقه مبهم",
        email=ParsedField(value="review@example.org", confidence=1, source="manual"),
        experience=ParsedField(value=[item], confidence=0.45, source="ocr-layout"),
    )
    doc.method = "ocr"
    assert contact_from(doc) == (None, ["review@example.org"], [])
    assert fields_payload(doc)["experience"]["value"] == [item]
    doc.fields["name"] = ParsedField(value=item[key], source="manual", confidence=1)
    assert contact_from(doc)[0] == item[key]


def test_a_malformed_existing_job_does_not_change_a_persons_name() -> None:
    doc = document(
        "مهسا هادی\nیزد",
        email=ParsedField(value="review@example.org", confidence=1, source="manual"),
        experience=ParsedField(
            value=[None, {"company": None}, {"title": []}], source="manual", confidence=1
        ),
    )
    assert contact_from(doc)[0] == "مهسا هادی"
    assert doc.fields["experience"].value == [None, {"company": None}, {"title": []}]


@pytest.mark.parametrize(
    ("line", "period"),
    [
        ("• گروه شمال • معمار نرم‌افزار2023 تا2017", ("2017", "2023")),
        ("| گروه شمال | معمار نرم‌افزار۱۴۰۲ تا۱۳۹۵", ("1395", "1402")),
        ("— گروه شمال — معمار نرم‌افزار١٤٠٢ تا ۱۳۹۵", ("1395", "1402")),
    ],
)
def test_displaced_pdf_range_keeps_distinct_employer_role_and_years(
    line: str, period: tuple[str, str]
) -> None:
    doc = document(f"سوابق شغلی\n{line}\nتحصیلات\nمدرک کارشناسی")
    doc.method = "text"
    result = fields_payload(doc)["experience"]
    assert result["value"] == [
        {"title": "معمار نرم‌افزار", "company": "گروه شمال", "from": period[0], "to": period[1]}
    ]
    assert result["confidence"] < 0.7
    assert not doc.fields


@pytest.mark.parametrize(
    ("method", "heading", "line"),
    [
        ("ocr", "سوابق شغلی", "• گروه شمال • طراح2023 تا2017"),
        ("text", "تحصیلات", "• گروه شمال • طراح2023 تا2017"),
        ("text", "سوابق شغلی\nتحصیلات", "• گروه شمال • طراح2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح 2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح2017 تا2023"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح2023 تا۱۴۰۱"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح2023 تا20173"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح2023 تا2017 بخش دوم"),
        ("text", "سوابق شغلی", "• گروه شمال • طراح2023 تا2017 | شرکت دوم"),
        ("text", "سوابق شغلی", "• گروه شمال • توسعه‌دهنده 22023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال | طراح2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • گروه شمال2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • شرکت2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • Designer2023 تا2017"),
        ("text", "سوابق شغلی", "• گروه شمال • 2023 تا2017"),
        ("text", "سوابق شغلی", "•  • طراح2023 تا2017"),
    ],
)
def test_displaced_pdf_range_rejects_ambiguous_or_unrelated_text(
    method: str, heading: str, line: str
) -> None:
    doc = document(heading + "\n" + line)
    doc.method = method
    assert "experience" not in fields_payload(doc)


def test_displaced_pdf_range_preserves_manual_job() -> None:
    prior = [{"company": "آفتاب", "title": "آهنگر"}]
    doc = document(
        "سوابق شغلی\n• گروه شمال • طراح2023 تا2017",
        experience=ParsedField(value=prior, source="manual", confidence=1),
    )
    doc.method = "text"
    assert fields_payload(doc)["experience"]["value"] == prior


@pytest.mark.parametrize(
    "line",
    [
        "زمان: ۸۹۳۱ تا| شرکت: آفتاب جنوب| سمت: راهبر فنی",
        "بازه زمانی: ۸۹۳۱ تا ؛ نقش: راهبر فنی ؛ کارفرما: آفتاب جنوب",
        "تاریخ: ۸۹۳۱ تا • محل کار: آفتاب جنوب • عنوان شغلی: راهبر فنی",
    ],
)
def test_text_period_can_continue_after_an_explicit_employment_row(line: str) -> None:
    doc = document(f"سوابق کاری\n{line}\n۳۰۴۱\nتحصیلات\nکارشناسی")
    doc.method = "text"
    original = doc.model_dump()
    fields = fields_payload(doc)
    assert fields["experience"]["value"] == [
        {"title": "راهبر فنی", "company": "آفتاب جنوب", "from": "1398", "to": "1403"}
    ]
    assert fields["experience"]["confidence"] < 0.7
    assert doc.model_dump() == original


@pytest.mark.parametrize(
    ("method", "section", "row", "tail"),
    [
        ("ocr", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴۱"),
        ("text", "آموزش", "زمان: ۸۹۳۱ تا", "۳۰۴۱"),
        ("text", "سوابق کاری\nپروژه‌ها", "زمان: ۸۹۳۱ تا", "۳۰۴۱"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴۱\n۱۳۹۶"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴۱\nسمت: طراح"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴۱ مرجع"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴۱۷"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۰۴"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "3041"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "٣٠٤١"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۱۴۰۳"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۷۹۳۱"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۳۲۰۲"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱ تا", "۱۴۳۱"),
        ("text", "سوابق کاری", "زمان: ۱۳۹۸ تا", "۳۰۴۱"),
        ("text", "سوابق کاری", "زمان: ۱۹۳۱ تا", "۳۰۴۱"),
        ("text", "سوابق کاری", "زمان: ۸۹۳۱", "۳۰۴۱"),
    ],
)
def test_a_standalone_number_is_not_an_employment_date(
    method: str, section: str, row: str, tail: str
) -> None:
    doc = document(f"{section}\n{row}| شرکت: پویش| سمت: کارشناس فروش\n{tail}")
    doc.method = method
    assert "experience" not in fields_payload(doc)


@pytest.mark.parametrize(
    "terms",
    [
        "| سمت: راهبر فنی| نقش: طراح",
        "| سمت: راهبر فنی• شرکت: پویش",
        "| سمت: راهبر فنی| شرکت: راهبر فنی",
        "| سمت: راهبر فنی| شرکت: پویش ۲",
        "| سمت: راهبر فنی| شرکت: تحصیلات",
    ],
)
def test_a_broken_job_column_blocks_date_recovery(terms: str) -> None:
    doc = document(f"سوابق کاری\nتاریخ: ۸۹۳۱ تا{terms}\n۳۰۴۱")
    doc.method = "text"
    assert "experience" not in fields_payload(doc)


@pytest.mark.parametrize(
    ("row", "start", "end"),
    [
        ("تا1391 : زمان | محل کار: سپید دشت | نقش: کارشناس فنی", "1391", "1396"),
        ("تا2017:بازه زمانی • سمت: کارشناس فنی • شرکت: سپید دشت", "2017", "2021"),
        ("تا1400 : مدت همکاری؛ کارفرما: سپید دشت؛ عنوان شغلی: کارشناس فنی", "1400", "1404"),
    ],
)
def test_rtl_text_row_can_finish_a_reversed_year_label_in_ascii(
    row: str, start: str, end: str
) -> None:
    doc = document(f"سابقه کاری\n{row}\n{end}\nمهارت‌ها\nتحلیل")
    doc.method = "text"
    original = doc.model_dump()
    result = fields_payload(doc)["experience"]
    assert result["value"] == [
        {"title": "کارشناس فنی", "company": "سپید دشت", "from": start, "to": end}
    ]
    assert result["confidence"] < 0.7
    assert doc.model_dump() == original


@pytest.mark.parametrize(
    ("origin", "heading", "label", "remaining", "tail"),
    [
        ("ocr", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "آموزش", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا 1391: زمان", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "زمان: تا1391", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: Dates", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "Employer: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "دشت: شرکت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | شرکت: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: دشت", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت • نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "۱۳۹۶"),
        ("text", "سوابق کاری", "تا۱۳۹۱: زمان", "شرکت: دشت | نقش: کارمند", "1396"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1390"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1391"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "2020"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1495"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1396\n1400"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1396 مرجع"),
        ("text", "سوابق کاری", "تا1391: زمان", "شرکت: دشت | نقش: کارمند", "1396\nنقش: راهبر"),
    ],
)
def test_reversed_label_requires_an_unambiguous_text_range_and_job(
    origin: str, heading: str, label: str, remaining: str, tail: str
) -> None:
    doc = document(f"{heading}\n{label} | {remaining}\n{tail}\nتحصیلات")
    doc.method = origin
    assert "experience" not in fields_payload(doc)


def test_reversed_label_never_uses_another_page_or_replaces_prior_work() -> None:
    text = "سوابق کاری\nتا1391: زمان | شرکت: دشت | نقش: کارمند"
    divided = ParsedDocument(document_id="d", status="parsed", pages=[text, "1396"], method="text")
    assert "experience" not in fields_payload(divided)
    entered = [{"title": "مترجم", "company": "کتاب امروز"}]
    saved = document(
        text + "\n1396",
        experience=ParsedField(value=entered, confidence=1, source="manual"),
    )
    saved.method = "text"
    assert fields_payload(saved)["experience"]["value"] == entered


@pytest.mark.parametrize(
    ("method", "source", "confidence", "held"),
    [
        ("text", "pdf-layout", 0.65, True),
        ("text", "pattern", 0.98, False),
        ("text", "pattern", 0.55, True),
        ("ocr", "ocr", 0.55, False),
    ],
)
def test_pdf_address_confirmation_stays_separate_from_mobile_review(
    method: str, source: str, confidence: float, held: bool
) -> None:
    from kadr_intake.handler import email_from_layout, phone_from_layout

    doc = document(
        "نام: امید نظری",
        email=ParsedField(value="o.n@example.test", source=source, confidence=confidence),
        phone=ParsedField(value="+989122313134", source="pattern", confidence=0.95),
    )
    doc.method = method
    assert email_from_layout(doc) is held
    assert not phone_from_layout(doc)


@pytest.mark.parametrize("origin", ["pdf-layout", "ocr", "pattern", None])
def test_review_evidence_survives_the_parsed_file_handoff(origin: str | None) -> None:
    doc = document(
        "Contact",
        email=ParsedField(value="person@example.org", source=origin, confidence=0.65),
        phone=ParsedField(value="+989131118180", source=origin, confidence=0.65),
    )
    result = fields_payload(doc)
    for kind in ("phone", "email"):
        assert result[kind]["confidence"] == 0.65
        assert result[kind].get("source") == (origin if origin in {"pdf-layout", "ocr"} else None)
