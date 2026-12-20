import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kadr_platform import audit, outbox
from kadr_platform.errors import invalid
from kadr_platform.models import Org, User
from kadr_platform.runtime import Runtime

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
DEFAULTS: dict[str, Any] = {
    "apply_brand": False,
    "locale": "fa",
    "calendar": "jalali",
    "week_start": "saturday",
    "digits": "persian",
    "density": "comfortable",
}
CHOICES: dict[str, tuple[str, ...]] = {
    "locale": ("fa", "en"),
    "calendar": ("jalali", "gregorian"),
    "week_start": ("saturday", "sunday", "monday"),
    "digits": ("persian", "latin"),
    "density": ("comfortable", "compact"),
}
PRESETS = ("#0369A1", "#0F766E", "#15803D", "#B45309", "#B91C1C", "#BE185D", "#6D28D9", "#334155")
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
LIGHT_SURFACE = (255, 255, 255)
DARK_SURFACE = (0x12, 0x15, 0x1F)
LIGHT_SUNKEN = (0xEE, 0xEC, 0xE8)
DARK_RAISED = (0x18, 0x1C, 0x28)
SOFT_LIGHT = 0.12
SOFT_DARK = 0.16

Rgb = tuple[int, int, int]


def preferences(org: Org) -> dict[str, Any]:
    stored = (org.settings or {}).get("workspace")
    merged = dict(DEFAULTS)
    if isinstance(stored, dict):
        merged.update({k: v for k, v in stored.items() if k in DEFAULTS})
    return merged


def _rgb(value: str) -> Rgb:
    return (int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16))


def _hex(rgb: Rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb: Rgb) -> float:
    r, g, b = (_channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: Rgb, b: Rgb) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _mix(rgb: Rgb, target: Rgb, amount: float) -> Rgb:
    r, g, b = (round(c + (t - c) * amount) for c, t in zip(rgb, target, strict=True))
    return (r, g, b)


def shade(rgb: Rgb, *, against: Rgb, minimum: float, toward: Rgb) -> Rgb:
    step = 0.0
    candidate = rgb
    while contrast(candidate, against) < minimum and step < 1:
        step = min(step + 0.04, 1.0)
        candidate = _mix(rgb, toward, step)
    return candidate


def tinted(rgb: Rgb, surface: Rgb, alpha: float) -> Rgb:
    return _mix(surface, rgb, alpha)


def tokens(color: str) -> dict[str, dict[str, str]]:
    if not HEX.match(color):
        raise invalid("use a hex color like #0369A1", field="brand_color")
    rgb = _rgb(color)
    r, g, b = rgb
    strong = shade(rgb, against=WHITE, minimum=4.5, toward=BLACK)
    light_chip = tinted(rgb, LIGHT_SUNKEN, SOFT_LIGHT)
    dark_chip = tinted(rgb, DARK_RAISED, SOFT_DARK)
    return {
        "light": {
            "accent": _hex(shade(rgb, against=LIGHT_SURFACE, minimum=3.0, toward=BLACK)),
            "accent_strong": _hex(strong),
            "accent_fg": _hex(shade(rgb, against=light_chip, minimum=4.6, toward=BLACK)),
            "accent_soft": f"rgb({r} {g} {b} / {SOFT_LIGHT})",
            "on_accent": "#FFFFFF",
        },
        "dark": {
            "accent": _hex(shade(rgb, against=DARK_SURFACE, minimum=3.0, toward=WHITE)),
            "accent_strong": _hex(strong),
            "accent_fg": _hex(shade(rgb, against=dark_chip, minimum=4.6, toward=WHITE)),
            "accent_soft": f"rgb({r} {g} {b} / {SOFT_DARK})",
            "on_accent": "#FFFFFF",
        },
    }


def clean(values: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    out = dict(current)
    for key, value in values.items():
        if key not in DEFAULTS or value is None:
            continue
        if key == "apply_brand":
            out[key] = bool(value)
            continue
        if str(value) not in CHOICES[key]:
            raise invalid(f"{key} is one of {', '.join(CHOICES[key])}", field=key)
        out[key] = str(value)
    return out


async def save(
    session: AsyncSession, org: Org, actor: User, values: dict[str, Any]
) -> dict[str, Any]:
    brand = values.get("brand_color")
    if brand is not None:
        brand = str(brand).strip().upper() or None
        if brand is not None and not HEX.match(brand):
            raise invalid("use a hex color like #0369A1", field="brand_color")
    prefs = clean(values, preferences(org))
    if prefs["apply_brand"] and not (brand or org.brand_color):
        raise invalid("choose a brand color first", field="brand_color")
    if "brand_color" in values:
        org.brand_color = brand
    org.settings = {**(org.settings or {}), "workspace": prefs}
    await outbox.emit(
        session,
        "core.company.updated",
        key=org.id,
        org_id=org.id,
        data={"org_id": org.id, "fields": ["workspace"]},
    )
    await audit.record(
        session,
        org_id=org.id,
        product="platform",
        actor={"type": "user", "id": actor.id},
        action="org.workspace_updated",
        subject=org.id,
        meta={k: prefs[k] for k in sorted(prefs)} | {"brand_color": org.brand_color},
    )
    return prefs


def appearance(rt: Runtime, org: Org) -> dict[str, Any]:
    prefs = preferences(org)
    color = org.brand_color if org.brand_color and HEX.match(org.brand_color) else None
    base = rt.settings.public_url.rstrip("/")
    return {
        "org_id": org.id,
        "name": org.name,
        "name_en": org.name_en or org.name,
        "logo_url": f"{base}/files/{org.logo_file_id}/logo" if org.logo_file_id else None,
        "brand_color": color,
        "apply_brand": bool(prefs["apply_brand"] and color),
        "tokens": tokens(color) if prefs["apply_brand"] and color else None,
        "preferences": {
            k: prefs[k] for k in ("locale", "calendar", "week_start", "digits", "density")
        },
    }
