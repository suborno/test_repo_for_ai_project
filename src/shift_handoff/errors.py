from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def _normalize_detail(item: Mapping[str, Any] | Any) -> dict[str, str]:
    if isinstance(item, Mapping):
        return {
            "field": str(item.get("field", "")),
            "reason": str(item.get("reason", "")),
        }
    return {
        "field": str(getattr(item, "field", "")),
        "reason": str(getattr(item, "reason", "")),
    }


class DomainValidationError(ValueError):
    def __init__(
        self,
        details: Sequence[Mapping[str, Any] | Any],
        message: str = "Invalid request parameters",
    ) -> None:
        self.details: list[dict[str, str]] = [_normalize_detail(d) for d in details]
        self.message: str = message
        super().__init__(message)


class StorageError(RuntimeError):
    def __init__(self, message: str = "Storage backend is currently unavailable") -> None:
        self.message: str = message
        super().__init__(message)


def _format_loc(loc: Sequence[Any]) -> str:
    parts = [str(p) for p in loc]
    if len(parts) > 1 and parts[0] in {"body", "query", "path", "header"}:
        parts = parts[1:]
    return ".".join(parts) if parts else "request"


def _error_json(
    status_code: int,
    error: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": error,
            "message": message,
            "details": details if details is not None else [],
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        raw_errors = exc.errors()
        is_invalid_json = any(err.get("type") == "json_invalid" for err in raw_errors)
        details = [
            {
                "field": _format_loc(err.get("loc", ())),
                "reason": str(err.get("msg", "Invalid value")),
            }
            for err in raw_errors
        ]
        if is_invalid_json:
            return _error_json(
                status_code=400,
                error="invalid_json",
                message="Malformed JSON request body",
                details=details,
            )
        return _error_json(
            status_code=400,
            error="validation_error",
            message="Request validation failed",
            details=details,
        )

    @app.exception_handler(DomainValidationError)
    async def handle_domain_validation_error(
        _request: Request, exc: DomainValidationError
    ) -> JSONResponse:
        return _error_json(
            status_code=400,
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(StorageError)
    async def handle_storage_error(_request: Request, exc: StorageError) -> JSONResponse:
        return _error_json(
            status_code=503,
            error="storage_unavailable",
            message=exc.message,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            return _error_json(
                status_code=404,
                error="not_found",
                message="Resource not found",
            )
        if exc.status_code == 405:
            return _error_json(
                status_code=405,
                error="method_not_allowed",
                message="Method not allowed",
            )
        return _error_json(
            status_code=exc.status_code,
            error="http_error",
            message=str(exc.detail),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(_request: Request, _exc: Exception) -> JSONResponse:
        return _error_json(
            status_code=500,
            error="internal_error",
            message="An unexpected internal error occurred",
        )
