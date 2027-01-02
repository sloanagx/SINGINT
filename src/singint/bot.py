"""Discord client integration for SINGINT."""

import asyncio
import logging
from pathlib import Path

import aiohttp
import discord
from discord.ext import tasks

from singint.alert_suppression import AlertDecision, AlertSuppressionManager
from singint.alerts import build_detection_alert
from singint.config import Config
from singint.detection.catalog import CatalogError, load_catalog
from singint.detection.engine import DetectionEngine
from singint.detection.models import ContextMessage
from singint.detection.pipeline import DetectionPipeline, DetectionResult

logger = logging.getLogger(__name__)

def create_intents() -> discord.Intents:
    """Create the minimum gateway intents required by SINGINT."""
    intents = discord.Intents.none()

    intents.guilds = True
    intents.guild_messages = True
    intents.message_content = True

    return intents

def _catalog_version(path: Path) -> tuple[int, int, int]:
    """Detect atomic replacement and in-place edits."""
    info = path.stat()
    return info.st_ino, info.st_mtime_ns, info.st_size


class SingintClient(discord.Client):
    """Discord client responsible for SINGINT operations."""

    def __init__(self, config: Config) -> None:
        """Initialize the client with validated configuration."""
        super().__init__(
            intents=create_intents(),
            max_messages=None,
        )

        self.config = config
        self._alerts = AlertSuppressionManager()
        self._pending_alerts: set[asyncio.Task[None]] = set()
        self.monitoring_ready = False
        self.pipeline: DetectionPipeline | None = None

        self._catalog_path = (
            Path(config.catalog_path).expanduser().absolute()
            if config.catalog_path
            else Path(__file__).resolve().parents[2] / "data/development/catalog.json"
        )
        self._catalog_version: tuple[int, int, int] | None = None
        self._catalog_error = False

    async def _refresh_catalog(self) -> None:
        """Build off the event loop and swap only a complete, stable snapshot."""
        path = self._catalog_path
        try:
            version = await asyncio.to_thread(_catalog_version, path)
            if version == self._catalog_version:
                self._catalog_error = False
                return
            catalog = await asyncio.to_thread(load_catalog, path)
            if version != await asyncio.to_thread(_catalog_version, path):
                raise CatalogError("Catalog changed during loading.")
        except OSError as error:
            raise CatalogError("Cannot inspect catalog file.") from error

        pipeline = DetectionPipeline(
            engine=DetectionEngine(catalog),
            channel_ids=self.config.discord_monitored_channel_ids,
        )
        self.pipeline = pipeline
        self._catalog_version = version
        self._catalog_error = False
        logger.info(
            "Detection catalog loaded: %d songs, %d references",
            len(catalog.songs),
            len(catalog.candidates),
        )

    @tasks.loop(seconds=10.0)
    async def _watch_catalog(self) -> None:
        """Keep the last working catalog if a replacement fails validation."""
        try:
            await self._refresh_catalog()
        except CatalogError as error:
            if not self._catalog_error:
                logger.warning("Catalog reload failed, retaining active catalog: %s", error)
            self._catalog_error = True

    async def setup_hook(self) -> None:
        """Initialize the detection engine before gateway events."""
        await self._refresh_catalog()
        if self.config.catalog_path:
            self._watch_catalog.start()
        logger.info("Detection pipeline initialized")

        self._expire_context.start()
        logger.info("Automatic context expiration started")

    @tasks.loop(seconds=1.0)
    async def _expire_context(self) -> None:
        """Periodically discard expired conversational context."""
        self._alerts.expire()
        if self.pipeline is not None:
            self.pipeline.expire()

    def _suspend_monitoring(self) -> None:
        """Disable monitoring and discard retained context."""
        self.monitoring_ready = False
        for task in self._pending_alerts:
            task.cancel()

        if self.pipeline is not None:
            self.pipeline.clear()

    async def close(self) -> None:
        """Stop background tasks and release detection resources."""
        self._watch_catalog.cancel()
        self._expire_context.cancel()
        self._suspend_monitoring()

        if self._pending_alerts:
            await asyncio.gather(*self._pending_alerts, return_exceptions=True)
        self._alerts = AlertSuppressionManager()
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
        if self._alert_destination(guild) is None:
            return False
        logger.info("Alert channel verified")
        return True

    def _alert_destination(self, guild: discord.Guild) -> discord.TextChannel | None:
        """Resolve and validate the exact channel used for delivery."""
        channel_id = self.config.discord_alert_channel_id

        if channel_id in self.config.discord_monitored_channel_ids:
            logger.error("Alert channel cannot be monitored")
            return None

        channel = guild.get_channel(channel_id)

        if not isinstance(channel, discord.TextChannel):
            logger.error("Alert channel is missing or invalid")
            return None

        permissions = channel.permissions_for(guild.me)

        if not permissions.view_channel:
            logger.error("Missing View Channel permission for alerts")
            return None

        if not permissions.send_messages:
            logger.error("Missing Send Messages permission for alerts")
            return None

        if not permissions.embed_links:
            logger.error("Missing Embed Links permission for alerts")
            return None

        return channel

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
        """Analyze eligible messages and submit detections for human review."""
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

        results = self.pipeline.process_message(context)
        if not results:
            return

        task = asyncio.create_task(self._deliver_alerts(results))
        self._pending_alerts.add(task)
        try:
            await task
        finally:
            self._pending_alerts.discard(task)

    async def _deliver_alerts(self, results: tuple[DetectionResult, ...]) -> None:
        """Keep the detection batch cancellable during monitoring suspension."""
        for result in results:
            candidate = result.match.candidate
            logger.info(
                "Potential singing detected | type=%s | channel=%d | "
                "song=%s | artist=%s | lines=%s | similarity=%.2f | participants=%d",
                result.detection_type.value,
                result.channel_id,
                candidate.song.title,
                candidate.song.artist,
                ",".join(map(str, result.matching_line_numbers)),                result.match.score,
                len(result.participant_ids),
            )
            try:
                decision = await self._alerts.deliver(
                    result, lambda: self._send_alert(result)
                )
            except (discord.DiscordException, aiohttp.ClientError, OSError, ValueError) as error:
                logger.error("Alert delivery failed (%s)", type(error).__name__)
                continue

            if decision is AlertDecision.ALLOW:
                logger.info("Moderation alert delivered")
            else:
                logger.debug("Moderation alert suppressed (%s)", decision.value)

    async def _send_alert(self, result: DetectionResult) -> None:
        """Recheck authorization after waiting for the suppression lock."""
        if (
            not self.monitoring_ready
            or self.is_closed()
            or result.channel_id not in self.config.discord_monitored_channel_ids
        ):
            raise PermissionError

        guild = self._get_authorized_guild()
        if guild is None or guild.id != self.config.discord_guild_id or guild.me is None:
            raise PermissionError

        source = guild.get_channel(result.channel_id)
        if (
            not isinstance(source, discord.TextChannel)
            or source.id != result.channel_id
            or source.guild.id != guild.id
            or not source.permissions_for(guild.me).view_channel
        ):
            raise PermissionError

        channel = self._alert_destination(guild)
        if (
            channel is None
            or channel.id != self.config.discord_alert_channel_id
            or channel.guild.id != guild.id
        ):
            raise PermissionError

        embed = build_detection_alert(result, guild.id, test_mode=self.config.test_mode)
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
