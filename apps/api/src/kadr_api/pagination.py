import base64
import json
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Select, and_, or_
from sqlalchemy.orm import InstrumentedAttribute

from kadr_api.errors import ProblemError


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def encode_cursor(created_at: datetime, row_id: str) -> str:
    raw = json.dumps([created_at.isoformat(), row_id]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        created_at, row_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(created_at), str(row_id)
    except (ValueError, TypeError) as exc:
        raise ProblemError(400, "validation-error", "invalid cursor") from exc


def keyset[*R](
    stmt: Select[*R],
    created: InstrumentedAttribute[datetime],
    ident: InstrumentedAttribute[str],
    cursor: str | None,
    limit: int,
    *,
    descending: bool = True,
) -> Select[*R]:
    if cursor:
        at, row_id = decode_cursor(cursor)
        if descending:
            stmt = stmt.where(or_(created < at, and_(created == at, ident < row_id)))
        else:
            stmt = stmt.where(or_(created > at, and_(created == at, ident > row_id)))
    order = (created.desc(), ident.desc()) if descending else (created.asc(), ident.asc())
    return stmt.order_by(*order).limit(limit + 1)


def page_of[T](
    rows: list[T], limit: int, key: tuple[str, str] = ("created_at", "id")
) -> tuple[list[T], str | None]:
    if len(rows) <= limit:
        return rows, None
    rows = rows[:limit]
    last = rows[-1]
    return rows, encode_cursor(getattr(last, key[0]), getattr(last, key[1]))
