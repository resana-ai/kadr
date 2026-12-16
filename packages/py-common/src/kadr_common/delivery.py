import json
from typing import Literal

import httpx
from aiokafka.errors import (
    BrokerResponseError,
    InvalidTopicError,
    KafkaError,
    MessageSizeTooLargeError,
    RecordTooLargeError,
    TopicAuthorizationFailedError,
    UnknownTopicOrPartitionError,
)

from kadr_common.internal import InternalApiError
from kadr_common.platform import PlatformError, PlatformUnavailableError

type Verdict = Literal["refused", "record", "topic", "scope", "away"]
FINAL = frozenset({400, 403, 404, 410, 413, 422})
BUSY = frozenset({401, 408, 425, 429, 502, 503, 504})


_told: set[str] = set()


def first_time(event_id: str) -> bool:
    if event_id in _told:
        return False
    if len(_told) > 10_000:
        _told.clear()
    _told.add(event_id)
    return True


def kafka_says(exc: Exception) -> Verdict:
    if isinstance(exc, MessageSizeTooLargeError | RecordTooLargeError):
        return "refused"
    if isinstance(
        exc, UnknownTopicOrPartitionError | InvalidTopicError | TopicAuthorizationFailedError
    ):
        return "topic"
    if isinstance(exc, BrokerResponseError) and not exc.retriable:
        return "record"
    return "away" if isinstance(exc, KafkaError | OSError) else "record"


def core_says(exc: Exception) -> Verdict:
    if isinstance(exc, PlatformUnavailableError):
        answer = exc.__cause__
        answered = isinstance(answer, PlatformError) and answer.status not in BUSY
        return "record" if answered else "away"
    if isinstance(exc, OSError | httpx.TransportError):
        return "away"
    if getattr(exc, "connection_invalidated", False):
        return "away"
    if isinstance(exc, InternalApiError):
        return "away" if exc.status in BUSY else "record"
    if not isinstance(exc, PlatformError):
        return "record"
    if exc.status in BUSY:
        return "away"
    if "insufficient_scope" in str(exc.body.get("code", "")).lower():
        return "scope"
    return "refused" if exc.status in FINAL else "record"


def about_deletion(said: str) -> bool:
    return any(word in said for word in ("delet", "eras", "purge", "dsr"))


def kind_of(payload: bytes) -> str:
    try:
        event = json.loads(payload)
        said = f"{event.get('type')} {(event.get('data') or {}).get('action')}"
    except ValueError, AttributeError:
        return "entry"
    return "deletion" if about_deletion(said) else "entry"
