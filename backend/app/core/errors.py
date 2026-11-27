"""Consistent JSON error envelope: ``{"detail": str, "code": str}``."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("finpilot.errors")

CODE_BY_STATUS = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    428: "confirmation_required",
    429: "rate_limited",
    500: "internal_error",
    502: "upstream_error",
    503: "service_unavailable",
}


class AppError(Exception):
    """Business-rule error raised by services and routes."""

    def __init__(self, message: str, status_code: int = 400, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code or CODE_BY_STATUS.get(status_code, "error")


def _payload(detail: str, code: str | None) -> dict[str, Any]:
    return {"detail": detail, "code": code or "error"}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content=_payload(exc.message, exc.code)
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Yêu cầu không hợp lệ."
        return JSONResponse(
            status_code=exc.status_code,
            content=_payload(detail, CODE_BY_STATUS.get(exc.status_code)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = first.get("msg", "Dữ liệu không hợp lệ.")
        detail = f"{location}: {message}" if location else message
        return JSONResponse(
            status_code=422,
            content={
                "detail": detail,
                "code": "validation_error",
                "errors": [
                    {
                        "field": ".".join(
                            str(part) for part in err.get("loc", []) if part != "body"
                        ),
                        "message": err.get("msg", ""),
                    }
                    for err in exc.errors()[:10]
                ],
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=_payload("Máy chủ gặp lỗi. Vui lòng thử lại sau.", "internal_error"),
        )
