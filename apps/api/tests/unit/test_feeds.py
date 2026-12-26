from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree

import pytest

from kadr_api.domain import feeds
from kadr_api.domain.feeds import FeedJob
from kadr_api.services.feeds import parse_name, validate_settings

BUILT = datetime(2026, 11, 13, 9, 30, tzinfo=UTC)
DESCRIPTION = """## About the role
We build the payments platform for R&D teams. Experience > 3 years, **Python** and *FastAPI*.

## What you will do
- Design services with [FastAPI](https://fastapi.tiangolo.com)
- Keep `asyncio` code honest
1. Review each other's work"""


def job(**changes: object) -> FeedJob:
    base: dict[str, object] = {
        "id": "job_01HZXK3PAYMENTS",
        "title": "Backend Developer",
        "description": DESCRIPTION,
        "locale": "en",
        "url": "https://careers.example/c/diginow/jobs/backend-developer",
        "apply_url": "https://careers.example/a/Ab3xK9",
        "direct_url": "https://careers.example/c/diginow/jobs/backend-developer?t=Ab3xK9",
        "tracking_code": "Ab3xK9",
        "company": "DigiNow",
        "published_at": BUILT - timedelta(days=2),
        "city": "Tehran",
        "employment_type": "full_time",
        "remote_type": "hybrid",
        "department": "Engineering",
        "seniority": "Senior",
        "skills": ("python", "fastapi", "postgresql"),
        "salary_min": 600_000_000,
        "salary_max": 900_000_000,
        "expires_at": BUILT + timedelta(days=58),
    }
    return FeedJob(**{**base, **changes})


def text(root: ElementTree.Element, path: str) -> str | None:
    node = root.find(path)
    return None if node is None else node.text


def test_markdown_becomes_the_small_html_set_boards_accept() -> None:
    html = feeds.description_html(DESCRIPTION)
    assert html.startswith("<p><strong>About the role</strong></p>")
    assert "R&amp;D teams. Experience &gt; 3 years" in html
    assert "<strong>Python</strong> and <em>FastAPI</em>" in html
    assert (
        "<ul><li>Design services with FastAPI (https://fastapi.tiangolo.com)</li>"
        "<li>Keep asyncio code honest</li><li>Review each other's work</li></ul>"
    ) in html
    assert "<a" not in html
    assert "#" not in html


def test_linkedin_text_keeps_raw_ampersands_and_never_opens_a_tag() -> None:
    html = feeds.description_html("Work on R&D <script>alert(1)</script>", entities=False)
    assert html == "<p>Work on R&D ＜script＞alert(1)＜/script＞</p>"


def test_plain_text_drops_the_markdown_marks() -> None:
    plain = feeds.plain_text(DESCRIPTION)
    assert plain.startswith("About the role\nWe build the payments platform")
    assert "• Keep asyncio code honest" in plain
    assert "**" not in plain


def test_cdata_survives_its_own_terminator_and_control_characters() -> None:
    wrapped = feeds.cdata("a]]>b\x00\x0bc")
    assert wrapped == "<![CDATA[a]]]]><![CDATA[>bc]]>"
    assert ElementTree.fromstring(f"<x>{wrapped}</x>").text == "a]]>bc"


def test_generic_feed_is_valid_xml_with_the_tracked_link() -> None:
    persian = job(
        id="job_FA",
        title="توسعه‌دهنده‌ی بک‌اند",
        description="ما یک توسعه‌دهنده می‌خواهیم.\n- پایتون",
        locale="fa",
        remote_type="remote",
        salary_min=None,
        salary_max=None,
        department=None,
        seniority=None,
    )
    xml = feeds.generic_xml(
        publisher="DigiNow",
        publisher_url="https://careers.example/c/diginow",
        built_at=BUILT,
        jobs=[job(), persian],
    )
    root = ElementTree.fromstring(xml)
    assert root.tag == "source"
    assert text(root, "publisher") == "DigiNow"
    assert text(root, "lastBuildDate") == "Fri, 13 Nov 2026 09:30:00 GMT"
    first, second = root.findall("job")
    assert text(first, "referencenumber") == "job_01HZXK3PAYMENTS"
    assert text(first, "url") == "https://careers.example/a/Ab3xK9"
    assert text(first, "date") == "Wed, 11 Nov 2026 09:30:00 GMT"
    assert text(first, "city") == "Tehran"
    assert text(first, "country") == "IR"
    assert text(first, "jobtype") == "fulltime"
    assert text(first, "remotetype") == "Hybrid remote"
    assert text(first, "category") == "Engineering"
    assert text(first, "salary") == "600,000,000–900,000,000 IRR per month"
    assert "<li>Keep asyncio code honest</li>" in (text(first, "description") or "")
    assert text(second, "title") == "توسعه‌دهنده‌ی بک‌اند"
    assert text(second, "remotetype") == "Fully remote"
    assert second.find("salary") is None
    assert second.find("category") is None


def test_linkedin_feed_follows_the_basic_jobs_schema() -> None:
    xml = feeds.linkedin_xml(
        publisher="DigiNow",
        publisher_url="https://careers.example/c/diginow",
        built_at=BUILT,
        jobs=[job(skills=tuple(f"skill-{n}" for n in range(14)))],
        company_id="4242",
        poster_email="talent@diginow.example",
    )
    root = ElementTree.fromstring(xml)
    assert text(root, "publisherUrl") == "https://careers.example/c/diginow"
    assert text(root, "expectedJobCount") == "1"
    item = root.find("job")
    assert item is not None
    assert text(item, "partnerJobId") == "job_01HZXK3PAYMENTS"
    assert text(item, "applyUrl") == (
        "https://careers.example/c/diginow/jobs/backend-developer?t=Ab3xK9"
    )
    assert text(item, "companyId") == "4242"
    assert text(item, "location") == "Tehran, Iran"
    assert text(item, "country") == "IR"
    assert text(item, "experienceLevel") == "MID_SENIOR_LEVEL"
    assert text(item, "jobtype") == "FULL_TIME"
    assert text(item, "workplaceTypes") == "Hybrid"
    assert text(item, "listDate") == "11/11/2026"
    assert text(item, "expirationDate") == "01/10/2027"
    assert text(item, "posterEmail") == "talent@diginow.example"
    assert len(item.findall("skills/skill")) == 10
    assert item.find("salaries") is None
    assert "R&D teams" in (text(item, "description") or "")


def test_linkedin_feed_states_salary_only_in_a_currency_linkedin_lists() -> None:
    xml = feeds.linkedin_xml(
        publisher="DigiNow",
        publisher_url="https://careers.example",
        built_at=BUILT,
        jobs=[job(salary_currency="USD", salary_min=4000, salary_max=6000)],
        company_id=None,
        poster_email=None,
    )
    item = ElementTree.fromstring(xml).find("job")
    assert item is not None
    assert text(item, "salaries/salary/lowEnd/amount") == "4000"
    assert text(item, "salaries/salary/highEnd/amount") == "6000"
    assert text(item, "salaries/salary/highEnd/currencyCode") == "USD"
    assert text(item, "salaries/salary/period") == "MONTHLY"
    assert text(item, "salaries/salary/type") == "BASE_SALARY"
    assert item.find("companyId") is None
    assert item.find("posterEmail") is None


@pytest.mark.parametrize(
    ("changes", "problems"),
    [
        ({}, []),
        ({"description": "Too short."}, ["description_too_short"]),
        ({"id": "j" * 41}, ["id_too_long"]),
        ({"city": None, "remote_type": "onsite"}, ["city_missing"]),
        ({"city": None, "remote_type": "remote"}, []),
    ],
)
def test_linkedin_rules_are_checked_before_a_job_is_listed(
    changes: dict[str, object], problems: list[str]
) -> None:
    assert feeds.linkedin_problems(job(**changes)) == problems


def test_json_feed_carries_both_links_and_the_tracking_code() -> None:
    data = feeds.json_feed(
        board="jobinja",
        company="DigiNow",
        site_url="https://careers.example/c/diginow",
        built_at=BUILT,
        jobs=[job()],
    )
    assert data["version"] == "resana.jobs.v1"
    assert data["generated_at"] == "2026-11-13T09:30:00+00:00"
    item = data["jobs"][0]
    assert item["apply_url"].endswith("/a/Ab3xK9")
    assert item["url"].endswith("/jobs/backend-developer")
    assert item["tracking_code"] == "Ab3xK9"
    assert item["salary"] == {
        "min": 600_000_000,
        "max": 900_000_000,
        "currency": "IRR",
        "period": "monthly",
    }
    assert item["skills"] == ["python", "fastapi", "postgresql"]
    assert item["description_text"].startswith("About the role")


def test_rss_lists_each_job_once_with_a_stable_guid() -> None:
    xml = feeds.rss(
        title="DigiNow — open roles",
        link="https://careers.example/c/diginow",
        self_url="https://careers.example/feeds/diginow/jobs.rss",
        description="Open roles at DigiNow",
        language="en",
        built_at=BUILT,
        jobs=[job(apply_url="https://careers.example/c/diginow/jobs/backend-developer")],
    )
    root = ElementTree.fromstring(xml)
    assert root.tag == "rss"
    assert root.attrib["version"] == "2.0"
    item = root.find("channel/item")
    assert item is not None
    assert text(item, "title") == "Backend Developer — Tehran, Iran"
    assert text(item, "guid") == "job_01HZXK3PAYMENTS"
    assert text(item, "link") == "https://careers.example/c/diginow/jobs/backend-developer"
    assert text(item, "category") == "Engineering"


@pytest.mark.parametrize(
    ("name", "parsed"),
    [
        ("jobinja.xml", ("jobinja", "xml")),
        ("quera.json", ("quera", "json")),
        ("e-estekhdam.xml", ("e-estekhdam", "xml")),
        ("linkedin.xml", ("linkedin", "xml")),
        ("jobs.rss", ("jobs", "rss")),
    ],
)
def test_feed_names_resolve_to_a_board_and_a_format(name: str, parsed: tuple[str, str]) -> None:
    assert parse_name(name) == parsed


@pytest.mark.parametrize("name", ["jobinja", "jobinja.rss", "jobs.xml", "unknown.xml", ".xml", ""])
def test_unknown_feed_names_are_not_found(name: str) -> None:
    from kadr_api.errors import ProblemError

    with pytest.raises(ProblemError) as caught:
        parse_name(name)
    assert caught.value.status == 404


def test_feed_settings_merge_and_normalise() -> None:
    stored = {"linkedin_company_id": "4242", "poster_email": None}
    merged = validate_settings(stored, {"poster_email": " Talent@DigiNow.example "})
    assert merged == {"linkedin_company_id": "4242", "poster_email": "talent@diginow.example"}
    assert validate_settings(stored, {"linkedin_company_id": ""}) == {
        "linkedin_company_id": None,
        "poster_email": None,
    }


@pytest.mark.parametrize(
    "patch",
    [
        {"linkedin_company_id": "diginow"},
        {"poster_email": "not-an-email"},
        {"poster_email": "a b@c.example"},
        {"unknown": 1},
        "nope",
    ],
)
def test_feed_settings_reject_what_a_board_would_reject(patch: object) -> None:
    with pytest.raises(ValueError, match=r"job_feeds|linkedin_company_id|poster_email"):
        validate_settings({}, patch)
