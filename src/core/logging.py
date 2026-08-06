import json
import logging
import sys
import time
from contextvars import ContextVar
from typing import Any

# Context variable to hold correlation ID throughout the request lifecycle
correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="")


class StructuredJSONFormatter(logging.Formatter):
    """
    Custom formatter to output logs in structured JSON format.
    Includes correlation ID and filters out standard Python logging attributes.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Standard keys to exclude from custom 'extra' dictionary
        self.standard_keys = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
        }

    def format(self, record: logging.LogRecord) -> str:
        # Create standard JSON payload
        log_payload: dict[str, Any] = {
            "timestamp": self.format_timestamp(record),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "correlation_id": correlation_id_ctx.get(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Extract traceback if present
        if record.exc_info:
            log_payload["exception"] = self.formatException(record.exc_info)

        # Extract and attach custom attributes passed through 'extra'
        extra_attrs = {
            k: v
            for k, v in record.__dict__.items()
            if k not in self.standard_keys and not k.startswith("_")
        }
        if extra_attrs:
            log_payload["extra"] = extra_attrs

        return json.dumps(log_payload)

    def format_timestamp(self, record: logging.LogRecord) -> str:
        # Output ISO 8601 UTC timestamp with millisecond precision
        gmt = time.gmtime(record.created)
        time_str = time.strftime("%Y-%m-%dT%H:%M:%S", gmt)
        msecs = int(record.msecs)
        return f"{time_str}.{msecs:03d}Z"


def setup_logging(debug_mode: bool = False) -> None:
    """
    Configures the root logging namespace to format output as structured JSON.
    Intercepts standard library logs and third-party logs (e.g. Uvicorn).
    """
    root_logger = logging.getLogger()

    # Clean existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Console output handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(StructuredJSONFormatter())
    root_logger.addHandler(console_handler)

    # Set log level
    log_level = logging.DEBUG if debug_mode else logging.INFO
    root_logger.setLevel(log_level)

    # Intercept and redirect third-party logs to use our handler
    uvicorn_loggers = ["uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"]
    for logger_name in uvicorn_loggers:
        logger = logging.getLogger(logger_name)
        logger.handlers = [console_handler]
        logger.propagate = False
