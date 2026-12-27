import pytest
from hypothesis import given
from hypothesis import strategies as st

from kadr_common.text import (
    clean_fa,
    compact_key,
    mask_email,
    mask_phone,
    normalize_email,
    normalize_fa,
    normalize_phone,
    phonetic_skeleton,
    search_key,
    to_fa_digits,
    transliterate,
)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("علي", "علی"),
        ("كارشناس", "کارشناس"),
        ("۱۴۰۵", "1405"),
        ("١٤٠٥", "1405"),
        ("کارشناس‌ارشد", "کارشناس ارشد"),
        ("مُحَمَّد", "محمد"),
        ("فاطمة", "فاطمه"),
        ("  برنامه‌نویس   Go ", "برنامه نویس go"),
    ],
)
def test_search_keys_unify_persian_variants(a: str, b: str) -> None:
    assert compact_key(a) == compact_key(b)


def test_normalize_keeps_single_zwnj_and_trims() -> None:
    assert normalize_fa("می‌‌خواهم  ") == "می‌خواهم"
    assert normalize_fa("نیم ‌ فاصله") == "نیم‌فاصله"


def test_search_key_is_space_separated_and_lower() -> None:
    assert search_key("Senior GO‌Developer") == "senior go developer"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("۰۹۱۲۳۴۵۶۷۸۹", "+989123456789"),
        ("0912 345 6789", "+989123456789"),
        ("9123456789", "+989123456789"),
        ("+98 912 345 6789", "+989123456789"),
        ("00989123456789", "+989123456789"),
        ("989123456789", "+989123456789"),
        ("+44 20 7946 0958", "+442079460958"),
        ("12345", None),
        ("+98912", None),
        ("", None),
    ],
)
def test_phone_e164(raw: str, expected: str | None) -> None:
    assert normalize_phone(raw) == expected


def test_email_normalisation() -> None:
    assert normalize_email("  Negar.Ahmadi@Example.COM ") == "negar.ahmadi@example.com"
    assert normalize_email("not-an-email") is None


@pytest.mark.parametrize(
    ("fa", "latin"),
    [
        ("نگار", "Negar"),
        ("محمد", "Mohammad"),
        ("حسین", "Hossein"),
        ("احمدی", "Ahmadi"),
        ("رضا", "Reza"),
        ("علی", "Ali"),
    ],
)
def test_phonetic_skeleton_matches_finglish(fa: str, latin: str) -> None:
    assert phonetic_skeleton(fa) == phonetic_skeleton(latin)


def test_transliterate_basic() -> None:
    assert transliterate("نگار") == "ngar"


def test_masks() -> None:
    assert mask_email("negar@example.com") == "n***@example.com"
    assert mask_phone("+989123456789") == "+989*****89"
    assert to_fa_digits("2026") == "۲۰۲۶"


@given(st.text())
def test_normalisation_is_idempotent(value: str) -> None:
    once = normalize_fa(value)
    assert normalize_fa(once) == once
    assert compact_key(compact_key(value)) == compact_key(value)


def test_clean_fa_keeps_what_people_wrote_and_fixes_only_keyboard_variants() -> None:
    assert clean_fa("مسئول  فروش") == "مسئول فروش"
    assert clean_fa("بهینه‌سازی کوئری") == "بهینه‌سازی کوئری"
    assert clean_fa("مؤسسه‌ی رأی و اداره‌ٔ کل") == "مؤسسه‌ی رأی و اداره‌ٔ کل"
    assert clean_fa("دست‌کم ۴ سال تجربه") == "دست‌کم ۴ سال تجربه"
    assert clean_fa("اصلاً و حتماً") == "اصلاً و حتماً"
    assert clean_fa("مائده رئیسی") == "مائده رئیسی"
    assert clean_fa("كتاب علي") == "کتاب علی"
    assert clean_fa("مـــدیر") == "مدیر"
    assert clean_fa("می‌‌خواهم ‌ بروم") == "می‌خواهم بروم"
    assert clean_fa("‌سلام ‌") == "سلام"
    assert clean_fa("  Senior   Engineer ") == "Senior Engineer"


def test_search_still_folds_what_display_keeps() -> None:
    assert normalize_fa("مسئول ۴") == "مسیول 4"
    assert search_key(clean_fa("مسئول فروش")) == search_key("مسيول فروش")
    for value in ("مسئول فروش", "كتاب علي", "دست‌کم ۴ سال", "  a  b "):
        assert clean_fa(clean_fa(value)) == clean_fa(value)
