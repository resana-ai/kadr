import pytest

from kadr_api.models import Candidate
from kadr_api.services.candidates import _resume_similarity


def test_shared_name_or_title_alone_is_insufficient() -> None:
    a = Candidate(name="نرگس اسدی", search_text="نرگس اسدی تهران")
    b = Candidate(name="نرگس اسدی", search_text="نرگس اسدی تهران")
    assert _resume_similarity(a, b) == 0
    a.profile = {"experience": [{"title": "مدیر فروش", "company": "نسیم"}]}
    b.profile = {"experience": [{"title": "مدیر فروش", "company": "سپهر"}]}
    assert _resume_similarity(a, b) == 0
    b.profile = {"experience": [{"title": "مدیر فروش", "company": "نسيم"}]}
    assert _resume_similarity(a, b) > 0.6


def test_resume_similarity_ignores_broken_profile_shapes() -> None:
    a = Candidate(search_text="نام", profile={"experience": None})
    b = Candidate(
        search_text="نام", profile={"experience": ["unknown", {"title": 27, "company": None}]}
    )
    assert _resume_similarity(a, b) == 0


def test_namesakes_doing_the_same_job_in_different_periods_are_not_one_person() -> None:
    role = {"title": "مسئول انبار", "company": "سپهر"}
    first = {**role, "from": "۱۳۹۴", "to": "۱۳۹۶"}
    later = {**role, "from": "1401", "to": "1404"}
    a = Candidate(name="سارا زند", profile={"experience": [first]})
    b = Candidate(name=a.name, profile={"experience": [later]})
    assert _resume_similarity(a, b) == _resume_similarity(b, a) == 0
    b.profile = {"experience": [later, {**role, "from": "1394", "to": "1397"}]}
    assert _resume_similarity(a, b) == _resume_similarity(b, a) == 1


def test_scan_flags_apply_only_to_ocr_contacts_pending_confirmation() -> None:
    from kadr_api.services.candidates import _unreviewed_scan

    candidate = Candidate(
        field_sources={
            "email": {"source": "ocr", "low_confidence": True},
            "phone": {"source": "manual", "low_confidence": True},
        }
    )
    assert _unreviewed_scan(candidate, "email")
    assert not _unreviewed_scan(candidate, "phone")
    candidate.field_sources["email"]["low_confidence"] = False
    assert not _unreviewed_scan(candidate, "email")


def test_an_employer_and_title_require_corroboration_on_both_documents() -> None:
    shared = "نگین مرادی آدرس تهران رزومه شغلی مهارتها ارتباطات مدیریت پروژه تحصیلات کارشناسی سابقه"
    a = Candidate(
        search_text=f"{shared} تحلیلگر داده صنایع تبریز",
        profile={"experience": [{"title": "تحلیلگر داده", "company": "صنایع تبریز"}]},
    )
    b = Candidate(search_text=f"{shared} تحلیلگر داده مرکز فروش")
    assert _resume_similarity(a, b) == 0
    assert _resume_similarity(b, a) == 0
    b.search_text = f"{shared} صنایع تبریز | تحلیلگر داده | 1401 تا 1404"
    assert _resume_similarity(a, b) >= 0.6
    assert _resume_similarity(b, a) >= 0.6


def test_template_and_similar_names_are_not_evidence_by_themselves() -> None:
    shared = "نگین مرادی آدرس تهران رزومه شغلی مهارتها ارتباطات مدیریت پروژه تحصیلات کارشناسی سابقه"
    a = Candidate(search_text=f"{shared} مدیر پروژه فروش بازاریابی")
    b = Candidate(search_text=f"{shared} کارشناس آزمایشگاه کنترل کیفیت")
    assert _resume_similarity(a, b) < 0.6


def test_same_job_is_not_a_name_match_when_both_scans_lost_the_name() -> None:
    profile = {"experience": [{"title": "توسعه دهنده وب", "company": "سپید"}]}
    a = Candidate(name="توسعه دهنده وب", profile=profile)
    b = Candidate(name="توسعه‌دهنده وب", profile=profile)
    assert _resume_similarity(a, b) == 0


def test_scan_typo_requires_identity_matching_dates_and_a_second_fact() -> None:
    role = {"title": "مهندس شبکه", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    a = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = {**role, "company": "نسیم فردا".replace("س", "ش")}
    b = Candidate(name=a.name, profile={"experience": [scan]})
    assert _resume_similarity(a, b) == 0
    b.field_sources = {"phone": {"source": "ocr", "low_confidence": True}}
    assert 0.6 <= _resume_similarity(a, b) < 0.8
    assert _resume_similarity(b, a) == _resume_similarity(a, b)
    b.name = "پریا اسدی"
    assert _resume_similarity(a, b) == 0
    b.name = a.name
    scan["to"] = "1398"
    assert _resume_similarity(a, b) == 0
    scan["to"] = "1397"
    scan["title"] = "پژوهشگر"
    assert _resume_similarity(a, b) == 0


def test_damaged_scan_row_needs_exact_identity_same_role_and_a_date() -> None:
    role = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    record = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = Candidate(
        name=record.name, field_sources={"phone": {"source": "ocr", "low_confidence": True}}
    )
    for row in [
        "طراح ارشد | نسیم فردا | 1 تا 1397",
        "طراح ارشد در نسیم فردا از ۱۳۹۵ تا ۱۲۹۷",
        "سمت: طراح ارشد شرکت: نسیم فردا بازه: 1395 تا 13927",
    ]:
        scan.search_text = f"سوابق کاری {row} مهارت ها"
        assert 0.6 <= _resume_similarity(record, scan) < 0.7
        assert _resume_similarity(scan, record) == _resume_similarity(record, scan)
    for row in [
        "طراح ارشد | نسیم فردا | 1381 تا 1387",
        "طراح ارشد | نسیم فردا | 1395 تا 1403",
        "سرطراح ارشد | نسیم فردا | 1 تا 1397",
        "طراح ارشد | نسیم امروز | 1 تا 1397",
        "طراح ارشد شرکت: نسیم فردا بازه: 1395 تا 1403",
        "طراح ارشد شرکت: نسیم فردا بازه: 1395 تا 13927",
        "سمت: طراح ارشد محل آموزش: نسیم فردا بازه: 1395 تا 13927",
        "طراح ارشد | نسیم فردا | تاریخ تولد 1395 تا 1397",
        "طراح ارشد نسیم فردا تحصیلات 1395 تا 1397",
    ]:
        scan.search_text = row
        assert _resume_similarity(record, scan) == 0
    scan.search_text = "طراح ارشد | نسیم فردا | 1 تا 1397"
    scan.name = "ناهید اسدی"
    assert _resume_similarity(record, scan) == 0
    scan.name = record.name
    scan.field_sources = {"phone": {"source": "manual"}}
    assert _resume_similarity(record, scan) == 0
    scan.field_sources = {"phone": {"source": "ocr", "low_confidence": True}}
    scan.profile = {"experience": [{**role, "company": "آینده"}]}
    assert _resume_similarity(record, scan) == 0


@pytest.mark.parametrize(
    ("dates", "match"),
    [
        ("۱ تا ۱۳۹۷", True),
        ("۹۵ تا ۱۳۹۷", True),
        ("۱۳۹۵ تا ۹۷", True),
        ("۱۳۹۵ تا ۱۳۹۲۷", True),
        ("۱۳۹۵ تا ۱۲۹۷", True),
        ("۵۷ تا ۱۳۹۷", False),
        ("۱۱ تا ۱۳۹۷", False),
        ("۱۳۹۵ تا ۳۹", False),
        ("۱۳۹۵ تا ۱۲۳۴۵", False),
        ("۱۳۹۵ تا ۰۰۰۰", False),
        ("۱۳۹۵ تا ۱۳۹۸", False),
        ("۱۹۹۵ تا ۱۳۹۷", False),
        ("۹۵ تا ۹۷", False),
    ],
)
def test_partial_scan_period_must_not_contradict_the_record(dates: str, match: bool) -> None:
    role = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = Candidate(
        name=known.name,
        search_text=f"سوابق شغلی طراح ارشد | نسیم فردا | {dates}",
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    assert (
        _resume_similarity(scan, known) == _resume_similarity(known, scan) == (0.65 if match else 0)
    )


@pytest.mark.parametrize("company", ["ندا اسدی", "طراح ارشد"])
def test_employer_cannot_duplicate_the_applicant_or_role_in_a_damaged_scan(company: str) -> None:
    role = {"title": "طراح ارشد", "company": company, "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = Candidate(
        name=known.name,
        search_text=f"سوابق شغلی سمت: طراح ارشد شرکت: {company} زمان: ۱۳۹۵ تا ۱",
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0


def test_unconfirmed_layout_contact_needs_review_without_enabling_scan_similarity() -> None:
    from kadr_api.services.candidates import _unreviewed_contact, _unreviewed_scan

    candidate = Candidate(field_sources={"phone": {"source": "pdf-layout", "low_confidence": True}})
    assert _unreviewed_contact(candidate, "phone")
    assert not _unreviewed_contact(candidate, "email")
    assert not _unreviewed_scan(candidate, "phone")
    candidate.field_sources["phone"]["low_confidence"] = False
    assert not _unreviewed_contact(candidate, "phone")


@pytest.mark.parametrize(
    "row",
    [
        "شرکت: نسیم فردا سمت: طراح ارشد مدت همکاری: ۱ تا ۱۳۹۷",
        "عنوان شغلی: طراح ارشد کارفرما: نسیم فردا زمان: 1395 تا 1",
        "نقش: طراح ارشد | محل کار: نسیم فردا | تاریخ: ۱۳۹۵ تا ۱",
        "Company: نسیم فردا; Job title: طراح ارشد; Dates: 1395 to 1",
    ],
)
def test_labelled_scan_order_identifies_a_review_pair_only(row: str) -> None:
    role = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    record = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = Candidate(
        name=record.name,
        search_text=f"سوابق شغلی {row}",
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(record, scan) == _resume_similarity(scan, record) == 0.65
    scan.name = "ندا محمدی"
    assert _resume_similarity(record, scan) == 0
    scan.name = record.name
    scan.field_sources = {"email": {"source": "manual"}}
    assert _resume_similarity(record, scan) == 0


@pytest.mark.parametrize(
    "row",
    [
        "شرکت: نسیم فردا سمت: طراح ارشد زمان: 1395 تا 1401",
        "سمت: طراح ارشد شرکت: نسیم فردا بازه: 1391 تا 1397",
        "طراح ارشد | نسیم فردا | 1395 تا 1401",
        "طراح ارشد | نسیم فردا | 1395 تا 1 و طراح ارشد | نسیم فردا | 1395 تا 1401",
    ],
)
def test_template_similarity_cannot_override_a_conflicting_scan_date(row: str) -> None:
    template = "آدرس تهران مهارت طراحی برند تجربه چاپ انتشار آموزش مدیریت پروژه کارشناسی سوابق شغلی"
    role = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    record = Candidate(
        name="ندا اسدی",
        profile={"experience": [role]},
        search_text=f"{template} سمت: طراح ارشد شرکت: نسیم فردا بازه: 1395 تا 1397",
    )
    scan = Candidate(
        name=record.name,
        search_text=f"{template} {row}",
        field_sources={"phone": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(record, scan) == _resume_similarity(scan, record) == 0


@pytest.mark.parametrize(
    "row",
    [
        "سمت: معاون طراح ارشد شرکت: نسیم فردا مدت همکاری: 1395 تا 1",
        "شرکت: نسیم فردا سمت: طراح ارشد تاریخ تولد: 1395 تا 1",
        "محل کار: نسیم فردا سمت: طراح ارشد زمان: 1 تا 2",
        "شرکت: نسیم فردا سمت: طراح ارشد تحصیلات: دانشگاه زمان: 1395 تا 1",
        "شرکت: نسیم فردا سمت: طراح ارشد تاریخ: 1 تا 1395",
    ],
)
def test_labels_do_not_admit_a_partial_title_or_unrelated_dates(row: str) -> None:
    role = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    record = Candidate(name="ندا اسدی", profile={"experience": [role]})
    scan = Candidate(
        name=record.name,
        search_text=row,
        field_sources={"phone": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(record, scan) == _resume_similarity(scan, record) == 0


@pytest.mark.parametrize(
    ("row", "start", "end", "company", "title"),
    [
        (
            "سوابق شغلی\n۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
            "1395",
            "1397",
            "نسیم فردا",
            "طراح ارشد",
        ),
        (
            "تجربه‌های کاری: ۱۳۹۵–۱۳۹۷ • نسيم فردا • طراح ارشد\nمهارت‌ها: طراحی",
            "1395",
            "1397",
            "نسیم فردا",
            "طراح ارشد",
        ),
        (
            "سوابق حرفه‌ای ۱۳۹۵ تا ۱۳۹۷ — نسیم فردا — طراح ارشد تحصیلات",
            "1395",
            "1397",
            "نسیم فردا",
            "طراح ارشد",
        ),
        (
            "Work Experience: 2018 to 2021 | East Labs | Architect Education: Biology",
            "2018",
            "2021",
            "East Labs",
            "Architect",
        ),
        (
            "Employment history 2018-2021|East Labs|Data Analyst",
            "2018",
            "2021",
            "East Labs",
            "Data Analyst",
        ),
        (
            "Employment history Data Analyst - North-West Labs - 2018-2021",
            "2018",
            "2021",
            "North-West Labs",
            "Data Analyst",
        ),
        (
            "سوابق شغلی: طراح ارشد – نسیم فردا – ۱۳۹۵ تا ۱۳۹۷ مهارت‌ها: چاپ",
            "1395",
            "1397",
            "نسیم فردا",
            "طراح ارشد",
        ),
        (
            "Employment history 2018-2021 - North-West Labs - Data Analyst",
            "2018",
            "2021",
            "North-West Labs",
            "Data Analyst",
        ),
        (
            "سوابق شغلی ۱۳۹۵ تا ۱۳۹۷ – نسیم فردا – طراح ارشد",
            "1395",
            "1397",
            "نسیم فردا",
            "طراح ارشد",
        ),
    ],
)
def test_exact_work_columns_support_review_only(
    row: str, start: str, end: str, company: str, title: str
) -> None:
    job = {"company": company, "title": title, "from": start, "to": end}
    known = Candidate(name="ندا اسدی", profile={"experience": [job]})
    scan = Candidate(
        name=known.name,
        search_text="ندا اسدی تهران " + row,
        field_sources={"phone": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0.65
    scan.name = "پریسا اسدی"
    assert _resume_similarity(scan, known) == 0
    scan.name = known.name
    for source, low in [("manual", True), ("ocr", False), ("pdf-layout", True)]:
        scan.field_sources = {"phone": {"source": source, "low_confidence": low}}
        assert _resume_similarity(known, scan) == 0
    scan.field_sources = {"phone": {"source": "ocr", "low_confidence": True}}
    scan.profile = {"experience": [{**job, "from": "1400", "to": "1401"}]}
    assert _resume_similarity(scan, known) == 0


@pytest.mark.parametrize(
    "row",
    [
        "۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "تحصیلات ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "پروژه‌ها ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری آموزش ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری زمان تولد: ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۲۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۸ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱۳۹۷ تا ۱۳۹۵ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم امروز | طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | معاون طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد نمایشگاه",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد |",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا • طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷-نسیم فردا-طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ - نسیم فردا – طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ - نسیم فردا - معاون طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ - نسیم فردا - طراح ارشد - آزمون",
        "سوابق کاری معاون طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱۳۹۷",
        "سوابق کاری طراح ارشد – نسیم فردا - ۱۳۹۵ تا ۱۳۹۷",
        "سوابق کاری طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱",
        "سوابق کاری طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱۳۹۷ دوره آموزش",
        "سوابق کاری طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱۳۹۷ ۱۳۹۹ تا ۱۴۰۱",
        "تحصیلات طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱۳۹۷",
        "طراح ارشد - نسیم فردا - ۱۳۹۵ تا ۱۳۹۷",
        "تحصیلات ۱۳۹۵ تا ۱۳۹۷ - نسیم فردا - طراح ارشد",
        "سوابق کاری ۱۳۹ تا ۱۳۹۷ - نسیم فردا - طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد | ۱۳۹۹ تا ۱۴۰۰",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد مهارت‌ها: ۱۳۹۹ تا ۱۴۰۰",
        "۱۳۹۴ تا ۱۳۹۶ | نسیم فردا | طراح ارشد سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد: کلاس‌های کاری",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد @example.org",
        "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد +",
        "متن " * 6000 + "سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | نسیم فردا | طراح ارشد",
    ],
    ids=lambda row: str(row[:50]) if len(row) < 100 else "oversize",
)
def test_date_first_scan_refuses_weak_or_conflicting_evidence(row: str) -> None:
    job = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی", profile={"experience": [job]})
    scan = Candidate(
        name=known.name,
        search_text=row,
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0


def test_date_first_work_requires_complete_history_and_distinct_facts() -> None:
    job = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی")
    scan = Candidate(
        name=known.name, field_sources={"email": {"source": "ocr", "low_confidence": True}}
    )
    for item in [
        {**job, "to": ""},
        {**job, "from": "unknown"},
        {**job, "company": "ندا اسدی"},
        {**job, "title": "ندا اسدی"},
        {**job, "company": job["title"]},
    ]:
        known.profile = {"experience": [item]}
        scan.search_text = f"سوابق کاری ۱۳۹۵ تا ۱۳۹۷ | {item['company']} | {item['title']}"
        assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0


@pytest.mark.parametrize(
    ("line", "match"),
    [
        ("سوابق شغلی مدت همکاری: ۱۳۹۵ تا ۱۳۹۷ | نقش: طراح ارشد | کارفرما: نسیم فردا", True),
        ("تجربه کاری: سمت: طراح ارشد؛ زمان: ۱۳۹۵ تا ۱۳۹۷؛ شرکت: نسیم فردا", True),
        ("سوابق کاری کارفرما: نسیم فردا • بازه: ۱۳۹۵ تا ۱۳۹۷ • عنوان شغلی: طراح ارشد", True),
        ("Employment history Dates: 1395 to 1397; Employer: نسیم فردا; Role: طراح ارشد", True),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: معاون طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم امروز | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۶ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹ | شرکت: نسیم فردا | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۷ تا ۱۳۹۵ | شرکت: نسیم فردا | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | سمت: نسیم فردا | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا ؛ سمت: طراح ارشد", False),
        ("زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد", False),
        ("تحصیلات زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | پروژه: طراح ارشد", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد | هزینه", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد ۱۴۰۱ تا ۱۴۰۳", False),
        ("سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد @", False),
        (
            "سوابق کاری ۱۳۹۲ تا ۱۳۹۴ سوابق کاری زمان: ۱۳۹۵ تا ۱۳۹۷ | شرکت: نسیم فردا | سمت: طراح ارشد",
            False,
        ),
    ],
)
def test_preserve_labeled_scan_columns_on_legacy_profiles(line: str, match: bool) -> None:
    job = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی", profile={"experience": [job]})
    scan = Candidate(
        name=known.name,
        search_text=f"ندا اسدی {line} مهارت‌ها: طراحی",
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    result = _resume_similarity(known, scan)
    assert result == _resume_similarity(scan, known) == (0.65 if match else 0)
    scan.name = "ندا اسدیان"
    assert _resume_similarity(scan, known) == 0
    scan.name = known.name
    scan.field_sources = {"email": {"source": "manual"}}
    assert _resume_similarity(scan, known) == 0


@pytest.mark.parametrize(
    "row",
    [
        "سوابق کاری معاون طراح ارشد | نسیم فردا | ۱۳۹۵ تا ۱۳۹۷",
        "سوابق کاری دستیار طراح ارشد در نسیم فردا از ۱۳۹۵ تا ۱۳۹۷",
        "تجربه‌های کاری: مشاور طراح ارشد • نسیم فردا • ۱۳۹۵ تا ۱۳۹۷",
        "نقش: جانشین طراح ارشد | نسیم فردا | ۱۳۹۵ تا ۱۳۹۷",
        "سوابق شغلی سرپرست طراح ارشد در نسیم فردا از ۱۳۹۵ تا ۱",
    ],
)
def test_exact_job_heading_does_not_allow_shortened_title_in_damaged_scan(row: str) -> None:
    job = {"title": "طراح ارشد", "company": "نسیم فردا", "from": "1395", "to": "1397"}
    known = Candidate(name="ندا اسدی", profile={"experience": [job]})
    scan = Candidate(
        name=known.name,
        search_text=f"ندا اسدی مدیر تهران {row}",
        field_sources={"email": {"source": "ocr", "low_confidence": True}},
    )
    assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0
    known.profile = {
        "experience": [{**job, "title": row.split("طراح ارشد")[0].split()[-1] + " طراح ارشد"}]
    }
    assert _resume_similarity(scan, known) == _resume_similarity(known, scan) == 0.65
