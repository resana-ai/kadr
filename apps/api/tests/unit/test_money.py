import pytest
from pydantic import TypeAdapter, ValidationError

from kadr_api.domain import money
from kadr_api.settings import Settings


def refused(low: int | None, high: int | None, kind: str = "month") -> str:
    with pytest.raises(money.ImplausiblePayError) as caught:
        money.ensure_range(low, high, kind, money.LIMITS)
    return str(caught.value)


def test_an_amount_that_lost_its_millions_is_refused_with_what_to_send() -> None:
    assert refused(25, 35).startswith(
        "25 toman a month is not possible; for 25 million toman send 25000000."
    )
    assert "send 25000000" in refused(25_000, None)
    assert "for 90 thousand toman send 90000" in refused(90, None, "hour")


def test_rials_sent_as_toman_are_refused() -> None:
    said = refused(250_000_000, 350_000_000)
    assert "it is 25 million toman: send 25000000" in said
    assert "a person" in said


def test_the_lowest_amount_may_not_be_more_than_the_highest() -> None:
    assert "35 million toman" in refused(35_000_000, 25_000_000)


@pytest.mark.parametrize(
    ("low", "high"),
    [(25_000_000, 35_000_000), (25_000_000, None), (None, 35_000_000), (None, None)],
)
def test_real_amounts_pass_with_one_side_missing(low: int | None, high: int | None) -> None:
    money.ensure_range(low, high, "month", money.LIMITS)
    assert money.range_warning(low, high, "month", money.LIMITS) is None


@pytest.mark.parametrize("given", ["۲۵۰۰۰۰۰۰", "٢٥٠٠٠٠٠٠", "۲۵٬۰۰۰٬۰۰۰", "25,000,000", 25_000_000])
def test_digits_of_every_kind_are_read(given: object) -> None:
    assert TypeAdapter(money.Toman).validate_python(given) == 25_000_000


def test_words_are_not_guessed() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(money.Toman).validate_python("۲۵ میلیون")


@pytest.mark.parametrize(
    ("low", "high", "fa", "en"),
    [
        (25_000_000, 35_000_000, "۲۵ تا ۳۵ میلیون تومان در ماه", "25 to 35 million toman a month"),
        (900_000, 1_200_000, "۹۰۰ هزار تا ۱٫۲ میلیون تومان در ماه", "900 thousand to 1.2 million"),
        (25_000_000, None, "از ۲۵ میلیون تومان در ماه", "from 25 million toman a month"),
        (None, 35_000_000, "تا ۳۵ میلیون تومان در ماه", "up to 35 million toman a month"),
        (25_000_000, 25_000_000, "۲۵ میلیون تومان در ماه", "25 million toman a month"),
        (25_123_456, 25_123_456, "۲۵٬۱۲۳٬۴۵۶ تومان در ماه", "25,123,456 toman a month"),
    ],
)
def test_amounts_in_words(low: int | None, high: int | None, fa: str, en: str) -> None:
    said = money.in_words(low, high, "month")
    assert said["fa"] == fa
    assert said["en"].startswith(en)


def test_limits_are_a_setting() -> None:
    settings = Settings(pay_limits_toman={"month": (1_000_000, 900_000_000)})
    assert settings.pay_limits_toman["month"] == (1_000_000, 900_000_000)
    assert settings.pay_limits_toman["hour"] == money.LIMITS["hour"]
    for wrong in ({"month": (5, 1)}, {"week": (1, 5)}):
        with pytest.raises(ValidationError):
            Settings(pay_limits_toman=wrong)
