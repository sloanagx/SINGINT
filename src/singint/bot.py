"""Discord client integration for SINGINT."""

import logging
from pathlib import Path
import discord

from discord.ext import tasks
from singint.config import Config
from singint.detection.catalog import load_catalog
from singint.detection.engine import DetectionEngine
from singint.detection.models import ContextMessage
from singint.detection.pipeline import DetectionPipeline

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
        self.pipeline: DetectionPipeline | None = None

    async def setup_hook(self) -> None:
        """Initialize the detection engine before gateway events."""
        catalog_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "development"
            / "catalog.json"
        )

        catalog = load_catalog(catalog_path)
        engine = DetectionEngine(catalog)

        self.pipeline = DetectionPipeline(
            engine=engine,
            channel_ids=self.config.discord_monitored_channel_ids,
        )

        logger.info(
            "Detection catalog loaded: %d songs, %d references",
            len(catalog.songs),
            len(catalog.candidates),
        )

        logger.info("Detection pipeline initialized")

        self._expire_context.start()
        logger.info("Automatic context expiration started")

    @tasks.loop(seconds=1.0)
    async def _expire_context(self) -> None:
        """Periodically discard expired conversational context."""
        if self.pipeline is not None:
            self.pipeline.expire()

    def _suspend_monitoring(self) -> None:
        """Disable monitoring and discard retained context."""
        self.monitoring_ready = False

        if self.pipeline is not None:
            self.pipeline.clear()

    async def close(self) -> None:
        """Stop background tasks and release detection resources."""
        self._expire_context.cancel()
        self._suspend_monitoring()

        await super().close()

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
        self._suspend_monitoring()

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
        self._suspend_monitoring()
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

        self._suspend_monitoring()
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
        """Analyze eligible messages and log detection metadata only."""
        if not self._should_process_message(message):
            return

        logger.debug(
            "Eligible message received in channel %d",
            message.channel.id,
        )

        if self.pipeline is None:
            return

        try:
            context = ContextMessage(
                message_id=message.id,
                channel_id=message.channel.id,
                author_id=message.author.id,
                timestamp=message.created_at,
                text=message.content,
            )
        except ValueError:
            # Emoji and punctuation can normalize to empty text.
            return

        for result in self.pipeline.process_message(context):
            candidate = result.match.candidate
            logger.info(
                "Potential singing detected | type=%s | channel=%d | "
                "song=%s | artist=%s | line=%d | similarity=%.2f | participants=%d",
                result.detection_type.value,
                result.channel_id,
                candidate.song.title,
                candidate.song.artist,
                candidate.line_index + 1,
                result.match.score,
                len(result.participant_ids),
            )
