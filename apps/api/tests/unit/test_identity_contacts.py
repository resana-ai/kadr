import pytest

from kadr_api.services.candidates import _both_channels_differ


@pytest.mark.parametrize(
    ("emails", "phones", "conflict"),
    [
        (["b@example.test"], ["+989125550002"], True),
        (["b@example.test"], [], False),
        ([], ["+989125550002"], False),
        (["b@example.test", "a@example.test"], ["+989125550002"], False),
        (["b@example.test"], ["+989125550002", "+989125550001"], False),
    ],
)
def test_both_channels_need_positive_evidence_of_different_contacts(
    emails: list[str], phones: list[str], conflict: bool
) -> None:
    first = {"email": {"a@example.test"}, "phone": {"+989125550001"}}
    second = {"email": set(emails), "phone": set(phones)}
    assert _both_channels_differ(first, second) is conflict
    assert _both_channels_differ(second, first) is conflict
    assert not _both_channels_differ(first, {})


@pytest.mark.parametrize(
    ("first", "second", "close"),
    [
        ("al@example.org", "ali@example.org", True),
        ("a@example.org", "a@example.or", True),
        ("a@example.org", "a@example.org", True),
        ("a@example.org", "o@example.org", True),
        ("+989119020190", "+989119020109", True),
        ("+989119020190", "+989119020223", False),
        ("a@example.org", "an@example.net", False),
        ("reader@example.org", "resder@example.net", False),
    ],
)
def test_do_not_treat_small_ocr_differences_as_distinct_people(
    first: str, second: str, close: bool
) -> None:
    from kadr_api.services.candidates import _possible_misread

    assert _possible_misread(first, second) is close
    assert _possible_misread(second, first) is close
