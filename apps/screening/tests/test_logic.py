from kadr_screening.logic import (
    MAX_LINE,
    REDACTED,
    band_for,
    minimize,
    numbered_lines,
    quota_left,
    resolve_lines,
    verify_quotes,
)


def test_minimize_removes_identity_and_protected_attributes() -> None:
    pages = [
        "سارا محمدی\nsara@example.com\n0912 345 6789\nمتولد ۱۳۷۲/۰۵/۱۲\nوضعیت تأهل: مجرد\nخانم\n"
        "۵ سال سابقه با Python در تهران\nhttps://linkedin.com/in/sara"
    ]
    out = minimize(pages, ["سارا محمدی", "تهران"])[0]
    for leaked in (
        "سارا محمدی",
        "sara@example.com",
        "0912 345 6789",
        "مجرد",
        "linkedin",
        "تهران",
        "خانم",
    ):
        assert leaked not in out
    assert "Python" in out
    assert REDACTED in out


def test_quotes_must_exist_in_the_text() -> None:
    pages = ["طراحی و پیاده‌سازی سرویس‌های تولیدی با Python\nکار با PostgreSQL"]
    result = {
        "criteria": [
            {
                "criterion_id": "a",
                "verdict": "met",
                "evidence": [{"quote": "سرویس‌های تولیدی با Python", "page": 1}],
            },
            {
                "criterion_id": "b",
                "verdict": "met",
                "evidence": [{"quote": "Kubernetes در مقیاس بزرگ", "page": 1}],
            },
            {
                "criterion_id": "c",
                "verdict": "partial",
                "evidence": [{"quote": "كار با PostgreSQL", "page": 1}],
            },
            {"criterion_id": "d", "verdict": "maybe", "evidence": []},
        ]
    }
    verified, dropped = verify_quotes(result, pages)
    by_id = {c["criterion_id"]: c for c in verified["criteria"]}
    assert by_id["a"]["verdict"] == "met"
    assert by_id["b"]["verdict"] == "unknown"
    assert by_id["b"]["evidence"] == []
    assert by_id["c"]["verdict"] == "partial"
    assert by_id["d"]["verdict"] == "unknown"
    assert dropped == 1


def _c(kind: str, verdict: str, weight: int = 2) -> dict[str, object]:
    return {"kind": kind, "verdict": verdict, "weight": weight}


def test_bands() -> None:
    long = 1000
    assert band_for([_c("must", "met"), _c("must", "met"), _c("nice", "partial")], long).band == "A"
    assert band_for([_c("must", "met"), _c("must", "not_met")], long).band == "B"
    mixed = [_c("must", "not_met"), _c("must", "partial"), _c("must", "met")]
    assert band_for(mixed, long).band == "B"
    weak = [_c("must", "not_met"), _c("must", "not_met"), _c("must", "partial")]
    assert band_for(weak, long).band == "C"
    assert band_for([_c("must", "unknown"), _c("must", "met")], long).band == "insufficient"
    assert band_for([_c("must", "met")], 50).band == "insufficient"
    assert band_for([], long).band == "insufficient"


def test_quota() -> None:
    assert quota_left({"ai_screenings_month": None}, {}) is None
    assert quota_left({"ai_screenings_month": 10}, {"ai_screening": 7}, reserved=2) == 1
    assert quota_left({"ai_screenings_month": 10}, {"ai_screening": 12}) == 0


def test_numbered_lines_skip_noise_and_keep_pages() -> None:
    lines = numbered_lines(
        ["سابقه‌ی کار\n- پنج سال برنامه‌نویسی Python\n\n•  \n" + REDACTED, "مهارت‌ها: SQL و Docker"]
    )
    assert [line["n"] for line in lines] == [1, 2, 3]
    assert lines[1] == {"n": 2, "page": 1, "text": "پنج سال برنامه‌نویسی Python"}
    assert lines[2]["page"] == 2


def test_long_lines_are_split_without_losing_text() -> None:
    sentence = "تجربه‌ی طراحی سرویس‌های پرداخت با صف پیام و پایگاه‌داده‌ی رابطه‌ای. "
    lines = numbered_lines([sentence * 8])
    assert all(len(line["text"]) <= MAX_LINE for line in lines)
    assert len(lines) > 1
    assert "".join(line["text"] for line in lines).replace(" ", "") in (sentence * 8).replace(
        " ", ""
    )


def test_resolve_lines_turns_numbers_into_verbatim_quotes() -> None:
    lines = numbered_lines(["پنج سال برنامه‌نویسی Python\nکار با PostgreSQL در تولید"])
    result = {
        "criteria": [
            {"criterion_id": "c1", "verdict": "met", "evidence_lines": [1, 1, 9, "x"]},
            {"criterion_id": "c2", "verdict": "partial", "evidence_lines": [2]},
        ]
    }
    resolved, dropped = resolve_lines(result, lines)
    assert dropped == 2
    first, second = resolved["criteria"]
    assert first["evidence"] == [{"quote": "پنج سال برنامه‌نویسی Python", "page": 1}]
    assert "evidence_lines" not in first
    assert second["evidence"][0]["quote"] == "کار با PostgreSQL در تولید"
    verified, unverified = verify_quotes(
        resolved, ["پنج سال برنامه‌نویسی Python\nکار با PostgreSQL در تولید"]
    )
    assert unverified == 0
    assert len(verified["criteria"][0]["evidence"]) == 1


def test_soft_wrapped_lines_are_joined_before_numbering() -> None:
    page = (
        "Experience\n6 years building Python services with FastAPI and PostgreSQL on a payments\n"
        "platform\n- Led the migration\n- Reviewed code for a team of\neight\nسابقه‌ی کار\nپنج سال"
    )
    texts = [line["text"] for line in numbered_lines([page])]
    assert texts == [
        "Experience",
        "6 years building Python services with FastAPI and PostgreSQL on a payments platform",
        "Led the migration",
        "Reviewed code for a team of eight",
        "سابقه‌ی کار",
        "پنج سال",
    ]
    verified, dropped = verify_quotes(
        {"criteria": [{"verdict": "met", "evidence": [{"quote": texts[1], "page": 1}]}]}, [page]
    )
    assert dropped == 0
    assert verified["criteria"][0]["verdict"] == "met"
