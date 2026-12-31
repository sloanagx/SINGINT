"""Application entry point for SINGINT."""

import logging
import sys
from importlib.metadata import version

import discord

from singint.bot import SingintClient
from singint.config import ConfigurationError, load_config
from singint.detection.catalog import CatalogError
from singint.logging_config import configure_logging


def main() -> int:
    """Initialize and run the SINGINT application."""
    try:
        config = load_config()
    except ConfigurationError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 1

    try:
        configure_logging(level=config.log_level)
    except OSError as error:
        print(f"Logging initialization failed: {error}", file=sys.stderr)
        return 1

    logger = logging.getLogger("singint")

    logger.info("SINGINT v%s", version("singint"))
    logger.info("Application initialized successfully")

    if config.test_mode:
        logger.warning("Test mode enabled")

    channel_count = len(config.discord_monitored_channel_ids)

    logger.info(
        "Configured to monitor %d channel%s",
        channel_count,
        "" if channel_count == 1 else "s",
    )

    client = SingintClient(config)

    logger.info("Connecting to Discord")

    try:
        client.run(
            config.discord_token,
            reconnect=True,
            log_handler=None,
        )

    except CatalogError as error:
        logger.error("Detection catalog initialization failed: %s", error)
        return 1
    except discord.LoginFailure:
        logger.error("Discord authentication failed")
        return 1
    except discord.PrivilegedIntentsRequired:
        logger.error("Required Discord gateway intents are disabled")
        return 1
    except (discord.DiscordException, OSError) as error:
        logger.error(
            "Discord connection failed: %s",
            type(error).__name__,
        )
        return 1

    logger.info("SINGINT shutdown complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
