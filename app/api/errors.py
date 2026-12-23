"""Error responses. Every error carries a `code` the browser translates.

    raise ApiError(404, "not_found", "Task not found")

`detail` is English and meant for developers; users only ever see the translation
of `code` from frontend/locales/*.json.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.headers = headers
        self.payload = {"detail": detail, "code": code, **extra}


def not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


def conflict(current: Any) -> ApiError:
    """GitHub has a newer version. The browser shows `current` and asks the user."""
    return ApiError(409, "conflict", "Changed in GitHub meanwhile", current=current)


def already_decided(current: Any) -> ApiError:
    """Another administrator was faster. The browser shows `current`, the fresh proposal."""
    return ApiError(409, "already_decided", "Decided by someone else meanwhile", current=current)


def github_failed(message: str) -> ApiError:
    """GitHub refused the write, so nothing was stored locally either."""
    return ApiError(502, "github_error", "GitHub rejected the change", github_message=message)


def too_many_requests(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        "rate_limited",
        "Too many requests",
        headers={"Retry-After": str(retry_after_seconds)},
        retry_after=retry_after_seconds,
    )


def not_implemented(method: str) -> ApiError:
    return ApiError(501, "not_implemented", f"{method} is not implemented yet")


async def _handle(_: Request, error: ApiError) -> JSONResponse:
    return JSONResponse(jsonable_encoder(error.payload), error.status, error.headers)


def install_error_handler(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle)
