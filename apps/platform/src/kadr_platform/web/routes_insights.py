from datetime import date
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter
from fastapi.responses import Response

from kadr_platform.errors import ProblemError
from kadr_platform.services import insights, orgs
from kadr_platform.web.core import Visit, redirect, render

router = APIRouter(include_in_schema=False)

WIDTH = 120
HEIGHT = 32
PRODUCT_NAMES = {
    "kadr": ("Kadr", "کادر"),
    "fori": ("Fori", "فوری"),
    "pazira": ("Pazira", "پذیرا"),
    "moaref": ("Moaref", "معرف"),
    "tavan": ("Tavan", "توان"),
    "sohbat": ("Sohbat", "صحبت"),
    "tik": ("Tik", "تیک"),
    "vaght": ("Vaght", "وقت"),
    "shafaf": ("Shafaf", "شفاف"),
}


def sparkline(series: list[int]) -> dict[str, str]:
    if not series:
        return {"line": "", "area": ""}
    top = max(series) or 1
    step = WIDTH / max(len(series) - 1, 1)
    points = [
        (round(i * step, 1), round(HEIGHT - 2 - (v / top) * (HEIGHT - 6), 1))
        for i, v in enumerate(series)
    ]
    line = " ".join(f"{x},{y}" for x, y in points)
    area = f"0,{HEIGHT} {line} {WIDTH},{HEIGHT}"
    return {"line": line, "area": area}


@router.get("/insights", response_model=None)
async def page(v: Visit, org: str = "", days: int = 30) -> Response:
    if v.user is None:
        return redirect(v, f"/signin?{urlencode({'next': '/insights'})}")
    mine = await orgs.my_orgs(v.session, v.me.id)
    if not mine:
        return render(v, "insights.html", org=None, orgs=[], report=None)
    ids = [str(o["id"]) for o in mine]
    org_id = org if org in ids else ids[0]
    current = next(o for o in mine if str(o["id"]) == org_id)
    if days not in insights.RANGES:
        days = 30
    try:
        report = await insights.summary(v.session, org_id=org_id, days=days, locale=v.t.locale)
    except ProblemError:
        report = await insights.summary(v.session, org_id=org_id, days=30, locale=v.t.locale)
    lines = {key: sparkline(m["series"]) for key, m in report["metrics"].items()}
    lines["copilot"] = sparkline(report["copilot_series"])
    fa = v.t.locale == "fa"
    products = [
        {"id": pid, "name": PRODUCT_NAMES[pid][1 if fa else 0], **counts}
        for pid, counts in report["products"].items()
        if any(counts.values())
    ]
    context: dict[str, Any] = {
        "org": current,
        "orgs": mine,
        "report": report,
        "lines": lines,
        "products": products,
        "ranges": insights.RANGES,
        "span_from": date.fromisoformat(report["from"]),
        "span_to": date.fromisoformat(report["to"]),
        "width": WIDTH,
        "height": HEIGHT,
    }
    return render(v, "insights.html", **context)
