"""Centralized application exceptions and FastAPI error handlers."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError


logger = logging.getLogger("onioncare.exceptions")


class AppException(Exception):
    """Base application exception rendered into the standard JSON error envelope."""

    def __init__(
        self,
        message: str,
        error_code: str = "APP_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class BadRequestError(AppException):
    """400 Bad Request."""

    def __init__(
        self,
        message: str = "Bad request",
        error_code: str = "BAD_REQUEST",
        details: Any = None,
    ) -> None:
        super().__init__(message, error_code, status.HTTP_400_BAD_REQUEST, details)


class UnauthorizedError(AppException):
    """401 Unauthorized."""

    def __init__(
        self,
        message: str = "Authentication required",
        error_code: str = "UNAUTHORIZED",
        details: Any = None,
    ) -> None:
        super().__init__(message, error_code, status.HTTP_401_UNAUTHORIZED, details)


class ForbiddenError(AppException):
    """403 Forbidden."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action",
        error_code: str = "FORBIDDEN",
        details: Any = None,
    ) -> None:
        super().__init__(message, error_code, status.HTTP_403_FORBIDDEN, details)


class NotFoundError(AppException):
    """404 Not Found."""

    def __init__(
        self,
        message: str = "Resource not found",
        error_code: str = "NOT_FOUND",
        details: Any = None,
    ) -> None:
        super().__init__(message, error_code, status.HTTP_404_NOT_FOUND, details)


class ConflictError(AppException):
    """409 Conflict."""

    def __init__(
        self,
        message: str = "Resource already exists",
        error_code: str = "CONFLICT",
        details: Any = None,
    ) -> None:
        super().__init__(message, error_code, status.HTTP_409_CONFLICT, details)


class ServiceUnavailableError(AppException):
    """503 Service Unavailable."""

    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        error_code: str = "SERVICE_UNAVAILABLE",
        details: Any = None,
    ) -> None:
        super().__init__(
            message,
            error_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            details,
        )


def build_error_response(
    status_code: int,
    message: str,
    error_code: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Create a standardized JSON error response matching the OnionCare AI contract."""
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "message": message,
            "error_code": error_code,
            "details": details,
        },
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized exception handlers to the FastAPI application."""

    @app.exception_handler(AppException)
    async def app_exception_handler(
        request: Request,
        exc: AppException,
    ) -> JSONResponse:
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else None
        )
        return build_error_response(
            status_code=exc.status_code,
            message=exc.message,
            error_code=exc.error_code,
            details=exc.details,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        formatted_errors = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            formatted_errors.append(
                {
                    "field": loc or "request",
                    "message": err.get("msg", "Invalid value"),
                }
            )
        return build_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            message="Validation failed",
            error_code="VALIDATION_ERROR",
            details=formatted_errors,
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        request: Request,
        exc: HTTPException,
    ) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            429: "TOO_MANY_REQUESTS",
        }
        error_code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return build_error_response(
            status_code=exc.status_code,
            message=message,
            error_code=error_code,
            details=None,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        logger.error("Database operation failed: %s", exc.__class__.__name__)
        return build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            message="A database error occurred while processing your request",
            error_code="DATABASE_ERROR",
            details=None,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc.__class__.__name__)
        return build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            message="Something went wrong",
            error_code="INTERNAL_SERVER_ERROR",
            details=None,
        )
