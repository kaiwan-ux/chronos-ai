import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("chronos.exceptions")


class ApplicationException(Exception):
    """
    Base exception class for all custom domain and application exceptions.
    Ensures consistent structure and status mapping.
    """

    def __init__(
        self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class EntityNotFoundException(ApplicationException):
    def __init__(self, message: str = "Requested resource was not found") -> None:
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


class EntityAlreadyExistsException(ApplicationException):
    def __init__(self, message: str = "Resource already exists") -> None:
        super().__init__(message, status_code=status.HTTP_409_CONFLICT)


class AuthenticationException(ApplicationException):
    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED)


class AuthorizationException(ApplicationException):
    def __init__(self, message: str = "Permission denied") -> None:
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN)


def register_exception_handlers(app: FastAPI) -> None:
    """
    Attaches global handlers to translate runtime exceptions into formatted,
    standardized client JSON responses.
    """

    @app.exception_handler(ApplicationException)
    async def application_exception_handler(
        request: Request, exc: ApplicationException
    ) -> JSONResponse:
        logger.warning(
            f"Application exception handled: {exc.message}",
            extra={"path": request.url.path, "status_code": exc.status_code},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.__class__.__name__,
                    "message": exc.message,
                    "success": False,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: list[dict[str, Any]] = []
        for err in exc.errors():
            # Simplify error locations for client consumption
            field = " -> ".join(str(loc) for loc in err.get("loc", []))
            details.append(
                {
                    "field": field,
                    "message": err.get("msg"),
                    "type": err.get("type"),
                }
            )

        logger.warning(
            f"Validation exception at {request.url.path}: {details}",
            extra={"path": request.url.path, "validation_errors": details},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "ValidationError",
                    "message": "Input validation failed",
                    "details": details,
                    "success": False,
                }
            },
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            f"Unhandled system error at {request.url.path}: {str(exc)}",
            extra={"path": request.url.path},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "InternalServerError",
                    "message": "An unexpected error occurred. Please contact systems administrator.",
                    "success": False,
                }
            },
        )
