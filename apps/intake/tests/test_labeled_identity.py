import io
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake import image_resume as reader
from kadr_intake.handler import contact_from


def _scan(prominent: bool) -> bytes:
    image = Image.new("L", (740, 760), 255)
    pen = ImageDraw.Draw(image)
    pen.rectangle((280, 22, 608, 62 if prominent else 43), fill=0)
    for i in range(6):
        y = 104 + 52 * i
        pen.rectangle((226, y, 608, y + 24), fill=0)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize("identity", ["نام: ژاله آزادی", "نام کامل: رها نویدی"])
@pytest.mark.parametrize(
    "case",
    [
        "phone_first",
        "email_first",
        "visible_mobile_fa",
        "paired_glyphs",
        "mobile_glyphs",
        "personal_fields",
        "explicit_work",
        "blank_first",
        "no_label",
        "weak_header",
        "disagree",
        "labeled_other",
        "duplicate_name",
        "duplicate_address",
        "duplicate_phone",
        "different_address",
        "different_phone",
        "unrelated_phone",
        "education",
        "role_in_first_line",
        "shared_role",
        "no_contact",
        "only_address",
        "only_mobile",
        "contact_after_job",
        "unreadable_contact",
        "manual_name",
        "manual_contacts",
        "additional_page",
        "timeout",
    ],
)
def test_repeated_label_over_a_contact_block(
    identity: str, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = "editor@example.test"
    mobile = "0912 345 6789"
    name = identity.partition(": ")[2]
    rows = ["ناخوانا", mobile, address, "درباره من", "نمونه"]
    fields = {
        "email": ParsedField(value=address, source="pattern", confidence=0.7),
        "phone": ParsedField(value="+989123456789", source="pattern", confidence=0.7),
    }
    if case == "email_first":
        rows[1:3] = [address, mobile]
    if case == "visible_mobile_fa":
        rows[1] = "۰۹۱۲ ۳۴۵ ۶۷۸۹"
    if case in {"paired_glyphs", "mobile_glyphs"}:
        fields["phone"] = fields["phone"].model_copy(update={"source": "ocr-glyph"})
        rows[1] = "ناخوانا"
        if case == "paired_glyphs":
            fields["email"] = fields["email"].model_copy(update={"source": "ocr-glyph"})
            rows[2] = "ناخوانا"
    if case in {"only_address", "personal_fields", "explicit_work"}:
        fields.pop("phone")
        rows.pop(1)
        if case == "personal_fields":
            rows[0] = "مشخصات فردی"
            rows.extend(["تجربه کاری", "سمت: مدیر برنامه", "بازه: ناخوانا"])
        if case == "explicit_work":
            rows.extend(["سمت: مدیر برنامه", "شرکت: راه شرق", "زمان: ۱۳۹۱ تا ۱۳۹۶"])
    if case == "only_mobile":
        fields.pop("email")
        rows.pop(2)
    if case == "duplicate_name":
        rows.append("نام دوم: " + name)
    if case == "labeled_other":
        rows.extend(["عنوان", "نام: نریمان بهاری", "نام: هومن آذر"])
    if case == "duplicate_address":
        rows.append("second@example.test")
    if case == "duplicate_phone":
        rows.append("0914 345 6789")
    if case == "different_address":
        rows[2] = "other@example.test"
    if case == "different_phone":
        rows[1] = "0913 345 6789"
    if case == "unrelated_phone":
        rows.insert(2, "معرف")
    if case == "education":
        rows[0] = "تحصیلات"
    if case == "role_in_first_line":
        rows[0] = "سمت: مدیر خرید"
    if case == "shared_role":
        rows.append("سمت: " + name)
    if case == "contact_after_job":
        rows = ["مقدمه", "تجربه کاری", "سمت: مدیر برنامه", *rows]
    if case == "unreadable_contact":
        rows[1] = "شماره ناخوانا"
    if case == "manual_name":
        fields["name"] = ParsedField(value="آرین آذر", source="manual", confidence=1)
    if case == "manual_contacts":
        fields = {
            key: value.model_copy(update={"source": "manual"}) for key, value in fields.items()
        }
    if case == "no_contact":
        fields.clear()
    pages = ["\n".join(rows)]
    if case == "additional_page":
        pages.append("صفحه بعد")
    doc = ParsedDocument(
        document_id="test", method="ocr", status="parsed", pages=pages, fields=fields
    )
    original = doc.model_dump()
    calls = []

    def read(data: bytes, mode: str) -> str:
        with Image.open(io.BytesIO(data)) as image:
            if image.height > 150:
                return ""
        calls.append(mode)
        if case == "blank_first" and mode == "7":
            return ""
        if case == "disagree" and mode == "6":
            return "نام: هومن خرم"
        if case == "timeout":
            raise subprocess.TimeoutExpired("tesseract", 2)
        return name if case == "no_label" else identity

    monkeypatch.setattr(reader, "_read", read)
    monkeypatch.setattr(reader, "image_contacts", lambda doc, raw: doc)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    result = reader.image_resume(doc, _scan(case != "weak_header"))
    assert doc.model_dump() == original
    assert result.pages == doc.pages
    assert contact_from(result)[1:] == contact_from(doc)[1:]
    assert len(calls) <= 4
    if case in {
        "phone_first",
        "email_first",
        "visible_mobile_fa",
        "paired_glyphs",
        "mobile_glyphs",
        "personal_fields",
        "explicit_work",
        "blank_first",
    }:
        identity_field = result.fields["name"]
        assert identity_field.source == "ocr-header"
        assert identity_field.confidence <= 0.5
        assert identity_field.value == name
        assert {k: v for k, v in result.fields.items() if k != "name"} == fields
    else:
        assert result == doc
