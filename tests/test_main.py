"""Tests for the SINGINT application entry point."""

import discord
import unittest
from contextlib import redirect_stderr
from importlib.metadata import version
from io import StringIO
from unittest.mock import patch

from singint.__main__ import main
from singint.config import Config, ConfigurationError


class TestMain(unittest.TestCase):
    """Verify application initialization behavior."""

    def setUp(self) -> None:
        """Prepare a valid application configuration."""
        self.config = Config(
            discord_token="FAKE_TOKEN",
            discord_guild_id=123,
            discord_alert_channel_id=456,
            discord_monitored_channel_ids=(789, 101),
        )

        config_patch = patch(
            "singint.__main__.load_config",
            return_value=self.config,
        )
        self.mock_config = config_patch.start()
        self.addCleanup(config_patch.stop)

        logging_patch = patch("singint.__main__.configure_logging")
        self.mock_logging = logging_patch.start()
        self.addCleanup(logging_patch.stop)

        client_patch = patch("singint.__main__.SingintClient")
        self.mock_client = client_patch.start()
        self.addCleanup(client_patch.stop)

    def test_successful_startup(self) -> None:
        """Ensure successful initialization returns zero."""
        with self.assertLogs("singint", level="INFO"):
            result = main()

        self.assertEqual(result, 0)
        self.mock_logging.assert_called_once_with(level="INFO")

    def test_startup_version(self) -> None:
        """Ensure the application version is logged."""
        with self.assertLogs("singint", level="INFO") as logs:
            main()

        self.assertIn(
            f"SINGINT v{version('singint')}",
            "\n".join(logs.output),
        )

    def test_test_mode_warning(self) -> None:
        """Ensure test mode produces a warning."""
        with self.assertLogs("singint", level="WARNING") as logs:
            main()

        self.assertIn("Test mode enabled", "\n".join(logs.output))

    def test_monitored_channel_count(self) -> None:
        """Ensure the monitored channel count is logged."""
        with self.assertLogs("singint", level="INFO") as logs:
            main()

        self.assertIn(
            "Configured to monitor 2 channels",
            "\n".join(logs.output),
        )

    def test_configuration_failure(self) -> None:
        """Ensure invalid configuration prevents startup."""
        self.mock_config.side_effect = ConfigurationError(
            "Invalid configuration"
        )
        output = StringIO()

        with redirect_stderr(output):
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("Configuration error", output.getvalue())
        self.mock_logging.assert_not_called()

    def test_logging_failure(self) -> None:
        """Ensure logging initialization failures are handled."""
        self.mock_logging.side_effect = OSError("Permission denied")
        output = StringIO()

        with redirect_stderr(output):
            result = main()

        self.assertEqual(result, 1)
        self.assertIn(
            "Logging initialization failed",
            output.getvalue(),
        )

    def test_token_not_logged(self) -> None:
        """Ensure startup messages exclude the Discord token."""
        with self.assertLogs("singint", level="INFO") as logs:
            main()

        self.assertNotIn("FAKE_TOKEN", "\n".join(logs.output))

    def test_client_initialization(self) -> None:
        """Ensure the Discord client receives validated configuration."""
        with self.assertLogs("singint", level="INFO"):
            main()

        self.mock_client.assert_called_once_with(self.config)

    def test_client_connection(self) -> None:
        """Ensure the client receives the correct connection settings."""
        with self.assertLogs("singint", level="INFO"):
            result = main()

        self.mock_client.return_value.run.assert_called_once_with(
            "FAKE_TOKEN",
            reconnect=True,
            log_handler=None,
        )
        self.assertEqual(result, 0)

    def test_authentication_failure(self) -> None:
        """Ensure invalid credentials produce a controlled failure."""
        self.mock_client.return_value.run.side_effect = (
            discord.LoginFailure("Invalid token")
        )

        with self.assertLogs("singint", level="ERROR") as logs:
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("Discord authentication failed", logs.output[0])

    def test_missing_privileged_intents(self) -> None:
        """Ensure missing gateway intents produce a controlled failure."""
        self.mock_client.return_value.run.side_effect = (
            discord.PrivilegedIntentsRequired(None)
        )

        with self.assertLogs("singint", level="ERROR") as logs:
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("gateway intents are disabled", logs.output[0])

    def test_connection_failure(self) -> None:
        """Ensure connection errors produce a controlled failure."""
        self.mock_client.return_value.run.side_effect = OSError(
            "Connection failed"
        )

        with self.assertLogs("singint", level="ERROR") as logs:
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("Discord connection failed", logs.output[0])

    def test_shutdown_logging(self) -> None:
        """Ensure normal shutdown is logged."""
        with self.assertLogs("singint", level="INFO") as logs:
            main()

        self.assertIn(
            "SINGINT shutdown complete",
            "\n".join(logs.output),
        )

if __name__ == "__main__":
    unittest.main()