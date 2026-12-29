"""Structured logging configuration for SINGINT."""

import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3


def _format_timestamp(created: float) -> str:
    """Convert a Unix timestamp to UTC with millisecond precision."""
    timestamp = datetime.fromtimestamp(created, tz=timezone.utc)

    return timestamp.isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")

class JsonFormatter(logging.Formatter):
    """Format log records as structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Convert a log record into a JSON string."""
        log_entry = {
            "timestamp": _format_timestamp(record.created),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        return json.dumps(log_entry, ensure_ascii=False)

class ConsoleFormatter(logging.Formatter):
    """Format log records for human-readable console output."""

    def format(self, record: logging.LogRecord) -> str:
        """Convert a log record into a readable console entry."""
        return (
            f"{_format_timestamp(record.created)} | "
            f"{record.levelname} | "
            f"{record.name} | "
            f"{record.getMessage()}"
        )

def _create_console_handler() -> logging.StreamHandler:
    """Create a human-readable console logging handler."""
    handler = logging.StreamHandler()
    handler.setFormatter(ConsoleFormatter())

    return handler


def _create_file_handler(log_directory: Path) -> RotatingFileHandler:
    """Create a rotating JSON file logging handler."""
    log_directory.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        filename=log_directory / "singint.log",
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
        delay=True,
    )
    handler.setFormatter(JsonFormatter())

    return handler

def configure_logging(
    level: str = "INFO",
    log_directory: Path = Path("logs"),
) -> None:
    """Configure application-wide logging for SINGINT."""
    logger = logging.getLogger("singint")
    logger.setLevel(level)
    logger.propagate = False

    for handler in logger.handlers.copy():
        logger.removeHandler(handler)
        handler.close()

    console_handler = _create_console_handler()
    file_handler = _create_file_handler(log_directory)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)