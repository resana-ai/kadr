import html
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any
from xml.sax.saxutils import escape, quoteattr

FEED_VERSION = "resana.jobs.v1"
LINKEDIN_MIN_DESCRIPTION = 100
LINKEDIN_MAX_ID = 40
LINKEDIN_MAX_SKILLS = 10
LINKEDIN_CURRENCIES = frozenset(
    {"USD", "EUR", "GBP", "CAD", "AUD", "AED", "TRY", "INR", "CHF", "SEK", "JPY", "SGD"}
)
LINKEDIN_JOBTYPE = {
    "full_time": "FULL_TIME",
    "part_time": "PART_TIME",
    "contract": "CONTRACT",
    "internship": "INTERNSHIP",
}
LINKEDIN_WORKPLACE = {"onsite": "On-site", "hybrid": "Hybrid", "remote": "Remote"}
LINKEDIN_LEVEL = {
    "intern": "INTERNSHIP",
    "internship": "INTERNSHIP",
    "entry": "ENTRY_LEVEL",
    "junior": "ENTRY_LEVEL",
    "associate": "ASSOCIATE",
    "mid": "ASSOCIATE",
    "mid_level": "ASSOCIATE",
    "senior": "MID_SENIOR_LEVEL",
    "lead": "MID_SENIOR_LEVEL",
    "staff": "MID_SENIOR_LEVEL",
    "principal": "MID_SENIOR_LEVEL",
    "manager": "MID_SENIOR_LEVEL",
    "director": "DIRECTOR",
    "executive": "EXECUTIVE",
}
LINKEDIN_PERIOD = {"monthly": "MONTHLY", "hourly": "HOURLY", "project": "ONCE"}
GENERIC_JOBTYPE = {
    "full_time": "fulltime",
    "part_time": "parttime",
    "contract": "contract",
    "internship": "internship",
}
GENERIC_REMOTE = {"remote": "Fully remote", "hybrid": "Hybrid remote"}
PERIOD_WORDS = {"monthly": "per month", "hourly": "per hour", "project": "per project"}
COUNTRY_NAMES = {"IR": "Iran"}

_INVALID_XML = re.compile("[^\t\n\r -퟿-�\U00010000-\U0010ffff]")
_HEADING = re.compile(r"#{1,6}\s+(.*)")
_BULLET = re.compile(r"(?:[-*•–]|\d{1,2}[.)])\s+(.*)")
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])")
_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


@dataclass(frozen=True, slots=True)
class FeedJob:
    id: str
    title: str
    description: str
    locale: str
    url: str
    apply_url: str
    direct_url: str
    tracking_code: str
    company: str
    published_at: datetime
    city: str | None = None
    country: str = "IR"
    remote_type: str = "onsite"
    employment_type: str = "full_time"
    department: str | None = None
    seniority: str | None = None
    skills: tuple[str, ...] = ()
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str = "IRR"
    salary_period: str = "monthly"
    expires_at: datetime | None = None
    updated_at: datetime | None = None


def clean(text: str) -> str:
    return _INVALID_XML.sub("", text)


def cdata(value: Any) -> str:
    return "<![CDATA[" + clean(str(value)).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def _node(name: str, value: Any) -> str:
    return f"<{name}>{cdata(value)}</{name}>"


def _strong(match: re.Match[str]) -> str:
    return f"<strong>{match.group(1) or match.group(2)}</strong>"


def _unmarked(match: re.Match[str]) -> str:
    return match.group(1) or match.group(2)


def _inline(text: str, entities: bool) -> str:
    out = html.escape(text, quote=False) if entities else text.replace("<", "＜").replace(">", "＞")
    out = _LINK.sub(r"\1 (\2)", out)
    out = _CODE.sub(r"\1", out)
    out = _BOLD.sub(_strong, out)
    return _ITALIC.sub(r"<em>\1</em>", out)


def description_html(text: str, *, entities: bool = True) -> str:
    blocks: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []

    def close_paragraph() -> None:
        if paragraph:
            blocks.append(f"<p>{'<br>'.join(paragraph)}</p>")
            paragraph.clear()

    def close_items() -> None:
        if items:
            blocks.append(f"<ul>{''.join(items)}</ul>")
            items.clear()

    for raw in clean(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        heading = _HEADING.fullmatch(line)
        bullet = _BULLET.fullmatch(line)
        if not line:
            close_paragraph()
            close_items()
        elif heading:
            close_paragraph()
            close_items()
            title = _inline(heading.group(1).strip("# "), entities)
            blocks.append(f"<p><strong>{title}</strong></p>")
        elif bullet:
            close_paragraph()
            items.append(f"<li>{_inline(bullet.group(1), entities)}</li>")
        else:
            close_items()
            paragraph.append(_inline(line, entities))
    close_paragraph()
    close_items()
    return "".join(blocks)


def plain_text(text: str) -> str:
    lines: list[str] = []
    for raw in clean(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        heading = _HEADING.fullmatch(line)
        bullet = _BULLET.fullmatch(line)
        if heading:
            line = heading.group(1).strip("# ")
        elif bullet:
            line = f"• {bullet.group(1)}"
        line = _LINK.sub(r"\1 (\2)", line)
        line = _CODE.sub(r"\1", line)
        line = _BOLD.sub(_unmarked, line)
        lines.append(_ITALIC.sub(r"\1", line))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def rfc822(moment: datetime) -> str:
    aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return format_datetime(aware.astimezone(UTC), usegmt=True)


def us_date(moment: datetime) -> str:
    return moment.strftime("%m/%d/%Y")


def salary_text(job: FeedJob) -> str | None:
    low, high = job.salary_min, job.salary_max
    if not (low or high):
        return None
    amount = f"{low:,}–{high:,}" if low and high and low != high else f"{low or high:,}"
    return f"{amount} {job.salary_currency} {PERIOD_WORDS.get(job.salary_period, '')}".strip()


def location_text(job: FeedJob) -> str:
    country = COUNTRY_NAMES.get(job.country, job.country)
    return f"{job.city}, {country}" if job.city else country


def generic_xml(
    *, publisher: str, publisher_url: str, built_at: datetime, jobs: Sequence[FeedJob]
) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<source>",
        _node("publisher", publisher),
        _node("publisherurl", publisher_url),
        f"<lastBuildDate>{rfc822(built_at)}</lastBuildDate>",
    ]
    for job in jobs:
        fields: list[tuple[str, Any]] = [
            ("title", job.title),
            ("date", rfc822(job.published_at)),
            ("referencenumber", job.id),
            ("requisitionid", job.id),
            ("url", job.apply_url),
            ("company", job.company),
            ("sourcename", job.company),
            ("city", job.city or ""),
            ("state", ""),
            ("country", job.country),
            ("postalcode", ""),
            ("description", description_html(job.description)),
        ]
        salary = salary_text(job)
        if salary:
            fields.append(("salary", salary))
        if job.employment_type in GENERIC_JOBTYPE:
            fields.append(("jobtype", GENERIC_JOBTYPE[job.employment_type]))
        if job.department:
            fields.append(("category", job.department))
        if job.seniority:
            fields.append(("experience", job.seniority))
        if job.expires_at:
            fields.append(("expirationdate", rfc822(job.expires_at)))
        if job.remote_type in GENERIC_REMOTE:
            fields.append(("remotetype", GENERIC_REMOTE[job.remote_type]))
        out.append("<job>" + "".join(_node(name, value) for name, value in fields) + "</job>")
    out.append("</source>")
    return "\n".join(out) + "\n"


def linkedin_problems(job: FeedJob) -> list[str]:
    problems: list[str] = []
    if len(plain_text(job.description)) < LINKEDIN_MIN_DESCRIPTION:
        problems.append("description_too_short")
    if len(job.id) > LINKEDIN_MAX_ID:
        problems.append("id_too_long")
    if job.remote_type != "remote" and not job.city:
        problems.append("city_missing")
    return problems


def _linkedin_salary(job: FeedJob) -> str:
    if job.salary_currency not in LINKEDIN_CURRENCIES or not (job.salary_min or job.salary_max):
        return ""
    low = job.salary_min or job.salary_max
    high = job.salary_max or job.salary_min
    ends = "".join(
        f"<{name}>{_node('amount', amount)}{_node('currencyCode', job.salary_currency)}</{name}>"
        for name, amount in (("highEnd", high), ("lowEnd", low))
    )
    period = _node("period", LINKEDIN_PERIOD.get(job.salary_period, "MONTHLY"))
    return f"<salaries><salary>{ends}{period}{_node('type', 'BASE_SALARY')}</salary></salaries>"


def linkedin_xml(
    *,
    publisher: str,
    publisher_url: str,
    built_at: datetime,
    jobs: Sequence[FeedJob],
    company_id: str | None,
    poster_email: str | None,
) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<source>",
        f"<lastBuildDate>{rfc822(built_at)}</lastBuildDate>",
        f"<publisherUrl>{escape(clean(publisher_url))}</publisherUrl>",
        f"<publisher>{escape(clean(publisher))}</publisher>",
        _node("expectedJobCount", len(jobs)),
    ]
    for job in jobs:
        parts = [
            _node("partnerJobId", job.id),
            _node("company", job.company),
            _node("title", job.title),
            _node("description", description_html(job.description, entities=False)),
            _node("applyUrl", job.direct_url),
        ]
        if company_id:
            parts.append(_node("companyId", company_id))
        parts.append(_node("location", location_text(job)))
        if job.city:
            parts.append(_node("city", job.city))
        parts.append(_node("country", job.country))
        level = LINKEDIN_LEVEL.get((job.seniority or "").strip().lower().replace(" ", "_"))
        if level:
            parts.append(_node("experienceLevel", level))
        if job.employment_type in LINKEDIN_JOBTYPE:
            parts.append(_node("jobtype", LINKEDIN_JOBTYPE[job.employment_type]))
        if job.skills:
            skills = "".join(_node("skill", s) for s in job.skills[:LINKEDIN_MAX_SKILLS])
            parts.append(f"<skills>{skills}</skills>")
        parts.append(_linkedin_salary(job))
        parts.append(_node("workplaceTypes", LINKEDIN_WORKPLACE.get(job.remote_type, "On-site")))
        parts.append(_node("listDate", us_date(job.published_at)))
        if job.expires_at:
            parts.append(_node("expirationDate", us_date(job.expires_at)))
        if poster_email:
            parts.append(_node("posterEmail", poster_email))
        out.append("<job>" + "".join(parts) + "</job>")
    out.append("</source>")
    return "\n".join(out) + "\n"


def json_feed(
    *, board: str, company: str, site_url: str, built_at: datetime, jobs: Sequence[FeedJob]
) -> dict[str, Any]:
    return {
        "version": FEED_VERSION,
        "board": board,
        "generated_at": built_at.astimezone(UTC).isoformat(),
        "company": {"name": company, "url": site_url},
        "jobs": [
            {
                "id": job.id,
                "title": job.title,
                "locale": job.locale,
                "description_html": description_html(job.description),
                "description_text": plain_text(job.description),
                "url": job.url,
                "apply_url": job.apply_url,
                "tracking_code": job.tracking_code,
                "city": job.city,
                "country": job.country,
                "remote_type": job.remote_type,
                "employment_type": job.employment_type,
                "department": job.department,
                "seniority": job.seniority,
                "skills": list(job.skills),
                "salary": {
                    "min": job.salary_min,
                    "max": job.salary_max,
                    "currency": job.salary_currency,
                    "period": job.salary_period,
                }
                if job.salary_min or job.salary_max
                else None,
                "published_at": job.published_at.astimezone(UTC).isoformat(),
                "expires_at": job.expires_at.astimezone(UTC).isoformat()
                if job.expires_at
                else None,
            }
            for job in jobs
        ],
    }


def rss(
    *,
    title: str,
    link: str,
    self_url: str,
    description: str,
    language: str,
    built_at: datetime,
    jobs: Sequence[FeedJob],
) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "<channel>",
        f"<title>{escape(clean(title))}</title>",
        f"<link>{escape(clean(link))}</link>",
        f"<description>{escape(clean(description))}</description>",
        f"<language>{escape(language)}</language>",
        f"<lastBuildDate>{rfc822(built_at)}</lastBuildDate>",
        f'<atom:link href={quoteattr(clean(self_url))} rel="self" type="application/rss+xml"/>',
    ]
    for job in jobs:
        place = location_text(job) if job.remote_type != "remote" else "Remote"
        item = [
            f"<title>{escape(clean(f'{job.title} — {place}'))}</title>",
            f"<link>{escape(clean(job.apply_url))}</link>",
            f'<guid isPermaLink="false">{escape(clean(job.id))}</guid>',
            f"<pubDate>{rfc822(job.published_at)}</pubDate>",
        ]
        if job.department:
            item.append(f"<category>{escape(clean(job.department))}</category>")
        item.append(_node("description", description_html(job.description)))
        out.append("<item>" + "".join(item) + "</item>")
    out.extend(["</channel>", "</rss>"])
    return "\n".join(out) + "\n"
