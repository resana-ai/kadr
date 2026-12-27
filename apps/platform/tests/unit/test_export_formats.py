import csv
import io
import json
import zipfile
from datetime import UTC, date, datetime

import pytest

from kadr_platform.services import export_formats as ef
from kadr_platform.services.exports import TEHRAN, next_run

ITEMS = [
    {
        "id": "job_1",
        "title": "Backend developer",
        "created_at": "2026-11-01T08:30:00Z",
        "applications": 12,
        "remote": True,
        "owner": {"name": "Negar", "email": "negar@example.com"},
        "tags": ["python", "fastapi"],
    },
    {
        "id": "job_2",
        "title": '=HYPERLINK("http://evil.example")',
        "created_at": "2026-03-21",
        "applications": 0,
        "remote": False,
        "owner": {"name": "Sara"},
    },
]


def table(locale: str = "en", calendar: str = "gregorian") -> ef.Table:
    return ef.build_table(
        ITEMS, title="Jobs", locale=locale, calendar=calendar, company="DigiNow", source="Kadr"
    )


def test_rows_are_found_and_flattened_into_labelled_columns() -> None:
    assert ef.find_rows({"items": [{"a": 1}], "next_cursor": "2"}) == [{"a": 1}]
    assert ef.find_rows({"hires": [{"a": 1}, {"a": 2}], "total": 2}) == [{"a": 1}, {"a": 2}]
    assert ef.find_rows([{"a": 1}]) == [{"a": 1}]
    assert ef.find_rows({"status": "ok"}) == [{"status": "ok"}]
    assert ef.find_rows(None) == []
    english = table()
    assert [c.key for c in english.columns][:3] == ["id", "title", "created_at"]
    assert "owner.email" in [c.key for c in english.columns]
    labels = {c.key: c.label for c in english.columns}
    assert labels["created_at"] == "Created"
    assert labels["owner.name"] == "Owner · Name"
    persian = {c.key: c.label for c in table("fa", "jalali").columns}
    assert persian["owner.name"] == "مسئول · نام"
    assert persian["applications"] == "درخواست‌ها"


def test_dates_follow_the_calendar_in_tehran_time() -> None:
    jalali = table("fa", "jalali")
    assert ef.display("2026-11-01T08:30:00Z", jalali) == "1405/08/10 12:00"
    assert ef.display("2026-03-21", jalali) == "1405/01/01"
    assert ef.display(True, jalali) == "بله"
    gregorian = table()
    assert ef.display("2026-11-01T08:30:00Z", gregorian) == "2026-11-01 12:00"
    assert ef.display(date(2026, 3, 21), gregorian) == "2026-03-21"
    assert ef.display(["a", "b"], gregorian) == "a, b"
    assert ef.display({"k": 1}, gregorian) == '{"k": 1}'
    assert ef.display("not a date 2026", gregorian) == "not a date 2026"


def test_csv_opens_cleanly_in_excel_and_cannot_run_formulas() -> None:
    data = ef.to_csv(table())
    assert data.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert rows[0][0] == "ID"
    assert rows[2][1].startswith("'=HYPERLINK")
    assert rows[1][3] == "12"
    assert data.count(b"\r\n") == 3


def test_xlsx_is_a_real_workbook_with_rtl_filters_and_dates() -> None:
    with zipfile.ZipFile(io.BytesIO(ef.to_xlsx(table("fa", "jalali")))) as book:
        names = set(book.namelist())
        sheet = book.read("xl/worksheets/sheet1.xml").decode()
        about = book.read("xl/worksheets/sheet2.xml").decode()
    assert {"[Content_Types].xml", "xl/workbook.xml", "xl/styles.xml"} <= names
    assert 'rightToLeft="1"' in sheet
    assert 'state="frozen"' in sheet
    assert '<autoFilter ref="A1:' in sheet
    assert "1405/08/10 12:00" in sheet
    assert "DigiNow" in about
    with zipfile.ZipFile(io.BytesIO(ef.to_xlsx(table()))) as book:
        sheet = book.read("xl/worksheets/sheet1.xml").decode()
    assert "rightToLeft" not in sheet
    assert '<c r="C2" s="2"><v>46327.5</v></c>' in sheet
    assert '<c r="D2"><v>12</v></c>' in sheet
    assert "&quot;http://evil.example&quot;" in sheet


def test_column_names_and_excel_serials() -> None:
    assert [ef.column_name(i) for i in (0, 25, 26, 27, 701, 702)] == [
        "A",
        "Z",
        "AA",
        "AB",
        "ZZ",
        "AAA",
    ]
    assert ef._excel_serial(date(1900, 3, 1)) == 61.0
    assert ef._excel_serial(datetime(2026, 11, 1, 12, 0, tzinfo=TEHRAN)) == 46327.5


def test_json_keeps_the_columns_and_the_values() -> None:
    payload = json.loads(ef.to_json(table()))
    assert payload["title"] == "Jobs"
    assert payload["columns"][0] == {"key": "id", "label": "ID"}
    assert payload["rows"][0]["owner.email"] == "negar@example.com"


def test_pdf_reports_render_in_both_directions() -> None:
    pytest.importorskip("weasyprint")
    assert ef.to_pdf(table("fa", "jalali")).startswith(b"%PDF-")
    html = ef.pdf_html(table("fa", "jalali"))
    assert 'dir="rtl"' in html
    assert "۱۲" in html
    hostile = ef.build_table(
        [{"name": "<script>alert(1)</script>"}],
        title="<b>Jobs</b>",
        locale="en",
        calendar="gregorian",
    )
    rendered = ef.pdf_html(hostile)
    assert "<script>" not in rendered
    assert "&lt;b&gt;Jobs&lt;/b&gt;" in rendered


def test_scheduled_exports_land_on_the_next_slot_in_tehran() -> None:
    after = datetime(2026, 11, 7, 6, 0, tzinfo=UTC)
    daily = next_run(after, cadence="daily", weekday=0, day=1, hour=8).astimezone(TEHRAN)
    assert (daily.date(), daily.hour) == (date(2026, 11, 8), 8)
    early = next_run(after, cadence="daily", weekday=0, day=1, hour=10).astimezone(TEHRAN)
    assert (early.date(), early.hour) == (date(2026, 11, 7), 10)
    weekly = next_run(after, cadence="weekly", weekday=5, day=1, hour=8).astimezone(TEHRAN)
    assert (weekly.date(), weekly.weekday()) == (date(2026, 11, 14), 5)
    monthly = next_run(after, cadence="monthly", weekday=0, day=31, hour=8).astimezone(TEHRAN)
    assert monthly.date() == date(2026, 11, 30)
    later = next_run(
        datetime(2026, 11, 30, 6, 0, tzinfo=UTC), cadence="monthly", weekday=0, day=31, hour=8
    ).astimezone(TEHRAN)
    assert later.date() == date(2026, 12, 31)
