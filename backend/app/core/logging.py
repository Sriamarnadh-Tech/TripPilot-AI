
"""
Centralized logging configuration for Trip Pilot AI.

Provides rotating file logging only. Application logs are never written
to the terminal. All operational logging settings must be supplied by the
application configuration rather than assumed within this module.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(
    log_level: str,
    log_file_path: Path,
    max_bytes: int,
    backup_count: int,
) -> None:
    """
    Configure application-wide rotating file logging.

    Args:
        log_level: Logging severity level.
        log_file_path: Destination path for the log file.
        max_bytes: Maximum size of an individual log file in bytes.
        backup_count: Number of rotated backup files to retain.

    Raises:
        ValueError: If the logging configuration is invalid.
        OSError: If the log directory or file cannot be created.
    """

    normalized_level = log_level.strip().upper()

    resolved_level = getattr(logging, normalized_level, None)

    if not isinstance(resolved_level, int):
        raise ValueError(
            f"Invalid logging level: {log_level}"
        )

    if max_bytes <= 0:
        raise ValueError("max_bytes must be greater than zero.")

    if backup_count < 0:
        raise ValueError("backup_count cannot be negative.")

    if not log_file_path:
        raise ValueError("A log file path must be provided.")

    log_file_path = log_file_path.expanduser()

    log_file_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s | %(levelname)s | "
            "%(name)s | %(filename)s:%(lineno)d | %(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        filename=log_file_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(resolved_level)
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(resolved_level)

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()

    root_logger.addHandler(file_handler)

    # Route uvicorn's own loggers (startup messages, access logs, errors)
    # through the root logger so everything lands in the log file and
    # nothing is written to the terminal.
    for uvicorn_logger_name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
    ):
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True


def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger for the requesting application module.

    Args:
        name: Name of the module requesting the logger.

    Returns:
        logging.Logger: Logger associated with the supplied name.

    Raises:
        ValueError: If the logger name is empty.
    """

    normalized_name = name.strip()

    if not normalized_name:
        raise ValueError("Logger name cannot be empty.")

    return logging.getLogger(normalized_name)
