import pytest

from kadr_platform.errors import ProblemError
from kadr_platform.services import workspace as ws


def test_brand_tokens_stay_readable_in_light_and_dark() -> None:
    for color in (
        "#FACC15",
        "#0369A1",
        "#0F766E",
        "#6D28D9",
        "#22C55E",
        "#F472B6",
        "#FFFFFF",
        "#000000",
    ):
        tokens = ws.tokens(color)
        light, dark = tokens["light"], tokens["dark"]
        assert ws.contrast(ws._rgb(light["accent_strong"]), ws.WHITE) >= 4.5
        assert ws.contrast(ws._rgb(light["accent_fg"]), ws.LIGHT_SURFACE) >= 4.5
        assert ws.contrast(ws._rgb(dark["accent_fg"]), ws.DARK_SURFACE) >= 4.5
        assert ws.contrast(ws._rgb(dark["accent"]), ws.DARK_SURFACE) >= 3.0
        brand = ws._rgb(color)
        for surface in (ws.LIGHT_SURFACE, ws.LIGHT_SUNKEN, (0xF7, 0xF7, 0xF5)):
            chip = ws.tinted(brand, surface, ws.SOFT_LIGHT)
            assert ws.contrast(ws._rgb(light["accent_fg"]), chip) >= 4.5, (color, surface)
        for surface in (ws.DARK_SURFACE, ws.DARK_RAISED, (0x0B, 0x0D, 0x14)):
            chip = ws.tinted(brand, surface, ws.SOFT_DARK)
            assert ws.contrast(ws._rgb(dark["accent_fg"]), chip) >= 4.5, (color, surface)
        assert light["accent_soft"].startswith("rgb(")
        assert light["accent_soft"].endswith("/ 0.12)")
    assert ws.tokens("#0369A1")["light"]["accent_strong"] == "#0369A1"


def test_contrast_matches_wcag() -> None:
    assert round(ws.contrast(ws.WHITE, ws.BLACK), 1) == 21.0
    assert round(ws.contrast(ws._rgb("#777777"), ws.WHITE), 2) == 4.48


def test_preferences_are_validated_and_merged() -> None:
    current = dict(ws.DEFAULTS)
    merged = ws.clean({"calendar": "gregorian", "apply_brand": 1, "unknown": "x"}, current)
    assert merged["calendar"] == "gregorian"
    assert merged["apply_brand"] is True
    assert "unknown" not in merged
    with pytest.raises(ProblemError):
        ws.clean({"week_start": "friday"}, current)
    with pytest.raises(ProblemError):
        ws.tokens("blue")
