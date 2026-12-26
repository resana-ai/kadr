from itertools import pairwise

import pytest

from kadr_api.domain.inclusive import FlagCategory, check, unresolved
from kadr_api.domain.messaging import TemplateError, check_sms_template, render, variables
from kadr_common.text import sms_parts


def test_sms_parts_for_gsm_and_persian() -> None:
    assert sms_parts("Hello").parts == 1
    assert sms_parts("a" * 160).parts == 1
    assert sms_parts("a" * 161).parts == 2
    assert sms_parts("{" * 80).characters == 160
    fa = sms_parts("سلام " * 14)
    assert fa.encoding == "ucs2"
    assert fa.characters == 70
    assert fa.parts == 1
    assert sms_parts("سلام " * 15).parts == 2
    assert sms_parts("").parts == 0


def test_render_strict_and_lenient() -> None:
    template = "سلام {{ candidate.first_name }}، {{job.title}}"
    assert variables(template) == ["candidate.first_name", "job.title"]
    out = render(template, {"candidate": {"first_name": "سارا"}, "job": {"title": "طراح"}})
    assert out == "سلام سارا، طراح"
    with pytest.raises(TemplateError):
        render(template, {"candidate": {}})
    assert render(template, {}, strict=False) == "سلام ، "


def test_offer_amount_never_in_sms() -> None:
    check_sms_template("پیشنهاد شغلی شما آماده است: {{portal_link}}")
    with pytest.raises(TemplateError):
        check_sms_template("حقوق: {{ offer.amount }}")


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("فقط آقا با روابط عمومی بالا", FlagCategory.GENDER),
        ("حداکثر ۳۰ سال سن", FlagCategory.AGE),
        ("ترجیحاً مجرد", FlagCategory.MARITAL),
        ("داشتن کارت پایان خدمت الزامی است", FlagCategory.MILITARY),
        ("خوش‌سیما و خوش‌برخورد", FlagCategory.APPEARANCE),
        ("بومی استان تهران", FlagCategory.ETHNICITY),
        ("متدین و متعهد", FlagCategory.RELIGION),
        ("سلامت کامل جسمانی", FlagCategory.HEALTH),
        ("Looking for young and energetic people", FlagCategory.AGE),
        ("Male candidates only", FlagCategory.GENDER),
    ],
)
def test_inclusive_flags(text: str, category: FlagCategory) -> None:
    flags = check(text)
    assert category in {f.category for f in flags}
    for flag in flags:
        assert text[flag.start : flag.end] == flag.text
        assert flag.suggestion


def test_experience_years_are_not_age() -> None:
    assert check("حداقل ۳ سال سابقه‌ی کار با پایتون") == []
    assert check("At least 3 years of experience with Python") == []


def test_flags_do_not_overlap_and_keep_original_spans() -> None:
    text = "فقط آقایان زیر ۳۰ سال، ترجيحاً مجرد"
    flags = check(text)
    for a, b in pairwise(flags):
        assert a.end <= b.start
    assert all(text[f.start : f.end] == f.text for f in flags)


def test_unresolved_respects_overrides() -> None:
    flags = [f.as_dict() for f in check("فقط آقا، حداکثر ۳۰ سال")]
    assert len(unresolved(flags, [])) == len(flags)
    override = {"category": flags[0]["category"], "text": flags[0]["text"], "reason": "legal"}
    assert len(unresolved(flags, [override])) == len(flags) - 1
