from kadr_publisher.handler import channel_text


def test_channel_text_appends_tracking_link_once() -> None:
    posting = {
        "variant_text": "استخدام برنامه‌نویس پایتون",
        "tracking_url": "https://kadr.resana.ai/a/AB12CD",
        "job": {"title": "برنامه‌نویس پایتون", "city": "تهران", "careers_url": None},
    }
    text = channel_text(posting)
    assert text.endswith("https://kadr.resana.ai/a/AB12CD")
    posting["variant_text"] = text
    assert channel_text(posting).count("https://kadr.resana.ai/a/AB12CD") == 1


def test_channel_text_falls_back_to_title_and_city() -> None:
    text = channel_text(
        {
            "variant_text": None,
            "tracking_url": None,
            "job": {"title": "طراح", "city": "شیراز", "careers_url": "https://x/c/a/jobs/b"},
        }
    )
    assert "طراح" in text
    assert "شیراز" in text
    assert text.endswith("https://x/c/a/jobs/b")
