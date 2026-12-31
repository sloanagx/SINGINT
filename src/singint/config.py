"""Configuration management for SINGINT."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

@dataclass(frozen=True, slots=True)
class Config:
    """Application configuration settings."""

    discord_token: str = field(repr=False)
    discord_guild_id: int
    discord_alert_channel_id: int
    discord_monitored_channel_ids: tuple[int, ...]
    test_mode: bool = True
    log_level: str = "INFO"
    catalog_path: str | None = None

class ConfigurationError(ValueError):
    """Raised when application configuration is invalid."""


def _get_required_env(name: str) -> str:
    """Retrieve a required, non-empty environment variable."""
    value = os.getenv(name)

    if value is None or not value.strip():
        raise ConfigurationError(
            f"Required environment variable '{name}' is missing or empty."
        )

    return value.strip()


def _parse_discord_id(value: str, name: str) -> int:
    """Validate and convert a Discord ID to an integer."""
    value = value.strip()

    if (
        not value.isascii()
        or not value.isdecimal()
        or len(value) > 20
    ):
        raise ConfigurationError(
            f"'{name}' must contain a valid Discord ID."
        )

    discord_id = int(value)

    if not 1 <= discord_id <= (2**64 - 1):
        raise ConfigurationError(
            f"'{name}' is outside the permitted Discord ID range."
        )

    return discord_id


def _parse_channel_ids(value: str, name: str) -> tuple[int, ...]:
    """Parse and validate comma-separated Discord channel IDs."""
    channel_ids: list[int] = []

    for item in value.split(","):
        channel_id = _parse_discord_id(item, name)

        if channel_id in channel_ids:
            raise ConfigurationError(
                f"'{name}' contains duplicate channel IDs."
            )

        channel_ids.append(channel_id)

    return tuple(channel_ids)


def _parse_bool(value: str, name: str) -> bool:
    """Parse a Boolean configuration value."""
    normalized = value.strip().lower()

    if normalized == "true":
        return True

    if normalized == "false":
        return False

    raise ConfigurationError(
        f"'{name}' must be either 'true' or 'false'."
    )

def _parse_log_level(value: str, name: str) -> str:
    """Validate and normalize a logging level."""
    normalized = value.strip().upper()
    valid_levels = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

    if normalized not in valid_levels:
        raise ConfigurationError(
            f"'{name}' must be one of: {', '.join(valid_levels)}."
        )

    return normalized


def load_config() -> Config:
    """Load and validate SINGINT application configuration."""
    load_dotenv(override=False)

    return Config(
        discord_token=_get_required_env("DISCORD_TOKEN"),
        discord_guild_id=_parse_discord_id(
            _get_required_env("DISCORD_GUILD_ID"),
            "DISCORD_GUILD_ID",
        ),
        discord_alert_channel_id=_parse_discord_id(
            _get_required_env("DISCORD_ALERT_CHANNEL_ID"),
            "DISCORD_ALERT_CHANNEL_ID",
        ),
        discord_monitored_channel_ids=_parse_channel_ids(
            _get_required_env("DISCORD_MONITORED_CHANNEL_IDS"),
            "DISCORD_MONITORED_CHANNEL_IDS",
        ),
        test_mode=_parse_bool(
            os.getenv("SINGINT_TEST_MODE", "true"),
            "SINGINT_TEST_MODE",
        ),
        catalog_path=os.getenv("SINGINT_CATALOG_PATH", "").strip() or None,
        log_level=_parse_log_level(
            os.getenv("SINGINT_LOG_LEVEL", "INFO"),
            "SINGINT_LOG_LEVEL",
        ),
    )
