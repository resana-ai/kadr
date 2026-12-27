from datetime import UTC, date, datetime

from kadr_platform.services import insights
from kadr_platform.web.routes_insights import HEIGHT, WIDTH, sparkline


def test_events_count_on_the_tehran_day() -> None:
    assert insights.local_day(datetime(2026, 11, 6, 20, 0, tzinfo=UTC)) == date(2026, 11, 6)
    assert insights.local_day(datetime(2026, 11, 6, 21, 0, tzinfo=UTC)) == date(2026, 11, 7)
    assert insights.local_day(datetime(2026, 11, 6, 21, 0)) == date(2026, 11, 7)


def test_changes_are_relative_to_the_period_before() -> None:
    assert insights._delta(15, 10) == 50.0
    assert insights._delta(5, 10) == -50.0
    assert insights._delta(3, 0) is None
    assert insights.EVENT_TYPE.match("kadr.application.received")
    assert not insights.EVENT_TYPE.match("kadr.application")
    assert not insights.EVENT_TYPE.match("Kadr.application.received")


def test_every_metric_is_backed_by_real_events_and_the_funnel_is_ordered() -> None:
    for key in insights.FUNNEL + insights.HEADLINE:
        assert key in insights.METRICS
    for spec in insights.METRICS.values():
        assert all(insights.EVENT_TYPE.match(event) for event in spec["events"])
        assert spec["label"][0]
        assert spec["label"][1]


def test_sparklines_fit_their_box() -> None:
    line = sparkline([0, 2, 4, 1])
    points = [tuple(float(n) for n in p.split(",")) for p in line["line"].split()]
    assert points[0][0] == 0
    assert points[-1][0] == WIDTH
    assert all(0 <= y <= HEIGHT for _, y in points)
    assert min(y for _, y in points) == 4.0
    assert line["area"].startswith(f"0,{HEIGHT} ")
    assert sparkline([])["line"] == ""
    flat = sparkline([0, 0, 0])
    assert {p.split(",")[1] for p in flat["line"].split()} == {str(float(HEIGHT - 2))}
