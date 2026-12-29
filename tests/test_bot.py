"""Tests for SINGINT Discord integration."""

import unittest
from dataclasses import replace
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


if __name__ == "__main__":
    unittest.main()
