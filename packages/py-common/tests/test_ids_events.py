import pytest

from kadr_common.bus import InMemoryBus
from kadr_common.events import CloudEvent, PersonalDataInEventError, internal_command, public_event
from kadr_common.ids import is_id, new_id, short_code


def test_ids_are_prefixed_sortable_and_unique() -> None:
    ids = [new_id("job") for _ in range(200)]
    assert all(is_id(i, "job") for i in ids)
    assert len(set(ids)) == 200
    assert ids == sorted(ids)
    with pytest.raises(ValueError, match="unknown id prefix"):
        new_id("nope")
    assert not is_id("job_123")
    assert len(short_code()) == 6


def test_public_event_shape_and_routing() -> None:
    topic, key, event = public_event(
        "kadr.application.stage_changed",
        source="//kadr.resana.ai/kadr-api",
        tenant_id="org_1",
        data={
            "application_id": "app_1",
            "job_id": "job_1",
            "from_stage": "stg_1",
            "to_stage": "stg_2",
            "stage_category": "interview",
            "core_status": "interviewing",
            "status": "active",
            "actor": {"type": "user", "id": "usr_1"},
        },
    )
    assert topic == "kadr.application"
    assert key == "app_1"
    assert event.specversion == "1.0"
    assert CloudEvent.from_bytes(event.to_bytes()).data == event.data


def test_personal_data_is_refused_in_events() -> None:
    with pytest.raises(PersonalDataInEventError):
        public_event(
            "kadr.application.received",
            source="s",
            tenant_id="org_1",
            data={"application_id": "app_1", "candidate": {"email": "x@y.z"}},
        )
    with pytest.raises(ValueError, match="unknown public event"):
        public_event("kadr.nope", source="s", tenant_id="t", data={})


@pytest.mark.anyio
async def test_in_memory_bus_delivers() -> None:
    bus = InMemoryBus()
    seen: list[str] = []

    async def handler(topic: str, event: CloudEvent) -> None:
        seen.append(f"{topic}:{event.data['command']}")

    bus.subscribe(["kadr-int.publication.commands"], handler)
    topic, key, event = internal_command(
        "publication_commands",
        source="s",
        tenant_id="org_1",
        key="job_1",
        data={"command": "publish", "job_id": "job_1"},
    )
    await bus.publish(topic, key, event.to_bytes())
    assert await bus.drain() == 1
    assert seen == ["kadr-int.publication.commands:publish"]
    assert [e.id for e in bus.events(topic)] == [event.id]
    assert await bus.drain() == 0
