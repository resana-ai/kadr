from datetime import datetime
from typing import Annotated, Any

from fastapi import Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.errors import problem_response

Limit = Annotated[int, Query(ge=1, le=100)]
IfMatch = Annotated[str | None, Header(alias="If-Match")]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]
DateFrom = Annotated[datetime | None, Query(alias="from")]
DateTo = Annotated[datetime | None, Query(alias="to")]


def etag(response: Response, version: int) -> None:
    response.headers["ETag"] = f'"{version}"'


def maybe_problem(request: Request, result: dict[str, Any]) -> JSONResponse | None:
    problem = result.get("problem")
    if not problem:
        return None
    extra = {k: v for k, v in problem.items() if k not in ("status", "slug", "detail")}
    return problem_response(
        request, int(problem["status"]), str(problem["slug"]), problem.get("detail"), **extra
    )


def page(items: list[Any], next_cursor: str | None = None) -> dict[str, Any]:
    return {"items": items, "next_cursor": next_cursor}


def offset_page(
    items: list[Any], offset: int, limit: int, total: int | None = None
) -> dict[str, Any]:
    more = len(items) > limit
    page = {"items": items[:limit], "next_cursor": str(offset + limit) if more else None}
    return page if total is None else page | {"total": total}


async def total_of(session: AsyncSession, stmt: Select[Any]) -> int:
    rows = stmt.order_by(None).subquery()
    return int(await session.scalar(select(func.count()).select_from(rows)) or 0)


def parse_offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(int(cursor), 0)
    except ValueError:
        return 0
