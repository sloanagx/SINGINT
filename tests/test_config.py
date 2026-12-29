"""Tests for SINGINT configuration management."""

import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from singint.config import (
    Config,
    ConfigurationError,
    _get_required_env,
    _parse_bool,
    _parse_channel_ids,
    _parse_discord_id,
    _parse_log_level,
    load_config,
)

class TestConfig(unittest.TestCase):
    """Verify configuration model behavior."""

    def setUp(self) -> None:
        """Create a configuration using dummy credentials."""
        self.config = Config(
            discord_token="FAKE_TOKEN",
            discord_guild_id=123,
            discord_alert_channel_id=456,
            discord_monitored_channel_ids=(789, 101),
        )

    def test_default_values(self) -> None:
        """Ensure configuration defaults are safe."""
        self.assertTrue(self.config.test_mode)
        self.assertEqual(self.config.log_level, "INFO")

    def test_token_hidden_from_repr(self) -> None:
        """Ensure the Discord token is excluded from repr."""
        self.assertNotIn("FAKE_TOKEN", repr(self.config))

    def test_configuration_is_immutable(self) -> None:
        """Ensure configuration cannot be reassigned."""
        with self.assertRaises(FrozenInstanceError):
            self.config.test_mode = False


class TestRequiredEnv(unittest.TestCase):
    """Verify required environment variable validation."""

    @patch.dict("os.environ", {"TEST_VAR": "  hello  "}, clear=True)
    def test_valid_value(self) -> None:
        """Ensure surrounding whitespace is removed."""
        self.assertEqual(_get_required_env("TEST_VAR"), "hello")

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_value(self) -> None:
        """Ensure missing variables are rejected."""
        with self.assertRaises(ConfigurationError):
            _get_required_env("TEST_VAR")

    @patch.dict("os.environ", {"TEST_VAR": ""}, clear=True)
    def test_empty_value(self) -> None:
        """Ensure empty variables are rejected."""
        with self.assertRaises(ConfigurationError):
            _get_required_env("TEST_VAR")

    @patch.dict("os.environ", {"TEST_VAR": "   "}, clear=True)
    def test_whitespace_only_value(self) -> None:
        """Ensure whitespace-only variables are rejected."""
        with self.assertRaises(ConfigurationError):
            _get_required_env("TEST_VAR")

class TestParseDiscordID(unittest.TestCase):
    """Verify Discord ID parsing and validation."""

    def test_valid_id(self) -> None:
        """Ensure valid Discord IDs are converted to integers."""
        self.assertEqual(
            _parse_discord_id("123456789012345678", "TEST_ID"),
            123456789012345678,
        )

    def test_surrounding_whitespace(self) -> None:
        """Ensure surrounding whitespace is removed."""
        self.assertEqual(_parse_discord_id("  123  ", "TEST_ID"), 123)

    def test_minimum_id(self) -> None:
        """Ensure the minimum permitted ID is accepted."""
        self.assertEqual(_parse_discord_id("1", "TEST_ID"), 1)

    def test_maximum_id(self) -> None:
        """Ensure the maximum unsigned 64-bit ID is accepted."""
        maximum_id = 2**64 - 1
        self.assertEqual(
            _parse_discord_id(str(maximum_id), "TEST_ID"),
            maximum_id,
        )

    def test_invalid_ids(self) -> None:
        """Ensure malformed and out-of-range IDs are rejected."""
        invalid_ids = (
            "",
            "   ",
            "abc",
            "123abc",
            "-123",
            "+123",
            "12.34",
            "12 34",
            "0",
            "１２３",
            str(2**64),
            "9" * 100,
        )

        for value in invalid_ids:
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    _parse_discord_id(value, "TEST_ID")


class TestParseChannelIDs(unittest.TestCase):
    """Verify monitored channel list parsing."""

    def test_multiple_channels(self) -> None:
        """Ensure multiple channel IDs retain their order."""
        self.assertEqual(
            _parse_channel_ids("123,456,789", "TEST_IDS"),
            (123, 456, 789),
        )

    def test_single_channel(self) -> None:
        """Ensure a single channel produces a tuple."""
        self.assertEqual(
            _parse_channel_ids("123", "TEST_IDS"),
            (123,),
        )

    def test_surrounding_whitespace(self) -> None:
        """Ensure whitespace around IDs is removed."""
        self.assertEqual(
            _parse_channel_ids(" 123, 456, 789 ", "TEST_IDS"),
            (123, 456, 789),
        )

    def test_duplicate_channels(self) -> None:
        """Ensure duplicate channel IDs are rejected."""
        with self.assertRaisesRegex(ConfigurationError, "duplicate"):
            _parse_channel_ids("123,456,123", "TEST_IDS")

    def test_invalid_channel_lists(self) -> None:
        """Ensure malformed channel lists are rejected."""
        invalid_lists = (
            "",
            "   ",
            ",123",
            "123,",
            "123,,456",
            "123,abc",
            "123,-456",
            "123,0",
        )

        for value in invalid_lists:
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    _parse_channel_ids(value, "TEST_IDS")

class TestParseBool(unittest.TestCase):
    """Verify Boolean configuration parsing."""

    def test_true_values(self) -> None:
        """Ensure valid true values are accepted."""
        for value in ("true", "TRUE", "True", "  true  "):
            with self.subTest(value=value):
                self.assertIs(_parse_bool(value, "TEST_BOOL"), True)

    def test_false_values(self) -> None:
        """Ensure valid false values are accepted."""
        for value in ("false", "FALSE", "False", "  false  "):
            with self.subTest(value=value):
                self.assertIs(_parse_bool(value, "TEST_BOOL"), False)

    def test_invalid_values(self) -> None:
        """Ensure unsupported Boolean values are rejected."""
        invalid_values = (
            "",
            "   ",
            "yes",
            "no",
            "1",
            "0",
            "on",
            "off",
            "enabled",
            "disabled",
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    _parse_bool(value, "TEST_BOOL")

class TestParseLogLevel(unittest.TestCase):
    """Verify logging level validation and normalization."""

    def test_valid_levels(self) -> None:
        """Ensure all supported logging levels are accepted."""
        levels = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

        for level in levels:
            with self.subTest(level=level):
                self.assertEqual(
                    _parse_log_level(level, "TEST_LEVEL"),
                    level,
                )

    def test_normalization(self) -> None:
        """Ensure capitalization and whitespace are normalized."""
        self.assertEqual(
            _parse_log_level("  wArNiNg  ", "TEST_LEVEL"),
            "WARNING",
        )

    def test_invalid_levels(self) -> None:
        """Ensure unsupported logging levels are rejected."""
        invalid_levels = (
            "",
            "   ",
            "VERBOSE",
            "TRACE",
            "WARN",
            "123",
            "NONE",
        )

        for level in invalid_levels:
            with self.subTest(level=level):
                with self.assertRaises(ConfigurationError):
                    _parse_log_level(level, "TEST_LEVEL")

@patch("singint.config.load_dotenv")
class TestLoadConfig(unittest.TestCase):
    """Verify application configuration loading."""

    def setUp(self) -> None:
        """Prepare valid dummy environment variables."""
        self.environment = {
            "DISCORD_TOKEN": "FAKE_TOKEN",
            "DISCORD_GUILD_ID": "123",
            "DISCORD_ALERT_CHANNEL_ID": "456",
            "DISCORD_MONITORED_CHANNEL_IDS": "789,101",
        }

    def test_default_configuration(self, mock_dotenv) -> None:
        """Ensure required values and defaults load correctly."""
        with patch.dict("os.environ", self.environment, clear=True):
            config = load_config()

        self.assertEqual(config.discord_token, "FAKE_TOKEN")
        self.assertEqual(config.discord_guild_id, 123)
        self.assertEqual(config.discord_alert_channel_id, 456)
        self.assertEqual(config.discord_monitored_channel_ids, (789, 101))
        self.assertIs(config.test_mode, True)
        self.assertEqual(config.log_level, "INFO")

    def test_custom_configuration(self, mock_dotenv) -> None:
        """Ensure optional settings override defaults."""
        self.environment["SINGINT_TEST_MODE"] = "false"
        self.environment["SINGINT_LOG_LEVEL"] = "debug"

        with patch.dict("os.environ", self.environment, clear=True):
            config = load_config()

        self.assertIs(config.test_mode, False)
        self.assertEqual(config.log_level, "DEBUG")

    def test_missing_required_variables(self, mock_dotenv) -> None:
        """Ensure every required variable is enforced."""
        for name in self.environment:
            environment = self.environment.copy()
            del environment[name]

            with self.subTest(name=name):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaisesRegex(ConfigurationError, name):
                        load_config()

    def test_invalid_configuration(self, mock_dotenv) -> None:
        """Ensure invalid configuration prevents loading."""
        invalid_values = {
            "DISCORD_GUILD_ID": "abc",
            "DISCORD_ALERT_CHANNEL_ID": "-1",
            "DISCORD_MONITORED_CHANNEL_IDS": "123,123",
            "SINGINT_TEST_MODE": "maybe",
            "SINGINT_LOG_LEVEL": "VERBOSE",
        }

        for name, value in invalid_values.items():
            environment = self.environment.copy()
            environment[name] = value

            with self.subTest(name=name):
                with patch.dict("os.environ", environment, clear=True):
                    with self.assertRaisesRegex(ConfigurationError, name):
                        load_config()

if __name__ == "__main__":
    unittest.main()
