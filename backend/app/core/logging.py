"""Structured logging configuration with rotating file handler and correlation IDs.

Supports plain-text and JSON (structured) output, a rotating log file,
request correlation IDs via ``contextvars``, and level control via configuration.
Modules use the standard ``logging.getLogger(__name__)`` pattern.
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Optional

from app.core.config import Settings

_CONFIGURED = False

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")

_RESERVED_LOG_KEYS = frozenset(
    {
        "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
        "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
        "created", "msecs", "relativeCreated", "thread", "threadName",
        "processName", "process", "taskName", "message", "asctime",
    }
)


def get_correlation_id() -> str:
    """Return the active request correlation ID (or '-' outside a request)."""
    return correlation_id_var.get()


def set_correlation_id(cid: str) -> object:
    """Bind a correlation ID to the current async/thread context."""
    return correlation_id_var.set(cid)


class CorrelationIdFilter(logging.Filter):
    """Inject the active ``correlation_id`` onto every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = correlation_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        """Render a record as a JSON string."""
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", "-"),
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED_LOG_KEYS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        try:
            return json.dumps(payload, default=str)
        except (TypeError, ValueError):
            return json.dumps({"message": record.getMessage(), "level": record.levelname})


def configure_logging(settings: Settings) -> None:
    """Configure root logging according to settings (idempotent)."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    cid_filter = CorrelationIdFilter()

    formatter: logging.Formatter
    if settings.log_format == "json":
        formatter = JsonFormatter()
    else:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(correlation_id)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(cid_filter)
    root.addHandler(stream_handler)

    log_path = settings.resolve_log_file()
    if log_path is not None:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                str(log_path),
                maxBytes=settings.log_max_bytes,
                backupCount=settings.log_backup_count,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(cid_filter)
            root.addHandler(file_handler)
        except OSError as exc:
            # A misconfigured log file path must not stop the application;
            # stdout logging remains active and the problem is reported.
            root.warning("Could not open log file %s: %s", log_path, exc)

    # Align third-party loggers with the configured level.
    for noisy in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(max(level, logging.WARNING))

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger (thin wrapper for readability)."""
    return logging.getLogger(name)


def bind_extra(logger: logging.Logger, level: int, message: str, **extra: object) -> None:
    """Log a message with structured key/value extras attached."""
    logger.log(level, message, extra={k: v for k, v in extra.items()})


def _reset_logging_for_tests() -> None:
    """Reset module state so tests can reconfigure logging cleanly."""
    global _CONFIGURED
    _CONFIGURED = False


_ = Optional  # keep typing import referenced for extensions
