import pytest

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake.resume_fields import resume_fields


@pytest.mark.parametrize("method", ["text", "ocr"])
@pytest.mark.parametrize(
    ("heading", "span"),
    [
        ("سابقه کار", "سال‌های خدمت: ۱۳۸۸ تا ۱۳۹۲"),
        ("مسیر حرفه ای", "سال های فعالیت：از سال ۱۳۸۸ تا سال ۱۳۹۲"),
        ("سوابق کار", "سالهای همکاری: ١٣٨٨ لغایت ١٣٩٢"),
        ("پیشینه شغلی", "دوره اشتغال: از۱۳۸۸ تا۱۳۹۲"),
        ("مسیر شغلی", "۱۳۹۲ – ۱۳۸۸ :سال‌های فعالیت"),
        ("تجربیات کاری", "مدت خدمت: 1388‑1392"),
    ],
)
def test_work_section_between_skills_and_education(method: str, heading: str, span: str) -> None:
    page = (
        f"مهارت‌ها\nآشنایی با حسابداری\n{heading}:\n"
        "عنوان شغل: مدیر شعبه\nنام کارفرما: تعاونی بهار\n"
        f"{span}\nسوابق تحصیلی\nسمت: دانشجو\nشرکت: کالج نمونه\nمدت فعالیت: ۱۳۸۰ تا ۱۳۸۴"
    )
    doc = ParsedDocument(document_id="cv", method=method, status="parsed", pages=[page])
    original = doc.model_dump()
    work = resume_fields(doc)["experience"]
    assert work.value == [
        {"title": "مدیر شعبه", "company": "تعاونی بهار", "from": "1388", "to": "1392"}
    ]
    assert work.confidence <= 0.6
    assert doc.model_dump() == original


@pytest.mark.parametrize("method", ["text", "ocr"])
def test_work_labels_can_wrap_without_rewriting_employer_or_role(method: str) -> None:
    page = (
        "Technical Skills\nAudio mastering\nProfessional experience\n"
        "Position title：Editor-in-Chief\nCompany name: Q&A Media\n"
        "Dates of employment:\n2013 to 2017\n"
        "Job role: Studio Lead\nEmployer name: Dash-7\n2018 to Present"
    )
    doc = ParsedDocument(document_id="cv", method=method, status="parsed", pages=[page])
    assert resume_fields(doc)["experience"].value == [
        {"title": "Editor-in-Chief", "company": "Q&A Media", "from": "2013", "to": "2017"},
        {"title": "Studio Lead", "company": "Dash-7", "from": "2018", "to": "Present"},
    ]
    supplied = ParsedField(value=[], source="manual", confidence=1)
    doc.fields["experience"] = supplied
    assert resume_fields(doc)["experience"] == supplied


@pytest.mark.parametrize(
    "page",
    [
        "دوره‌های آموزشی\nسمت: مدرس\nسازمان: هنر ایران\nسال‌های فعالیت: ۱۳۹۰ تا ۱۳۹۸",
        "مسیر شغلی\nسمت: مدرس\nنام کارفرما: هنر ایران\nسال‌های تحصیل: ۱۳۹۰ تا ۱۳۹۸",
        "مسیر شغلی\nسمت: مدرس\nنام کارفرما: هنر ایران\nمدت فعالیت: ۱۳۹۰ تا ۲۰۲۳",
        "مسیر شغلی\nنام سازمان: هنر ایران\nمدت فعالیت: ۱۳۹۰ تا ۱۳۹۸",
        "مسیر شغلی\nسمت: مدرس\nنام سازمان: هنر ایران\nتحصیلات دانشگاهی\n۱۳۹۰ تا ۱۳۹۸",
        "Career history\nJob title: Host\nEmployer name: North\n2015",
        "Career history\nJob title: Host\nRole: Writer\nEmployer name: North\n2015 to 2019",
        "Career history\nJob title: Host\nEmployer name: North\n2015 to 2019 and 2022",
        "Role: Host\nEmployer name: North\n2015 to 2019",
    ],
)
def test_work_labels_do_not_supply_missing_or_ambiguous_dates(page: str) -> None:
    doc = ParsedDocument(document_id="cv", method="ocr", status="parsed", pages=[page])
    assert "experience" not in resume_fields(doc)


def test_word_table_heading_begins_a_new_cell_after_the_sidebar() -> None:
    page = (
        "سوابق تحصیلی\nکارشناسی شیمی | پیشینه کاری\n"
        "کارفرما: سبز جنوب\nسمت: مهندس تولید\nمدت فعالیت: ۱۳۹۵ تا ۱۴۰۱\n"
        "فعالیت‌های دیگر | دوره‌های آموزشی\n"
        "سمت: پشتیبان\nمحل خدمت: دانشگاه\nدوره همکاری: ۱۳۹۰ تا ۱۳۹۴"
    )
    doc = ParsedDocument(document_id="cv", method="text", status="parsed", pages=[page])
    assert resume_fields(doc)["experience"].value == [
        {"title": "مهندس تولید", "company": "سبز جنوب", "from": "1395", "to": "1401"}
    ]
    assert doc.pages == [page]


@pytest.mark.parametrize("line", ["Degree | Work history notes", "Skills | Work history"])
def test_ambiguous_table_cell_is_not_a_new_work_section(line: str) -> None:
    page = f"Education\n{line}\nEmployer: College\nRole: Student\nDates: 2020 – 2022"
    doc = ParsedDocument(document_id="cv", method="text", status="parsed", pages=[page])
    assert "experience" not in resume_fields(doc)


@pytest.mark.parametrize(
    "period",
    [
        "دوره خدمت از ۱۳۸۰ تا ۱۳۸۶",
        "١٣٨٦ – ١٣٨٠ مدت همکاری",
        "سال های اشتغال؛ ۱۳۸۰ تا ۱۳۸۶",
        "زمان: \u2066۱۳۸۰\u2069 تا \u2066۱۳۸۶\u2069",
        "تاریخ شروع و پایان ﹕ ۱۳۸۰ تا ۱۳۸۶",
    ],
)
def test_scan_period_retains_complete_printed_years_despite_separator_loss(period: str) -> None:
    page = f"پیشینه شغلی\nنقش∶ کتابدار\nنام شرکت؛ سپید رود\n{period}\nآموزش"
    doc = ParsedDocument(document_id="cv", method="ocr", status="parsed", pages=[page])
    work = resume_fields(doc)["experience"]
    assert work.value == [{"title": "کتابدار", "company": "سپید رود", "from": "1380", "to": "1386"}]
    assert work.confidence < 0.7
    assert doc.pages == [page]
    doc.method = "text"
    assert "experience" not in resume_fields(doc)


@pytest.mark.parametrize(
    "period",
    [
        "مدت فعالیت ۱۳۹۵ تا ۱۳۹",
        "تاریخ تحصیل ۱۳۹۵ تا ۱۳۹۹",
        "دوره خدمت ۱۳۹۵ تا ۲۰۲۰",
        "مدت فعالیت ۱۳۹۵ تا ۱۳۹۹ و ۱۴۰۲",
        "سال خدمت ۱۳۹۵ و ۱۳۹۹",
        "تاریخ ۱۳۹۵ تا ۱۳۹۹ بازه",
        "مدت همکاری ۱۳۹۵ تا ۱۳۹۹؛ سمت: ناظر",
    ],
)
def test_scan_period_needs_an_unambiguous_label_and_both_years(period: str) -> None:
    page = f"پیشینه شغلی\nسمت: تحلیلگر\nشرکت: دانه\n{period}"
    doc = ParsedDocument(document_id="cv", method="ocr", status="parsed", pages=[page])
    assert "experience" not in resume_fields(doc)


@pytest.mark.parametrize(
    ("dates", "start", "end"),
    [
        ("۴۹۳۱ – دوره کار: ۷۸۳۱", "1387", "1394"),
        ("٧٨٣١ — تاریخ اشتغال: ٤٩٣١", "1387", "1394"),
        ("۲۰۴۱ - سال های خدمت: ۴۰۴۱", "1402", "1404"),
        ("2019 تا2015 زمان همکاری: از", "2015", "2019"),
        ("1378 تا 1386 تاریخ شروع و پایان: از", "1378", "1386"),
    ],
)
@pytest.mark.parametrize("employer_first", [True, False])
def test_text_period_label_moved_between_years_or_after_a_range(
    dates: str, start: str, end: str, employer_first: bool
) -> None:
    lines = ["عنوان سمت: داروساز", "نام کارفرما: درمانگاه البرز"]
    if employer_first:
        lines.reverse()
    page = "\n".join(["سوابق کار", *lines, dates, "تحصیلات"])
    doc = ParsedDocument(document_id="cv", method="text", status="parsed", pages=[page])
    before = doc.model_dump()
    work = resume_fields(doc)["experience"]
    assert work.value == [
        {"title": "داروساز", "company": "درمانگاه البرز", "from": start, "to": end}
    ]
    assert work.confidence <= 0.6
    assert doc.model_dump() == before
    doc.method = "ocr"
    assert "experience" not in resume_fields(doc)
    doc.method = "text"
    doc.fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    assert resume_fields(doc)["experience"] == doc.fields["experience"]


@pytest.mark.parametrize(
    "dates",
    [
        "۴۹۳۱ – تحصیلات: ۷۸۳۱",
        "۴۹۳۱ – دوره کار: ٧٨٣١",
        "۴۹۳۱ – دوره کار: ۷۸۳۱ و ۸۸۳۱",
        "۴۹۳۱ – دوره کار: ۷۸۳",
        "۴۹۳۱ – دوره کار: ۰۱۲۲",
        "۴۹۳۱ – دوره کار: ۵۱۰۲",
        "۴۹۳۱ – دوره کار: ۴۹۳۱",
        "۱۳۸۷ – دوره کار: ۱۳۹۴",
        "4931 – دوره کار: 7831",
        "2019 تا2015 دوره کار: به",
        "2019 تا2015 مدت تحصیل: از",
        "2019 تا1385 مدت خدمت: از",
        "2019 تا1900 مدت خدمت: از",
        "2019 تا2015 dates: از",
        "2019 تا2015 مدت خدمت: از 2021",
    ],
)
def test_moved_label_does_not_authorize_guessing_a_range(dates: str) -> None:
    page = f"پیشینه شغلی\nسمت: دبیر\nنام شرکت: آفتاب\n{dates}"
    doc = ParsedDocument(document_id="cv", method="text", status="parsed", pages=[page])
    assert "experience" not in resume_fields(doc)


@pytest.mark.parametrize(
    "prefix",
    [
        "پیشینه تحصیلی\nسمت: دبیر\nنام شرکت: آفتاب",
        "سمت: دبیر\nنام شرکت: آفتاب",
        "سوابق کار\nسمت: دبیر\nعنوان شغلی: خبرنگار",
        "سوابق کار\nسمت: دبیر\nشرکت: دبیر",
        "سوابق کار\nسمت: دبیر\nنام شرکت: آفتاب\nپروژه‌ها",
    ],
)
def test_moved_label_requires_two_distinct_adjacent_job_fields(prefix: str) -> None:
    page = f"{prefix}\n۴۹۳۱ – دوره کار: ۷۸۳۱"
    doc = ParsedDocument(document_id="cv", method="text", status="parsed", pages=[page])
    assert "experience" not in resume_fields(doc)
