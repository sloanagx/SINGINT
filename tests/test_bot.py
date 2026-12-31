"""Tests for SINGINT Discord integration."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock, patch

import discord

from singint.bot import SingintClient, create_intents
from singint.config import Config


class TestCreateIntents(unittest.TestCase):
    """Verify Discord gateway intent configuration."""

    def setUp(self) -> None:
        """Create a fresh set of gateway intents."""
        self.intents = create_intents()

    def test_return_type(self) -> None:
        """Ensure a Discord Intents instance is returned."""
        self.assertIsInstance(self.intents, discord.Intents)

    def test_required_intents(self) -> None:
        """Ensure all required intents are enabled."""
        self.assertTrue(self.intents.guilds)
        self.assertTrue(self.intents.guild_messages)
        self.assertTrue(self.intents.message_content)

    def test_unnecessary_privileged_intents(self) -> None:
        """Ensure unnecessary privileged intents remain disabled."""
        self.assertFalse(self.intents.members)
        self.assertFalse(self.intents.presences)

    def test_direct_messages_disabled(self) -> None:
        """Ensure direct message events are disabled."""
        self.assertFalse(self.intents.dm_messages)

    def test_only_approved_intents_enabled(self) -> None:
        """Ensure only explicitly approved intents are enabled."""
        enabled = {
            name
            for name, active in self.intents
            if active
        }

        self.assertEqual(
            enabled,
            {"guilds", "guild_messages", "message_content"},
        )

class TestSingintClient(unittest.IsolatedAsyncioTestCase):
    """Verify Discord client initialization and lifecycle events."""

    async def asyncSetUp(self) -> None:
        """Create an isolated Discord client for each test."""
        self.config = Config(
            discord_token="FAKE_TOKEN",
            discord_guild_id=123,
            discord_alert_channel_id=456,
            discord_monitored_channel_ids=(789, 101),
        )

        self.client = SingintClient(self.config)
        self.addAsyncCleanup(self.client.close)

    async def test_client_type(self) -> None:
        """Ensure SINGINT inherits from Discord's client."""
        self.assertIsInstance(self.client, discord.Client)

    async def test_configuration_assignment(self) -> None:
        """Ensure the original configuration is retained."""
        self.assertIs(self.client.config, self.config)

    async def test_client_intents(self) -> None:
        """Ensure the client uses approved gateway intents."""
        self.assertEqual(
            self.client.intents.value,
            create_intents().value,
        )

    async def test_initial_state(self) -> None:
        """Ensure the client starts disconnected."""
        self.assertFalse(self.client.is_ready())

    async def test_on_ready(self) -> None:
        """Ensure client readiness is logged."""
        with self.assertLogs("singint.bot", level="INFO") as logs:
            await self.client.on_ready()

        self.assertIn("Discord client ready", logs.output[0])

    async def test_on_disconnect(self) -> None:
        """Ensure disconnection produces a warning."""
        with self.assertLogs("singint.bot", level="WARNING") as logs:
            await self.client.on_disconnect()

        self.assertIn("Discord client disconnected", logs.output[0])

    async def test_on_resumed(self) -> None:
        """Ensure session recovery is logged."""
        with self.assertLogs("singint.bot", level="INFO") as logs:
            await self.client.on_resumed()

        self.assertIn("Discord session resumed", logs.output[0])

    async def test_authorized_guild_found(self) -> None:
        """Ensure the configured server is retrieved successfully."""
        guild = Mock(spec=discord.Guild)
        guild.unavailable = False

        with patch.object(
            self.client, "get_guild", return_value=guild
        ) as get_guild:
            result = self.client._get_authorized_guild()

        self.assertIs(result, guild)
        get_guild.assert_called_once_with(self.config.discord_guild_id)

    async def test_authorized_guild_missing(self) -> None:
        """Ensure missing servers are rejected."""
        with patch.object(self.client, "get_guild", return_value=None):
            with self.assertLogs("singint.bot", level="ERROR") as logs:
                result = self.client._get_authorized_guild()

        self.assertIsNone(result)
        self.assertIn("could not be found", logs.output[0])

    async def test_authorized_guild_unavailable(self) -> None:
        """Ensure unavailable servers are rejected."""
        guild = Mock(spec=discord.Guild)
        guild.unavailable = True

        with patch.object(self.client, "get_guild", return_value=guild):
            with self.assertLogs("singint.bot", level="WARNING") as logs:
                result = self.client._get_authorized_guild()

        self.assertIsNone(result)
        self.assertIn("temporarily unavailable", logs.output[0])

    async def test_ready_verifies_authorized_guild(self) -> None:
        """Ensure readiness triggers server verification."""
        guild = Mock(spec=discord.Guild)
        guild.unavailable = False

        with patch.object(self.client, "get_guild", return_value=guild):
            with self.assertLogs("singint.bot", level="INFO") as logs:
                await self.client.on_ready()

        self.assertIn(
            "Authorized Discord server verified",
            "\n".join(logs.output),
        )

    async def test_valid_monitored_channels(self) -> None:
        """Ensure accessible text channels pass validation."""
        guild = Mock(spec=discord.Guild)
        channel = Mock(spec=discord.TextChannel)
        channel.permissions_for.return_value.view_channel = True
        guild.get_channel.return_value = channel

        result = self.client._validate_monitored_channels(guild)

        self.assertTrue(result)
        self.assertEqual(guild.get_channel.call_count, 2)
        channel.permissions_for.assert_called_with(guild.me)

    async def test_missing_monitored_channel(self) -> None:
        """Ensure missing monitoring channels are rejected."""
        guild = Mock(spec=discord.Guild)
        guild.get_channel.return_value = None

        with self.assertLogs("singint.bot", level="ERROR") as logs:
            result = self.client._validate_monitored_channels(guild)

        self.assertFalse(result)
        self.assertIn("missing or invalid", logs.output[0])

    async def test_invalid_channel_type(self) -> None:
        """Ensure unsupported channel types are rejected."""
        guild = Mock(spec=discord.Guild)
        guild.get_channel.return_value = Mock(spec=discord.VoiceChannel)

        with self.assertLogs("singint.bot", level="ERROR") as logs:
            result = self.client._validate_monitored_channels(guild)

        self.assertFalse(result)
        self.assertIn("missing or invalid", logs.output[0])

    async def test_missing_view_permission(self) -> None:
        """Ensure channels without visibility are rejected."""
        guild = Mock(spec=discord.Guild)
        channel = Mock(spec=discord.TextChannel)
        channel.permissions_for.return_value.view_channel = False
        guild.get_channel.return_value = channel

        with self.assertLogs("singint.bot", level="ERROR") as logs:
            result = self.client._validate_monitored_channels(guild)

        self.assertFalse(result)
        self.assertIn("Missing View Channel permission", logs.output[0])

    async def test_partially_accessible_channels(self) -> None:
        """Ensure every configured channel must be accessible."""
        guild = Mock(spec=discord.Guild)
        channel = Mock(spec=discord.TextChannel)
        channel.permissions_for.return_value.view_channel = True
        guild.get_channel.side_effect = [channel, None]

        with self.assertLogs("singint.bot", level="ERROR"):
            result = self.client._validate_monitored_channels(guild)

        self.assertFalse(result)

    async def test_valid_alert_channel(self) -> None:
        """Ensure a properly configured alert channel is accepted."""
        guild = Mock(spec=discord.Guild)
        channel = Mock(spec=discord.TextChannel)
        guild.get_channel.return_value = channel
        channel.permissions_for.return_value = discord.Permissions(
            view_channel=True, send_messages=True, embed_links=True
        )

        self.assertTrue(self.client._validate_alert_channel(guild))
        guild.get_channel.assert_called_once_with(
            self.config.discord_alert_channel_id
        )
        channel.permissions_for.assert_called_once_with(guild.me)

    async def test_missing_alert_channel(self) -> None:
        """Ensure a missing alert channel is rejected."""
        guild = Mock(spec=discord.Guild)
        guild.get_channel.return_value = None

        with self.assertLogs("singint.bot", level="ERROR"):
            self.assertFalse(self.client._validate_alert_channel(guild))

    async def test_invalid_alert_channel_type(self) -> None:
        """Ensure unsupported alert channel types are rejected."""
        guild = Mock(spec=discord.Guild)
        guild.get_channel.return_value = Mock(spec=discord.VoiceChannel)

        with self.assertLogs("singint.bot", level="ERROR"):
            self.assertFalse(self.client._validate_alert_channel(guild))

    async def test_missing_alert_permissions(self) -> None:
        """Ensure every required alert permission is enforced."""
        for permission in ("view_channel", "send_messages", "embed_links"):
            with self.subTest(permission=permission):
                guild = Mock(spec=discord.Guild)
                channel = Mock(spec=discord.TextChannel)
                guild.get_channel.return_value = channel
                permissions = discord.Permissions(
                    view_channel=True, send_messages=True, embed_links=True
                )
                setattr(permissions, permission, False)
                channel.permissions_for.return_value = permissions

                with self.assertLogs("singint.bot", level="ERROR"):
                    self.assertFalse(self.client._validate_alert_channel(guild))

    async def test_alert_channel_cannot_be_monitored(self) -> None:
        """Ensure the alert channel cannot monitor itself."""
        guild = Mock(spec=discord.Guild)
        self.client.config = replace(
            self.config,
            discord_monitored_channel_ids=(self.config.discord_alert_channel_id,),
        )

        with self.assertLogs("singint.bot", level="ERROR") as logs:
            self.assertFalse(self.client._validate_alert_channel(guild))

        self.assertIn("cannot be monitored", logs.output[0])
        guild.get_channel.assert_not_called()

    def _create_test_message(self) -> Mock:
        """Create an eligible human message in a monitored channel."""
        message = Mock(spec=discord.Message)
        message.id = 1001
        message.created_at = datetime.now(UTC)
        message.guild = Mock(spec=discord.Guild)
        message.guild.id = self.config.discord_guild_id
        message.channel = Mock(spec=discord.TextChannel)
        message.channel.id = self.config.discord_monitored_channel_ids[0]
        message.author = Mock(spec=discord.Member)
        message.author.id = 3001
        message.author.bot = False
        message.webhook_id = None
        message.content = "This is a test message."
        return message

    async def test_eligible_message(self) -> None:
        """Accept human messages in each monitored channel."""
        self.client.monitoring_ready = True
        for channel_id in self.config.discord_monitored_channel_ids:
            with self.subTest(channel_id=channel_id):
                message = self._create_test_message()
                message.channel.id = channel_id
                self.assertTrue(self.client._should_process_message(message))

    async def test_monitoring_not_ready(self) -> None:
        """Reject messages before startup validation succeeds."""
        message = self._create_test_message()
        self.assertFalse(self.client._should_process_message(message))

    async def test_direct_message_ignored(self) -> None:
        """Ignore private messages."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.guild = None
        self.assertFalse(self.client._should_process_message(message))

    async def test_unauthorized_server_ignored(self) -> None:
        """Ignore messages from other servers."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.guild.id = 999
        self.assertFalse(self.client._should_process_message(message))

    async def test_unauthorized_channel_ignored(self) -> None:
        """Ignore unmonitored channels."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.channel.id = 999
        self.assertFalse(self.client._should_process_message(message))

    async def test_alert_channel_ignored(self) -> None:
        """Exclude the alert channel even if accidentally allowlisted."""
        self.client.monitoring_ready = True
        self.client.config = replace(
            self.config,
            discord_monitored_channel_ids=(self.config.discord_alert_channel_id,),
        )
        message = self._create_test_message()
        message.channel.id = self.config.discord_alert_channel_id
        self.assertFalse(self.client._should_process_message(message))

    async def test_bot_message_ignored(self) -> None:
        """Ignore bot-generated messages."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.author.bot = True
        self.assertFalse(self.client._should_process_message(message))

    async def test_webhook_message_ignored(self) -> None:
        """Ignore webhook messages independently of the bot flag."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.webhook_id = 987654321
        self.assertFalse(self.client._should_process_message(message))

    async def test_empty_messages_ignored(self) -> None:
        """Ignore empty and whitespace-only messages."""
        self.client.monitoring_ready = True
        for content in ("", "   ", "\n", "\t"):
            with self.subTest(content=content):
                message = self._create_test_message()
                message.content = content
                self.assertFalse(self.client._should_process_message(message))

    async def test_disconnect_disables_monitoring(self) -> None:
        """Ensure disconnection immediately suspends monitoring."""
        self.client.monitoring_ready = True

        with self.assertLogs("singint.bot", level="WARNING"):
            await self.client.on_disconnect()

        self.assertFalse(self.client.monitoring_ready)

    async def test_successful_readiness_refresh(self) -> None:
        """Enable monitoring when both channel checks pass."""
        guild = Mock(spec=discord.Guild)
        with (
            patch.object(self.client, "_get_authorized_guild", return_value=guild),
            patch.object(
                self.client, "_validate_monitored_channels", return_value=True
            ) as check_monitored,
            patch.object(
                self.client, "_validate_alert_channel", return_value=True
            ) as check_alert,
        ):
            self.client._refresh_monitoring_readiness()

        check_monitored.assert_called_once_with(guild)
        check_alert.assert_called_once_with(guild)
        self.assertTrue(self.client.monitoring_ready)

    async def test_missing_guild_disables_monitoring(self) -> None:
        """Suspend monitoring when the configured server is unavailable."""
        self.client.monitoring_ready = True

        with patch.object(self.client, "_get_authorized_guild", return_value=None):
            self.client._refresh_monitoring_readiness()

        self.assertFalse(self.client.monitoring_ready)

    async def test_failed_channel_revalidation(self) -> None:
        """Suspend monitoring if either channel check fails."""
        for monitored_ok, alert_ok in ((False, True), (True, False)):
            with self.subTest(monitored_ok=monitored_ok, alert_ok=alert_ok):
                self.client.monitoring_ready = True
                with (
                    patch.object(self.client, "_get_authorized_guild"),
                    patch.object(
                        self.client, "_validate_monitored_channels",
                        return_value=monitored_ok,
                    ),
                    patch.object(
                        self.client, "_validate_alert_channel", return_value=alert_ok
                    ),
                ):
                    self.client._refresh_monitoring_readiness()

                self.assertFalse(self.client.monitoring_ready)

    async def test_resume_triggers_revalidation(self) -> None:
        """Ensure session recovery triggers access validation."""
        with patch.object(self.client, "_refresh_monitoring_readiness") as refresh:
            await self.client.on_resumed()

        refresh.assert_called_once_with()

    def _create_test_channel(self, channel_id: int) -> Mock:
        """Create a simulated text channel in the authorized server."""
        channel = Mock(spec=discord.TextChannel)
        channel.id = channel_id
        channel.guild = Mock(spec=discord.Guild)
        channel.guild.id = self.config.discord_guild_id
        return channel

    async def test_configured_channel_update(self) -> None:
        """Revalidate changes to the alert channel and every monitored channel."""
        for channel_id in (
            self.config.discord_alert_channel_id,
            *self.config.discord_monitored_channel_ids,
        ):
            with self.subTest(channel_id=channel_id):
                channel = self._create_test_channel(channel_id)
                with (
                    patch.object(self.client, "is_ready", return_value=True),
                    patch.object(
                        self.client, "_refresh_monitoring_readiness"
                    ) as refresh,
                ):
                    await self.client.on_guild_channel_update(channel, channel)

                refresh.assert_called_once_with()

    async def test_unrelated_channel_update(self) -> None:
        """Ignore changes to channels outside the configuration."""
        channel = self._create_test_channel(999)
        with (
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(self.client, "_refresh_monitoring_readiness") as refresh,
        ):
            await self.client.on_guild_channel_update(channel, channel)

        refresh.assert_not_called()

    async def test_unauthorized_server_update(self) -> None:
        """Ignore channel updates from other servers."""
        channel = self._create_test_channel(self.config.discord_monitored_channel_ids[0])
        channel.guild.id = 999
        with (
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(self.client, "_refresh_monitoring_readiness") as refresh,
        ):
            await self.client.on_guild_channel_update(channel, channel)

        refresh.assert_not_called()

    async def test_channel_update_before_ready(self) -> None:
        """Prevent channel updates from bypassing startup validation."""
        channel = self._create_test_channel(self.config.discord_monitored_channel_ids[0])
        with (
            patch.object(self.client, "is_ready", return_value=False),
            patch.object(self.client, "_refresh_monitoring_readiness") as refresh,
        ):
            await self.client.on_guild_channel_update(channel, channel)

        refresh.assert_not_called()

    async def test_configured_channel_deletion(self) -> None:
        """Suspend monitoring if any configured channel is deleted."""
        for channel_id in (
            self.config.discord_alert_channel_id,
            *self.config.discord_monitored_channel_ids,
        ):
            with self.subTest(channel_id=channel_id):
                self.client.monitoring_ready = True
                channel = self._create_test_channel(channel_id)
                with self.assertLogs("singint.bot", level="ERROR"):
                    await self.client.on_guild_channel_delete(channel)

                self.assertFalse(self.client.monitoring_ready)

    async def test_unrelated_channel_deletion(self) -> None:
        """Keep monitoring when an unrelated channel is deleted."""
        self.client.monitoring_ready = True
        channel = self._create_test_channel(999)

        await self.client.on_guild_channel_delete(channel)

        self.assertTrue(self.client.monitoring_ready)

    async def test_unauthorized_server_deletion(self) -> None:
        """Ignore channel deletions from other servers."""
        self.client.monitoring_ready = True
        channel = self._create_test_channel(self.config.discord_monitored_channel_ids[0])
        channel.guild.id = 999

        await self.client.on_guild_channel_delete(channel)

        self.assertTrue(self.client.monitoring_ready)

    async def test_role_permission_changes(self) -> None:
        """Revalidate permission grants and revocations, even while suspended."""
        before = Mock(spec=discord.Role)
        after = Mock(spec=discord.Role)
        before.guild = after.guild = Mock(spec=discord.Guild)
        after.guild.id = self.config.discord_guild_id
        for granted in (True, False):
            with self.subTest(granted=granted):
                self.client.monitoring_ready = not granted
                before.permissions = discord.Permissions(view_channel=not granted)
                after.permissions = discord.Permissions(view_channel=granted)
                with (
                    patch.object(self.client, "is_ready", return_value=True),
                    patch.object(
                        self.client, "_refresh_monitoring_readiness"
                    ) as refresh,
                ):
                    await self.client.on_guild_role_update(before, after)
                    refresh.assert_called_once_with()

    async def test_cosmetic_role_update(self) -> None:
        """Ignore role edits that leave permissions unchanged."""
        before = Mock(spec=discord.Role)
        after = Mock(spec=discord.Role)
        before.guild = after.guild = Mock(spec=discord.Guild)
        after.guild.id = self.config.discord_guild_id
        before.permissions = discord.Permissions.none()
        after.permissions = discord.Permissions.none()
        with (
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(self.client, "_refresh_monitoring_readiness") as refresh,
        ):
            await self.client.on_guild_role_update(before, after)
            refresh.assert_not_called()

    async def test_role_deletion(self) -> None:
        """Revalidate after role deletion in the configured server."""
        role = Mock(spec=discord.Role)
        role.guild.id = self.config.discord_guild_id
        with (
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(self.client, "_refresh_monitoring_readiness") as refresh,
        ):
            await self.client.on_guild_role_delete(role)
            refresh.assert_called_once_with()

    async def test_role_events_outside_authorized_session(self) -> None:
        """Ignore other servers and events before client readiness."""
        for guild_id, ready in ((999, True), (self.config.discord_guild_id, False)):
            with self.subTest(guild_id=guild_id, ready=ready):
                before = Mock(spec=discord.Role)
                after = Mock(spec=discord.Role)
                before.guild = after.guild = Mock(spec=discord.Guild)
                after.guild.id = guild_id
                before.permissions = discord.Permissions.none()
                after.permissions = discord.Permissions(view_channel=True)
                with (
                    patch.object(self.client, "is_ready", return_value=ready),
                    patch.object(
                        self.client, "_refresh_monitoring_readiness"
                    ) as refresh,
                ):
                    await self.client.on_guild_role_update(before, after)
                    await self.client.on_guild_role_delete(after)
                    refresh.assert_not_called()

    def _create_test_member(
        self,
        member_id: int,
        role_ids: tuple[int, ...],
    ) -> Mock:
        """Create a simulated Discord member with assigned roles."""
        member = Mock(spec=discord.Member)
        member.id = member_id
        member.guild = Mock(spec=discord.Guild)
        member.guild.id = self.config.discord_guild_id
        member.roles = [Mock(id=role_id) for role_id in role_ids]

        return member

    async def test_bot_role_assignment_changes(self) -> None:
        """Ensure role additions and removals trigger validation."""
        for old_roles, new_roles in (
            ((1,), (1, 2)),
            ((1, 2), (1,)),
        ):
            with self.subTest(old_roles=old_roles, new_roles=new_roles):
                before = self._create_test_member(100, old_roles)
                after = self._create_test_member(100, new_roles)

                with (
                    patch.object(
                        type(self.client), "user", Mock(id=100)
                    ),
                    patch.object(self.client, "is_ready", return_value=True),
                    patch.object(
                        self.client, "_refresh_monitoring_readiness"
                    ) as refresh,
                ):
                    await self.client.on_member_update(before, after)

                refresh.assert_called_once_with()

    async def test_other_member_update_ignored(self) -> None:
        """Ensure unrelated member changes are ignored."""
        before = self._create_test_member(200, (1,))
        after = self._create_test_member(200, (1, 2))

        with (
            patch.object(type(self.client), "user", Mock(id=100)),
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(
                self.client, "_refresh_monitoring_readiness"
            ) as refresh,
        ):
            await self.client.on_member_update(before, after)

        refresh.assert_not_called()

    async def test_unchanged_bot_roles_ignored(self) -> None:
        """Ensure unchanged role assignments are ignored."""
        before = self._create_test_member(100, (1, 2))
        after = self._create_test_member(100, (1, 2))

        with (
            patch.object(type(self.client), "user", Mock(id=100)),
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(
                self.client, "_refresh_monitoring_readiness"
            ) as refresh,
        ):
            await self.client.on_member_update(before, after)

        refresh.assert_not_called()

    async def test_unauthorized_member_update(self) -> None:
        """Ensure other servers cannot trigger role validation."""
        before = self._create_test_member(100, (1,))
        after = self._create_test_member(100, (1, 2))
        before.guild.id = 999
        after.guild.id = 999

        with (
            patch.object(type(self.client), "user", Mock(id=100)),
            patch.object(self.client, "is_ready", return_value=True),
            patch.object(
                self.client, "_refresh_monitoring_readiness"
            ) as refresh,
        ):
            await self.client.on_member_update(before, after)

        refresh.assert_not_called()

    async def test_on_message_logs_only_channel(self) -> None:
        """Log one diagnostic without exposing the message or author."""
        self.client.monitoring_ready = True
        message = self._create_test_message()

        with self.assertLogs("singint.bot", level="DEBUG") as logs:
            await self.client.on_message(message)

        self.assertEqual(
            logs.output,
            [f"DEBUG:singint.bot:Eligible message received in channel {message.channel.id}"],
        )

    async def test_live_standalone_detection(self) -> None:
        """Use the development catalog without exposing message text or user IDs."""
        await self.client.setup_hook()
        self.enterContext(patch.object(self.client, "_send_alert"))
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.content = "Silver lanterns cross the sky"
        with self.assertLogs("singint.bot", level="INFO") as logs:
            await self.client.on_message(message)

        self.assertEqual(len(logs.output), 2)
        entry = logs.output[0]
        self.assertIn("type=standalone", entry)
        self.assertIn("song=Silver Lanterns", entry)
        self.assertIn("similarity=100.00", entry)
        self.assertNotIn(message.content.lower(), entry.lower())
        self.assertNotIn(str(message.author.id), entry)
        message.channel.send.assert_not_called()

    async def test_live_fragments(self) -> None:
        """Distinguish one author from two qualifying participants."""
        await self.client.setup_hook()
        self.enterContext(patch.object(self.client, "_send_alert"))
        self.client.monitoring_ready = True
        for author, kind, count in ((3001, "fragmented", 1), (3002, "collaborative", 2)):
            with self.subTest(kind=kind):
                self.client.pipeline.clear()
                first = self._create_test_message()
                first.content = "Silver lanterns"
                second = self._create_test_message()
                second.id = 1002
                second.author.id = author
                second.content = "cross the sky"
                with self.assertNoLogs("singint.bot", level="INFO"):
                    await self.client.on_message(first)
                with self.assertLogs("singint.bot", level="INFO") as logs:
                    await self.client.on_message(second)
                detections = [line for line in logs.output if "Potential singing detected" in line]
                self.assertEqual(len(detections), 1)
                self.assertIn(f"type={kind}", detections[0])
                self.assertIn(f"participants={count}", detections[0])

    async def test_live_filter_before_pipeline(self) -> None:
        """Keep suspended, unauthorized and non-text messages out of context."""
        self.client.pipeline = Mock()
        message = self._create_test_message()
        await self.client.on_message(message)
        self.client.monitoring_ready = True
        message.author.bot = True
        await self.client.on_message(message)
        message.author.bot = False
        message.content = "🎶!!!"
        await self.client.on_message(message)
        self.client.pipeline.process_message.assert_not_called()

    async def test_on_message_ignores_alert_channel(self) -> None:
        """Keep alert-channel messages out of diagnostic logs."""
        self.client.monitoring_ready = True
        message = self._create_test_message()
        message.channel.id = self.config.discord_alert_channel_id

        with self.assertNoLogs("singint.bot", level="DEBUG"):
            await self.client.on_message(message)


if __name__ == "__main__":
    unittest.main()
