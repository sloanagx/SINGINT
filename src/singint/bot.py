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

    def _get_authorized_guild(self) -> discord.Guild | None:
        """Retrieve the configured Discord server if available."""
        guild = self.get_guild(self.config.discord_guild_id)

        if guild is None:
            logger.error("Configured Discord server could not be found")
            return None

        if guild.unavailable:
            logger.warning("Configured Discord server is temporarily unavailable")
            return None

        return guild

    def _validate_monitored_channels(
        self,
        guild: discord.Guild,
    ) -> bool:
        """Validate access to all configured monitoring channels."""
        for channel_id in self.config.discord_monitored_channel_ids:
            channel = guild.get_channel(channel_id)

            if not isinstance(channel, discord.TextChannel):
                logger.error(
                    "Monitored channel %d is missing or invalid",
                    channel_id,
                )
                return False

            permissions = channel.permissions_for(guild.me)

            if not permissions.view_channel:
                logger.error(
                    "Missing View Channel permission for channel %d",
                    channel_id,
                )
                return False

        logger.info("All monitored channels verified")
        return True

    def _validate_alert_channel(
        self,
        guild: discord.Guild,
    ) -> bool:
        """Validate the moderation alert channel and permissions."""
        channel_id = self.config.discord_alert_channel_id

        if channel_id in self.config.discord_monitored_channel_ids:
            logger.error("Alert channel cannot be monitored")
            return False

        channel = guild.get_channel(channel_id)

        if not isinstance(channel, discord.TextChannel):
            logger.error("Alert channel is missing or invalid")
            return False

        permissions = channel.permissions_for(guild.me)

        if not permissions.view_channel:
            logger.error("Missing View Channel permission for alerts")
            return False

        if not permissions.send_messages:
            logger.error("Missing Send Messages permission for alerts")
            return False

        if not permissions.embed_links:
            logger.error("Missing Embed Links permission for alerts")
            return False

        logger.info("Alert channel verified")
        return True

    async def on_ready(self) -> None:
        """Report client readiness and validate server access."""
        logger.info("Discord client ready")

        guild = self._get_authorized_guild()

        if guild is None:
            return

        logger.info("Authorized Discord server verified")

        if not self._validate_monitored_channels(guild):
            return

        if not self._validate_alert_channel(guild):
            return

        logger.info("All configured Discord channels verified")

    async def on_disconnect(self) -> None:
        """Report when the Discord connection is lost."""
        logger.warning("Discord client disconnected")

    async def on_resumed(self) -> None:
        """Report when an existing Discord session resumes."""
        logger.info("Discord session resumed")
