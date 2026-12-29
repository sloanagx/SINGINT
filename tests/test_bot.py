"""Tests for SINGINT Discord integration."""

import unittest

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


if __name__ == "__main__":
    unittest.main()