import json
from pathlib import Path

import pytest

from kadr_platform.companion import adapters, service

BUNDLED = Path(__file__).resolve().parents[3] / "overlay" / "src" / "shared" / "adapters.json"


def test_the_extension_ships_the_same_adapters_core_serves() -> None:
    assert json.loads(BUNDLED.read_text(encoding="utf-8")) == adapters.config()


@pytest.mark.parametrize(
    ("host", "provider"),
    [
        ("jobinja.ir", "jobinja"),
        ("www.jobinja.ir", "jobinja"),
        ("panel.jobinja.ir", "jobinja"),
        ("employer.jobvision.ir", "jobvision"),
        ("quera.org", "quera"),
        ("www.linkedin.com", "linkedin"),
        ("x.com", "x"),
        ("twitter.com", "x"),
        ("x.com.example.org", None),
        ("web.telegram.org", "telegram"),
        ("notjobinja.ir", None),
        ("jobinja.ir.evil.example", None),
        ("example.com", None),
    ],
)
def test_a_host_belongs_to_a_site_only_by_its_own_domain(host: str, provider: str | None) -> None:
    assert adapters.provider_for(host) == provider


def test_every_field_and_choice_has_persian_and_english_names() -> None:
    def persian(text: str) -> bool:
        return any("؀" <= ch <= "ۿ" for ch in text)

    for name, phrases in adapters.FIELDS.items():
        assert any(persian(p) for p in phrases), name
        assert any(not persian(p) for p in phrases), name
    for field, options in adapters.CHOICES.items():
        for value, phrases in options.items():
            assert any(persian(p) for p in phrases), (field, value)
            assert any(not persian(p) for p in phrases), (field, value)


def test_pairing_codes_read_in_groups_of_three() -> None:
    assert service.show_code("123456789") == "123-456-789"


def test_only_allow_listed_tools_reach_the_browser() -> None:
    assert "send_offer" not in service.TOOLS["kadr"]
    assert all(tools for tools in service.TOOLS.values())
