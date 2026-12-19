from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class ProblemError(Exception):
    def __init__(self, status: int, code: str, detail: str | None = None, **extra: Any) -> None:
        super().__init__(detail or code)
        self.status = status
        self.code = code
        self.detail = detail or code.replace("_", " ")
        self.extra = extra

    def body(self) -> dict[str, Any]:
        return {
            "type": f"https://docs.resana.ai/problems/{self.code}",
            "title": self.code.replace("_", " ").capitalize(),
            "status": self.status,
            "detail": self.detail,
            "code": f"CORE_{self.code.upper()}",
            **self.extra,
        }


def not_found(what: str) -> ProblemError:
    return ProblemError(404, "not_found", f"{what} not found")


def forbidden(detail: str = "you are not allowed to do this") -> ProblemError:
    return ProblemError(403, "forbidden", detail)


def conflict(detail: str, **extra: Any) -> ProblemError:
    return ProblemError(409, "conflict", detail, **extra)


def invalid(detail: str, **extra: Any) -> ProblemError:
    return ProblemError(422, "validation_error", detail, **extra)


async def problem_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ProblemError):
        raise exc
    headers = {"Retry-After": str(exc.extra["retry_after"])} if "retry_after" in exc.extra else None
    return JSONResponse(
        exc.body(), status_code=exc.status, media_type="application/problem+json", headers=headers
    )
