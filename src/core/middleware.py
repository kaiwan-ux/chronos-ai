import logging
import time
import uuid
from typing import Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.logging import correlation_id_ctx
from src.core.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_FLIGHT,
    HTTP_REQUESTS_TOTAL,
)

logger = logging.getLogger("chronos.middleware")


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """
    Middleware that captures or generates a unique correlation ID
    and binds it to the logging context for tracing.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        # Check if client passed Correlation ID, otherwise generate one
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())

        # Set the ContextVar
        token = correlation_id_ctx.set(correlation_id)

        try:
            response: Response = await call_next(request)
            # Propagate back to client in response header
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            # Clean context context-var token
            correlation_id_ctx.reset(token)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that logs detailed information about incoming HTTP requests
    and their response performance metrics.
    Also instruments Prometheus HTTP counters and latency histograms.
    """

    # Endpoints to skip from metrics (avoid Prometheus scrape endpoint from polluting data)
    _SKIP_PATHS = {"/metrics", "/health", "/version"}

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        start_time = time.perf_counter()
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        method = request.method

        # Log initiation of the request
        logger.info(
            f"HTTP Request: {method} {path}",
            extra={
                "method": method,
                "path": path,
                "client_ip": client_ip,
                "query_params": str(request.query_params),
            },
        )

        # Track in-flight requests
        HTTP_REQUESTS_IN_FLIGHT.inc()

        try:
            response: Response = await call_next(request)
            duration = time.perf_counter() - start_time

            # Log successful completion
            logger.info(
                f"HTTP Response: {method} {path} - Status {response.status_code} in {duration:.4f}s",
                extra={
                    "method": method,
                    "path": path,
                    "status_code": response.status_code,
                    "duration_seconds": duration,
                },
            )

            # Instrument Prometheus (skip noise paths)
            if path not in self._SKIP_PATHS:
                HTTP_REQUESTS_TOTAL.labels(
                    method=method,
                    endpoint=path,
                    status_code=str(response.status_code),
                ).inc()
                HTTP_REQUEST_DURATION_SECONDS.labels(
                    method=method,
                    endpoint=path,
                ).observe(duration)

            return response

        except Exception as err:
            duration = time.perf_counter() - start_time
            # Log crash
            logger.error(
                f"HTTP Request Crash: {method} {path} after {duration:.4f}s - Error: {str(err)}",
                extra={
                    "method": method,
                    "path": path,
                    "duration_seconds": duration,
                },
            )
            if path not in self._SKIP_PATHS:
                HTTP_REQUESTS_TOTAL.labels(
                    method=method,
                    endpoint=path,
                    status_code="500",
                ).inc()
            raise err
        finally:
            HTTP_REQUESTS_IN_FLIGHT.dec()
