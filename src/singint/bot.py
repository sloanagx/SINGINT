"""Discord client integration for SINGINT."""

import logging

import discord

from singint.config import Config

logger = logging.getLogger(__name__)

def create_intents() -> discord.Intents:
    """Create the minimum gateway intents required by SINGINT."""
    intents = discord.Intents.none()

    intents.guilds = True
    intents.guild_messages = True
    intents.message_content = True

    return intents

class SingintClient(discord.Client):
    """Discord client responsible for SINGINT operations."""

    def __init__(self, config: Config) -> None:
        """Initialize the client with validated configuration."""
        super().__init__(
            intents=create_intents(),
            max_messages=None,
        )

        self.config = config

    async def on_ready(self) -> None:
        """Report when the Discord client is ready."""
        logger.info("Discord client ready")

    async def on_disconnect(self) -> None:
        """Report when the Discord connection is lost."""
        logger.warning("Discord client disconnected")

    async def on_resumed(self) -> None:
        """Report when an existing Discord session resumes."""
        logger.info("Discord session resumed")