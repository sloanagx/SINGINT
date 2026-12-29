"""Application entry point for SINGINT."""

import logging
import sys
from importlib.metadata import version

from singint.config import ConfigurationError, load_config
from singint.logging_config import configure_logging


def main() -> int:
    """Initialize the SINGINT application."""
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

    logger.info(
        "Configured to monitor %d channels",
        len(config.discord_monitored_channel_ids),
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())