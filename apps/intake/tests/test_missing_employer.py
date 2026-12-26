import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as reader


@pytest.mark.parametrize("employer_first", [False, True])
@pytest.mark.parametrize("heading", ["سوابق کاری", "تجربه کاری"])
@pytest.mark.parametrize(
    "case",
    [
        "known",
        "different_period",
        "different_role",
        "renamed_employer",
        "course",
        "second_title",
        "manual_field",
        "unlabeled",
        "two_entries",
        "unreadable",
        "same_as_name",
        "same_as_role",
        "conflicting_section",
        "unrelated",
        "timeout",
        "unreadable_first",
        "unreadable_period",
        "conflicting_fallback",
        "fallback_missing_label",
        "fallback_timeout",
        "bounds_only",
        "bounds_changed_employer",
        "bounds_changed_role",
        "bounds_changed_year",
        "bounds_wrong_course",
        "bounds_unmarked",
        "bounds_different_section",
        "bounds_empty",
        "bounds_timeout",
    ],
)
def test_work_entry_lost_an_employer_line(
    employer_first: bool, heading: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    role = "سمت: مدیر شبکه"
    dates = "بازه: ۱۳۹۱ تا ۱۳۹۵"
    company = "کارفرما: صنایع گیتی"
    if case == "course":
        heading = "تحصیلات"
    if case == "same_as_name":
        company = "کارفرما: نادر مرادی"
    if case == "same_as_role":
        company = "کارفرما: مدیر شبکه"
    if case == "unlabeled":
        company = "صنایع گیتی"
    source = [heading, role, dates]
    if case == "second_title":
        source.append("نقش: طراح نرم افزار")
    if case == "two_entries":
        source.extend(["سمت: پشتیبان", "کارفرما: نور", "بازه: ۱۳۹۶ تا ۱۳۹۷"])
    fields = {
        "name": ParsedField(value="نادر مرادی", source="manual", confidence=1),
        "email": ParsedField(value="owner@example.test", source="manual", confidence=1),
    }
    if case == "manual_field":
        fields["experience"] = ParsedField(value=[], source="manual", confidence=1)
    doc = ParsedDocument(
        document_id="one", method="ocr", status="parsed", pages=["\n".join(source)], fields=fields
    )
    original = doc.model_dump()
    layout = [company, role] if employer_first else [role, company]
    widths = {heading: 158, role: 180, dates: 212, company: 235}
    page = Image.new("L", (500, 340), 255)
    ink = ImageDraw.Draw(page)
    for i, text in enumerate([heading, *layout, dates]):
        ink.rectangle((40, 10 + 66 * i, 39 + widths[text], 42 + 66 * i), fill=0)

    def read(data: bytes, mode: str) -> str:
        if mode == "6":
            if case == "timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case.startswith("bounds_"):
                head = "آموزش" if case == "bounds_wrong_course" else heading
                if case == "bounds_different_section":
                    head = "سوابق شغلی"
                return head + "\n" + dates
            value = "\n".join([heading, *layout, dates])
            if case == "different_role":
                return value.replace(role, "سمت: مدیر آزمایشگاه")
            if case == "conflicting_section":
                return value.replace(heading, "دوره آموزشی")
            if case == "unrelated":
                return value.replace(company, "پروژه: صنایع گیتی")
            return value
        with Image.open(io.BytesIO(data)) as crop:
            width = crop.width - 34
        if mode == "8":
            if case == "fallback_timeout":
                raise subprocess.TimeoutExpired("tesseract", 2)
            if case == "conflicting_fallback":
                return "کارفرما: صنايع بهار"
            if case == "fallback_missing_label":
                return "صنایع گیتی"
            if case == "unreadable_first" and width == round(widths[company] * 1.4):
                return company
            if case == "unreadable_period" and width == round(widths[dates] * 1.4):
                return dates
            return ""
        if mode != "13":
            return ""
        if case.startswith("bounds_"):
            if width == widths[dates] and case == "bounds_changed_year":
                return dates.replace("۱۳۹۵", "۱۳۹۶")
            if width == widths[role] * 2:
                if case == "bounds_timeout":
                    raise subprocess.TimeoutExpired("tesseract", 2)
                if case == "bounds_empty":
                    return ""
                return "سمت: مدیر آزمایشگاه" if case == "bounds_changed_role" else role
            if width == widths[company] * 2:
                if case == "bounds_unmarked":
                    return "صنایع گیتی"
                if case == "bounds_changed_employer":
                    return "کارفرما: صنایع دیگر"
        if width == widths[company] and case in {
            "unreadable_first",
            "conflicting_fallback",
            "fallback_missing_label",
            "fallback_timeout",
        }:
            return ""
        if width == widths[dates] and case == "unreadable_period":
            return ""
        if width == widths[dates] and case == "different_period":
            return "بازه: ۱۳۹۰ تا ۱۳۹۶"
        if width == widths[company] * 2:
            if case == "renamed_employer":
                return "کارفرما: صنایع شرق"
            if case == "unreadable":
                return ""
            return company
        return next((key for key, size in widths.items() if size == width), "")

    monkeypatch.setattr(Path, "is_file", lambda _: True)
    monkeypatch.setattr(reader, "_read", read)
    result = reader.image_resume(doc, reader._image_bytes(page))
    assert doc.model_dump() == original
    assert result.pages == doc.pages
    assert result.fields["name"] == fields["name"]
    assert result.fields["email"] == fields["email"]
    if case in {"known", "unreadable_first", "unreadable_period", "bounds_only"}:
        entry = result.fields["experience"]
        assert entry.source == "ocr-layout"
        assert entry.confidence <= 0.5
        assert entry.value == [
            {"title": "مدیر شبکه", "company": "صنایع گیتی", "from": "1391", "to": "1395"}
        ]
    else:
        assert result == doc
