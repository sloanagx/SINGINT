"""Discord client integration for SINGINT."""

from email.mime import message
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
        self.monitoring_ready = False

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

    def _should_process_message(
        self,
        message: discord.Message,
    ) -> bool:
        """Determine whether a message is eligible for analysis."""
        if not self.monitoring_ready:
            return False

        if message.guild is None:
            return False

        if message.guild.id != self.config.discord_guild_id:
            return False

        if message.channel.id == self.config.discord_alert_channel_id:
            return False

        if message.channel.id not in self.config.discord_monitored_channel_ids:
            return False

        if message.author.bot:
            return False

        if message.webhook_id is not None:
            return False

        if not message.content.strip():
            return False

        return True

    def _refresh_monitoring_readiness(self) -> None:
        """Revalidate server and channel access before monitoring."""
        self.monitoring_ready = False

        guild = self._get_authorized_guild()

        if guild is None:
            return

        logger.info("Authorized Discord server verified")

        if not self._validate_monitored_channels(guild):
            return

        if not self._validate_alert_channel(guild):
            return

        self.monitoring_ready = True
        logger.info("All configured Discord channels verified")

    async def on_ready(self) -> None:
        """Validate monitoring access when Discord is ready."""
        logger.info("Discord client ready")
        self._refresh_monitoring_readiness()

    async def on_disconnect(self) -> None:
        """Suspend monitoring when Discord disconnects."""
        self.monitoring_ready = False
        logger.warning("Discord client disconnected")

    async def on_resumed(self) -> None:
        """Revalidate monitoring access after session recovery."""
        logger.info("Discord session resumed")
        self._refresh_monitoring_readiness()

    def _is_configured_channel(self, channel_id: int) -> bool:
        """Determine whether a channel is configured for SINGINT."""
        return (
            channel_id == self.config.discord_alert_channel_id
            or channel_id in self.config.discord_monitored_channel_ids
        )

    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        """Revalidate access when a configured channel changes."""
        if after.guild.id != self.config.discord_guild_id:
            return

        if not self._is_configured_channel(after.id):
            return

        if not self.is_ready():
            return

        logger.info("Configured channel updated; revalidating access")
        self._refresh_monitoring_readiness()

    async def on_guild_channel_delete(
        self,
        channel: discord.abc.GuildChannel,
    ) -> None:
        """Suspend monitoring when a configured channel is deleted."""
        if channel.guild.id != self.config.discord_guild_id:
            return

        if not self._is_configured_channel(channel.id):
            return

        self.monitoring_ready = False
        logger.error(
            "Configured channel %d deleted; monitoring suspended",
            channel.id,
        )

    async def on_guild_role_update(
        self,
        before: discord.Role,
        after: discord.Role,
    ) -> None:
        """Revalidate access when server role permissions change."""
        if after.guild.id != self.config.discord_guild_id or not self.is_ready():
            return

        if before.permissions == after.permissions:
            return

        logger.info("Server role permissions changed")
        self._refresh_monitoring_readiness()

    async def on_guild_role_delete(self, role: discord.Role) -> None:
        """Revalidate access when a server role is deleted."""
        if role.guild.id != self.config.discord_guild_id or not self.is_ready():
            return

        logger.info("Server role deleted")
        self._refresh_monitoring_readiness()

    async def on_member_update(
        self,
        before: discord.Member,
        after: discord.Member,
    ) -> None:
        """Revalidate access when SINGINT's role assignments change."""
        if self.user is None:
            return

        if after.id != self.user.id:
            return

        if after.guild.id != self.config.discord_guild_id:
            return

        if not self.is_ready():
            return

        before_roles = {role.id for role in before.roles}
        after_roles = {role.id for role in after.roles}

        if before_roles == after_roles:
            return

        logger.info("SINGINT role assignments changed")
        self._refresh_monitoring_readiness()

    async def on_message(self, message: discord.Message) -> None:
        """Receive and filter incoming Discord messages."""
        if not self._should_process_message(message):
            return

        logger.debug(
            "Eligible message received in channel %d",
            message.channel.id,
        )
