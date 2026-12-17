from typing import Annotated, Any

from pydantic import Field

RowsFrom = Annotated[
    int,
    Field(ge=1, description="First row to show; the answer says how many there are"),
]


class Rows:
    def __init__(self, first: int | None, most: int, asked: int = 0) -> None:
        self.first = first or 1
        self.most = most
        self.asked = asked
        self.seen: dict[str, str] = {}
        self.next = 0

    def cut(self, name: str, rows: list[Any], most: int = 0) -> list[Any]:
        most = most or self.most
        total = len(rows)
        if total <= most and "." in name:
            return rows
        capped = bool(self.asked and total == self.asked)
        if total <= most and self.first == 1 and not capped:
            return rows
        part = rows[self.first - 1 : self.first - 1 + most]
        self.record(name, part, total, most)
        return part

    def record(self, name: str, part: list[Any], total: int, most: int = 0) -> None:
        capped = bool(self.asked and total == self.asked)
        if total <= (most or self.most) and self.first == 1 and not capped:
            return
        last = self.first - 1 + len(part)
        of = f"{total} or more" if capped else str(total)
        self.seen[name] = f"{self.first} to {last} of {of}" if part else f"none of {of}"
        if last < total and part:
            self.next = min(self.next or last + 1, last + 1)

    def told(self) -> dict[str, Any]:
        said: dict[str, Any] = {"rows_shown": self.seen} if self.seen else {}
        if self.next:
            said["more"] = f"Call again with rows_from={self.next} for the next rows."
        return said
