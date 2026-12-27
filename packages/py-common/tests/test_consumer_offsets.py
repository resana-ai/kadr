from types import SimpleNamespace
from unittest.mock import AsyncMock, call, patch

import pytest
from aiokafka.structs import TopicPartition

from kadr_common.bus import Consumer
from kadr_common.events import CloudEvent

pytestmark = pytest.mark.anyio


def record(offset: int, subject: str) -> SimpleNamespace:
    event = CloudEvent(source="//vaght.test", type="vaght.booking.created", subject=subject)
    return SimpleNamespace(offset=offset, key=subject.encode(), value=event.to_bytes())


async def test_failed_second_partition_cannot_be_acknowledged_by_the_first() -> None:
    first, second, third = (TopicPartition("vaght.booking", i) for i in range(3))
    client = AsyncMock()
    client.getmany.side_effect = [
        {
            first: [record(20, "a"), record(23, "b")],
            second: [record(8, "c"), record(9, "failed")],
            third: [record(31, "unseen")],
        }
    ]
    dlq = AsyncMock()
    dlq.publish.side_effect = OSError("dead letter unavailable")
    handled: list[str | None] = []

    async def handler(_topic: str, event: CloudEvent) -> None:
        if event.subject == "failed":
            raise RuntimeError("handler unavailable")
        handled.append(event.subject)

    with patch("kadr_common.bus.AIOKafkaConsumer", return_value=client):
        worker = Consumer(
            bootstrap="unused",
            group_id="test",
            topics=[first.topic],
            handler=handler,
            dlq=dlq,
            max_attempts=1,
        )
        with pytest.raises(OSError, match="dead letter unavailable"):
            await worker.run()

    assert handled == ["a", "b", "c"]
    client.commit.assert_awaited_once_with({first: 24})
    client.stop.assert_awaited_once()


async def test_empty_polls_and_empty_partitions_never_advance_offsets() -> None:
    empty = TopicPartition("vaght.booking", 0)
    first = TopicPartition("vaght.booking", 1)
    last = TopicPartition("sohbat.interview", 0)
    client = AsyncMock()
    client.getmany.side_effect = [
        {},
        {empty: []},
        {first: [record(0, "start")], empty: [], last: [record(76, "done")]},
    ]

    async def handler(_topic: str, event: CloudEvent) -> None:
        if event.subject == "done":
            worker.stop()

    with patch("kadr_common.bus.AIOKafkaConsumer", return_value=client):
        worker = Consumer(
            bootstrap="unused", group_id="test", topics=[first.topic, last.topic], handler=handler
        )
        await worker.run()

    assert client.commit.await_args_list == [call({first: 1}), call({last: 77})]
    client.stop.assert_awaited_once()
