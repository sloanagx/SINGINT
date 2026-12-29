"""Tests for SINGINT structured logging."""

import json
import logging
import unittest
from io import StringIO
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from singint.logging_config import (
    LOG_BACKUP_COUNT,
    MAX_LOG_BYTES,
    ConsoleFormatter,
    JsonFormatter,
    _create_console_handler,
    _create_file_handler,
    configure_logging,
)


class TestJsonFormatter(unittest.TestCase):
    """Verify structured JSON log formatting."""

    def setUp(self) -> None:
        """Prepare a formatter and sample log record."""
        self.formatter = JsonFormatter()
        self.record = logging.LogRecord(
            name="singint",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="Application starting",
            args=(),
            exc_info=None,
        )

    def test_json_structure(self) -> None:
        """Ensure exactly the expected fields are present."""
        entry = json.loads(self.formatter.format(self.record))

        self.assertEqual(
            set(entry),
            {"timestamp", "level", "logger", "message"},
        )
        self.assertEqual(entry["level"], "INFO")
        self.assertEqual(entry["logger"], "singint")
        self.assertEqual(entry["message"], "Application starting")

    def test_utc_timestamp(self) -> None:
        """Ensure timestamps use UTC with millisecond precision."""
        self.record.created = 0.125
        entry = json.loads(self.formatter.format(self.record))

        self.assertEqual(
            entry["timestamp"],
            "1970-01-01T00:00:00.125Z",
        )

    def test_message_arguments(self) -> None:
        """Ensure message formatting arguments are resolved."""
        self.record.msg = "Monitoring %d channels"
        self.record.args = (3,)

        entry = json.loads(self.formatter.format(self.record))

        self.assertEqual(entry["message"], "Monitoring 3 channels")

    def test_unicode_preservation(self) -> None:
        """Ensure Unicode characters are preserved."""
        self.record.msg = "DBS® — SINGINT"
        output = self.formatter.format(self.record)

        self.assertIn("DBS® — SINGINT", output)

    def test_excludes_extra_metadata(self) -> None:
        """Ensure arbitrary record attributes are excluded."""
        self.record.discord_token = "FAKE_SECRET"

        output = self.formatter.format(self.record)

        self.assertNotIn("FAKE_SECRET", output)

class TestConsoleFormatter(unittest.TestCase):
    """Verify human-readable console log formatting."""

    def setUp(self) -> None:
        """Prepare a formatter and sample log record."""
        self.formatter = ConsoleFormatter()
        self.record = logging.LogRecord(
            name="singint.config",
            level=logging.WARNING,
            pathname="",
            lineno=0,
            msg="Test mode enabled",
            args=(),
            exc_info=None,
        )
        self.record.created = 0.125

    def test_console_format(self) -> None:
        """Ensure the complete console format is correct."""
        self.assertEqual(
            self.formatter.format(self.record),
            "1970-01-01T00:00:00.125Z | WARNING | "
            "singint.config | Test mode enabled",
        )

    def test_message_arguments(self) -> None:
        """Ensure message arguments are resolved."""
        self.record.msg = "Monitoring %d channels"
        self.record.args = (3,)

        self.assertIn(
            "Monitoring 3 channels",
            self.formatter.format(self.record),
        )

    def test_unicode_preservation(self) -> None:
        """Ensure Unicode characters are preserved."""
        self.record.msg = "DBS® — SINGINT"

        self.assertIn(
            "DBS® — SINGINT",
            self.formatter.format(self.record),
        )

    def test_excludes_extra_metadata(self) -> None:
        """Ensure arbitrary record attributes are excluded."""
        self.record.discord_token = "FAKE_SECRET"

        self.assertNotIn(
            "FAKE_SECRET",
            self.formatter.format(self.record),
        )

class TestLoggingHandlers(unittest.TestCase):
    """Verify console and rotating file logging handlers."""

    def setUp(self) -> None:
        """Prepare a temporary directory and sample record."""
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.log_directory = Path(self.temp_dir.name) / "logs"

        self.record = logging.LogRecord(
            name="singint",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="Handler test",
            args=(),
            exc_info=None,
        )

    def test_console_handler(self) -> None:
        """Ensure console output uses the correct formatter."""
        handler = _create_console_handler()
        self.addCleanup(handler.close)

        stream = StringIO()
        handler.setStream(stream)
        handler.handle(self.record)

        self.assertIsInstance(handler.formatter, ConsoleFormatter)
        self.assertIn("INFO | singint | Handler test", stream.getvalue())

    def test_file_handler_configuration(self) -> None:
        """Ensure file rotation settings are correct."""
        handler = _create_file_handler(self.log_directory)
        self.addCleanup(handler.close)

        self.assertIsInstance(handler, RotatingFileHandler)
        self.assertIsInstance(handler.formatter, JsonFormatter)
        self.assertEqual(handler.maxBytes, MAX_LOG_BYTES)
        self.assertEqual(handler.backupCount, LOG_BACKUP_COUNT)

    def test_directory_creation(self) -> None:
        """Ensure missing log directories are created."""
        handler = _create_file_handler(self.log_directory)
        self.addCleanup(handler.close)

        self.assertTrue(self.log_directory.is_dir())

    def test_delayed_file_creation(self) -> None:
        """Ensure files are created only when logging begins."""
        handler = _create_file_handler(self.log_directory)
        self.addCleanup(handler.close)

        log_file = self.log_directory / "singint.log"
        self.assertFalse(log_file.exists())

        handler.handle(self.record)

        self.assertTrue(log_file.exists())

    def test_json_file_output(self) -> None:
        """Ensure file output contains valid JSON."""
        handler = _create_file_handler(self.log_directory)
        self.addCleanup(handler.close)

        handler.handle(self.record)

        log_file = self.log_directory / "singint.log"
        entry = json.loads(log_file.read_text(encoding="utf-8"))

        self.assertEqual(entry["message"], "Handler test")
        self.assertEqual(entry["level"], "INFO")

    def test_log_rotation(self) -> None:
        """Ensure log rotation respects backup retention."""
        handler = _create_file_handler(self.log_directory)
        self.addCleanup(handler.close)
        handler.maxBytes = 100

        for _ in range(10):
            handler.handle(self.record)

        self.assertTrue((self.log_directory / "singint.log").exists())

        backups = list(self.log_directory.glob("singint.log.*"))
        self.assertEqual(len(backups), LOG_BACKUP_COUNT)

class TestConfigureLogging(unittest.TestCase):
    """Verify application-wide logging configuration."""

    def setUp(self) -> None:
        """Prepare isolated logging resources."""
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.log_directory = Path(self.temp_dir.name)

        self.logger = logging.getLogger("singint")
        self.original_level = self.logger.level
        self.original_propagate = self.logger.propagate
        self.original_handlers = self.logger.handlers.copy()

        for handler in self.original_handlers:
            self.logger.removeHandler(handler)

        self.addCleanup(self.restore_logger)

        stderr = patch("sys.stderr", new_callable=StringIO)
        self.console = stderr.start()
        self.addCleanup(stderr.stop)

    def restore_logger(self) -> None:
        """Restore the original logger configuration."""
        for handler in self.logger.handlers.copy():
            self.logger.removeHandler(handler)
            handler.close()

        for handler in self.original_handlers:
            self.logger.addHandler(handler)

        self.logger.setLevel(self.original_level)
        self.logger.propagate = self.original_propagate

    def test_handler_count(self) -> None:
        """Ensure exactly two handlers are registered."""
        configure_logging(log_directory=self.log_directory)

        self.assertEqual(len(self.logger.handlers), 2)

    def test_log_level(self) -> None:
        """Ensure the configured severity is applied."""
        configure_logging("DEBUG", self.log_directory)

        self.assertEqual(self.logger.level, logging.DEBUG)

    def test_propagation_disabled(self) -> None:
        """Ensure logs do not propagate to the root logger."""
        configure_logging(log_directory=self.log_directory)

        self.assertFalse(self.logger.propagate)

    def test_severity_filtering(self) -> None:
        """Ensure messages below the configured level are excluded."""
        configure_logging("INFO", self.log_directory)

        self.logger.debug("Hidden message")
        self.logger.info("Visible message")

        output = self.console.getvalue()

        self.assertNotIn("Hidden message", output)
        self.assertIn("Visible message", output)

    def test_child_logger(self) -> None:
        """Ensure child loggers inherit application handlers."""
        configure_logging(log_directory=self.log_directory)

        child = logging.getLogger("singint.config")
        child.warning("Child logger test")

        self.assertIn(
            "WARNING | singint.config | Child logger test",
            self.console.getvalue(),
        )

    def test_repeated_configuration(self) -> None:
        """Ensure repeated configuration prevents duplicate logs."""
        configure_logging(log_directory=self.log_directory)
        configure_logging(log_directory=self.log_directory)

        self.logger.info("Single message")

        self.assertEqual(len(self.logger.handlers), 2)
        self.assertEqual(
            self.console.getvalue().count("Single message"),
            1,
        )

    def test_invalid_log_level(self) -> None:
        """Ensure unsupported logging levels are rejected."""
        with self.assertRaises(ValueError):
            configure_logging("INVALID", self.log_directory)

if __name__ == "__main__":
    unittest.main()