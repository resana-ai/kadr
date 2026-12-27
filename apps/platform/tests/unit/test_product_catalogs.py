from kadr_platform.services import automations, insights
from kadr_platform.web import routes_copilot, routes_insights


def test_every_product_counted_in_insights_has_a_name_in_both_languages() -> None:
    for product in insights.PRODUCTS:
        en, fa = routes_insights.PRODUCT_NAMES[product]
        assert en
        assert fa
        assert routes_copilot.PRODUCT_NAMES[product] == (en, fa)


def test_every_metric_event_belongs_to_a_counted_product() -> None:
    for spec in insights.METRICS.values():
        for event in spec["events"]:
            assert event.split(".", 1)[0] in insights.PRODUCTS, event
            assert insights.EVENT_TYPE.match(event), event


def test_the_new_products_events_are_metrics_and_triggers() -> None:
    events = {event for spec in insights.METRICS.values() for event in spec["events"]}
    assert {
        "tavan.attempt.completed",
        "sohbat.session.completed",
        "tik.report.ready",
        "vaght.booking.created",
    } <= events
    for trigger in (
        "tavan.attempt.scored",
        "sohbat.report.ready",
        "tik.report.ready",
        "vaght.booking.created",
        "vaght.booking.no_show",
        "shafaf.review.published",
    ):
        labels = automations.TRIGGERS[trigger]
        assert labels["en"]
        assert labels["fa"]
        assert automations.TRIGGER.match(trigger)
