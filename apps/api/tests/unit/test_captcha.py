import re

from kadr_api.services import captcha
from kadr_common.text import to_ascii_digits


def _answer(question: str) -> str:
    a, b = (int(n) for n in re.findall(r"\d+", to_ascii_digits(question)))
    return str(a + b)


def test_proof_of_work_solutions_verify_once() -> None:
    challenge = captcha.issue()
    solution = f"{challenge.token}:{captcha.solve(challenge.token, challenge.difficulty)}"
    used: set[str] = set()
    assert captcha.verify(solution, used=used)
    assert not captcha.verify(solution, used=used)
    assert not captcha.verify(f"{challenge.token}:not-a-counter")


def test_text_challenges_accept_persian_digits_and_reject_wrong_answers() -> None:
    persian = captcha.issue_text("fa")
    assert "چند است" in persian.question
    answer = _answer(persian.question)
    fa_answer = answer.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    assert captcha.verify(f"{persian.token}: {fa_answer} ")
    assert not captcha.verify(f"{persian.token}:{int(answer) + 1}")
    english = captcha.issue_text("en")
    assert english.question.startswith("What is")
    used: set[str] = set()
    assert captcha.verify(f"{english.token}:{_answer(english.question)}", used=used)
    assert not captcha.verify(f"{english.token}:{_answer(english.question)}", used=used)


def test_tampered_tokens_fail() -> None:
    challenge = captcha.issue_text("en")
    raw, _, sig = challenge.token.partition(".")
    forged = f"{raw}.{'0' * len(sig)}"
    assert not captcha.verify(f"{forged}:{_answer(challenge.question)}")
    assert not captcha.verify(None)
    assert not captcha.verify("no-colon")
