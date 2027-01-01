import pytest

from kadr_platform.services import documents
from kadr_platform.services.documents import contact_fields


@pytest.mark.parametrize(
    "value",
    [
        "+98 912 345 6789",
        "۰۰۹۸۹۱۲۳۴۵۶۷۸۹",
        "09123456789",
        "۰۹۱۲ ۳۴۵۶۷۸۹",
        "912-345-6789",
        "989123456789+",
        "۹۸ ۹۱۲ ۳۴۵ ۶۷۸۹ +",
    ],
)
def test_whole_mobile_numbers_include_rtl_country_markers(value: str) -> None:
    fields = contact_fields([f"تماس: {value}\nآدرس: اصفهان"])
    assert fields["phone"]["value"] == "+989123456789"


@pytest.mark.parametrize(
    "value",
    [
        "123091234567890",
        "1239123456789",
        "091234567890",
        "9123456789@example.org",
        "order-55509123456789",
        "912\n3456789",
        "+44 912 345 6789",
        "9123456789+",
    ],
)
def test_no_substrings_of_ids_emails_or_other_country_numbers(value: str) -> None:
    assert "phone" not in contact_fields([value])


def test_two_trailing_plus_numbers_do_not_collapse_into_one_contact() -> None:
    first = contact_fields(["989000000172+"])
    second = contact_fields(["989000000136+"])
    assert first["phone"]["value"] == "+989000000172"
    assert second["phone"]["value"] == "+989000000136"


def test_layout_mobile_requires_visible_full_digit_run_on_the_same_page() -> None:
    number = "۰۹۱۲۳۴۵۶۷۸۹"
    data = documents._render_pdf(f'<html lang="fa"><body><p dir="ltr">{number}</p></body></html>')
    assert documents._layout_phone(data, [number[::-1]]) == "+989123456789"
    assert documents._layout_phone(data, [number]) is None
    assert documents._layout_phone(data, ["۱" + number[::-1]]) is None
    assert documents._layout_phone(data, [number[::-1] + "@example.org"]) is None
    assert documents._layout_phone(data, [number[::-1], number[::-1]]) is None
    assert documents._layout_phone(data, ["", number[::-1]]) is None
    assert documents._layout_phone(data, ["۵" + number[::-1][1:]]) is None
    assert documents._layout_phone(data, ["98765432190"]) is None
    assert documents._layout_phone(data, ["۰۹۱۲۳۴۵۶۷۹۰"]) is None
    assert documents._layout_phone(b"invalid", [number[::-1]]) is None
    assert documents._layout_phone(b"a" * (10 * 1024 * 1024 + 1), [number[::-1]]) is None
    assert documents._pdf_images(data)[0].startswith(b"\x89PNG")


def test_ambiguous_second_reader_cannot_invent_or_replace_a_contact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    phone = "۰۹۱۲۳۴۵۶۷۸۹"
    for layout in (phone + "\n" + phone, phone + "۹", "پلاک " + phone, phone[::-1], ""):
        monkeypatch.setattr(documents, "_layout_text", lambda _data, _index, page=layout: page)
        assert documents._layout_phone(b"pdf", [phone[::-1]]) is None


@pytest.mark.parametrize(
    "value",
    ["۰۹۱۲۳۴۵۶۷۹۰", "٠٩١٢٣٤٥٦٧٩٠", "۰۹۱۲ ۳۴۵ ۶۷۹۰", "۰۹۱۲-۳۴۵-۶۷۹۰"],
)
def test_ambiguous_rtl_digits_require_confirmation_without_swapping(value: str) -> None:
    phone = contact_fields(["سابقه", f"تماس: {value}"])["phone"]
    assert phone == {"value": "+989123456790", "confidence": 0.60, "source": "pattern"}


@pytest.mark.parametrize(
    "value",
    ["09123456790", "+۹۸۹۱۲۳۴۵۶۷۹۰", "۰۹۱۲۳۴۳۲۱۹۰", "۰۹۱۲۳۴۵۶۷۹۱"],
)
def test_unambiguous_numbers_preserve_pattern_confidence(value: str) -> None:
    assert contact_fields([value])["phone"]["confidence"] == 0.95


@pytest.mark.parametrize(
    ("layer", "layout"),
    [
        ("موبایل: ۹۸۷۶-۵۴۳-۲۱۹۰", "موبایل: ۰۹۱۲-۳۴۵-۶۷۸۹"),
        ("تلفن همراه: +۹۸۷۶۵۴۳۲۱۹۸۹", "تلفن همراه: +۹۸۹۱۲۳۴۵۶۷۸۹"),
        ("۹۸۷۶ ۵۴۳ ۲۱۹ ۸۹۰۰", "۰۰۹۸ ۹۱۲ ۳۴۵ ۶۷۸۹"),
        ("شماره تماس: ٩٨٧٦ ٥٤٣ ٢١٩٠", "شماره تماس: ٠٩١٢ ٣٤٥ ٦٧٨٩"),
    ],
)
def test_grouped_rtl_mobile_requires_independent_evidence(
    layer: str, layout: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: layout)
    assert documents._layout_phone(b"pdf", [layer]) == "+989123456789"
    assert documents._layout_phone(b"pdf", [layer, layer]) is None
    assert documents._layout_phone(b"pdf", ["پرونده: " + layer]) is None
    assert documents._layout_phone(b"pdf", [layer + "@example.test"]) is None
    assert documents._layout_phone(b"pdf", ["5" + layer]) is None


@pytest.mark.parametrize(
    ("joined", "separate"),
    [
        (":لیمیاali.tag+work@EXAMPLE.test", "ali.tag+work@example.test :لیمیا"),
        (":یکینورتکلا تسپm_3@example.test", "m_3@example.test :یکینورتکلا تسپ"),
        ("ایمیلmary@example.test", "ایمیل: mary@example.test"),
    ],
)
def test_pdf_label_cannot_become_part_of_a_delivery_address(
    joined: str, separate: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = [joined]
    fields = contact_fields(pages)
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: separate)
    documents._pdf_contacts(b"pdf", pages, fields)
    assert fields["email"] == {
        "value": contact_fields([separate])["email"]["value"],
        "source": "pdf-layout",
        "confidence": 0.65,
    }


@pytest.mark.parametrize(
    "other",
    [
        "",
        "mary@example.test",
        "ایمیل: mar@example.test",
        "ایمیل: mary@another.test",
        "ایمیل: mary@example.test, second@example.test",
        "شخص: mary@example.test",
    ],
)
def test_pdf_address_with_no_unambiguous_corroboration_is_omitted(
    other: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = ["ایمیلmary@example.test"]
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: other)
    fields = contact_fields(pages)
    documents._pdf_contacts(b"pdf", pages, fields)
    assert "email" not in fields


def test_matching_unicode_mailbox_stays_intact(monkeypatch: pytest.MonkeyPatch) -> None:
    address = "بهارqa@example.test"
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: address)
    fields = contact_fields([address])
    documents._pdf_contacts(b"pdf", [address], fields)
    assert fields == contact_fields([address])


@pytest.mark.parametrize(
    ("layer", "layout"),
    [
        ("۹۸۷۶ ۵۴۳ ۲۱۹۰", "۶۷۸۹ ۳۴۵ ۰۹۱۲"),
        ("۲۱۹۰-۵۴۳-۹۸۷۶", "۰۹۱۲-۳۴۵-۶۷۸۹"),
        ("شماره همراه: +۹۸۷۶ ۵۴۳ ۲۱۹ ۸۹", "شماره همراه: ۶۷۸۹ ۳۴۵ ۹۱۲ +۹۸"),
        ("موبایل: ۸۹۰۰ ۲۱۹ ۵۴۳ ۹۸۷۶", "موبایل: ۰۰۹۸ ۹۱۲ ۳۴۵ ۶۷۸۹"),
    ],
)
def test_pdf_group_traversal_requires_a_unique_mobile(
    layer: str, layout: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = contact_fields([layer])
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: layout)
    documents._pdf_contacts(b"pdf", [layer], fields)
    assert fields["phone"] == {"value": "+989123456789", "source": "pdf-layout", "confidence": 0.65}
    wrong = layout.replace("۳۴۵", "۳۴۴")
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: wrong)
    assert documents._layout_phone(b"pdf", [layer]) is None


def test_ambiguous_group_traversal_is_not_a_contact(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "_layout_text", lambda _d, _i: "۰۹۱۲ ۳۴۵ ۰۹۸۷")
    assert documents._layout_phone(b"pdf", ["۲۱۹۰ ۵۴۳ ۷۸۹۰"]) is None
