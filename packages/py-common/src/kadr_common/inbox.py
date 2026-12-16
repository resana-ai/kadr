import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SCHEMA = re.compile(r"^[a-z_]+$")


async def claim(session: AsyncSession, schema: str, consumer: str, event_id: str) -> bool:
    if not _SCHEMA.match(schema):
        raise ValueError("invalid schema name")
    result = await session.execute(
        text(
            f"INSERT INTO {schema}.processed_events (consumer, event_id, processed_at) "
            "VALUES (:consumer, :event_id, now()) ON CONFLICT DO NOTHING"
        ),
        {"consumer": consumer, "event_id": event_id},
    )
    return bool(getattr(result, "rowcount", 0) == 1)


PROCESSED_EVENTS_DDL = """
CREATE TABLE IF NOT EXISTS {schema}.processed_events (
    consumer text NOT NULL,
    event_id text NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer, event_id)
)
"""
