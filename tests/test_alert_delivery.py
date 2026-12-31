"""Exercise Discord alert delivery without network access."""

import asyncio
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

import discord

from singint.bot import SingintClient
from singint.config import Config


class TestAlertDelivery(unittest.IsolatedAsyncioTestCase):
    """Run incoming messages through the catalog and mocked Discord channels."""

    async def asyncSetUp(self) -> None:
        self.client = SingintClient(Config("fake", 123, 456, (789,)))
        self.addAsyncCleanup(self.client.close)
        await self.client.setup_hook()
        self.client.monitoring_ready = True
        self.guild = Mock(spec=discord.Guild, id=123, unavailable=False)
        self.source = Mock(spec=discord.TextChannel, id=789, guild=self.guild)
        self.target = Mock(spec=discord.TextChannel, id=456, guild=self.guild)
        self.guild.get_channel.side_effect = {789: self.source, 456: self.target}.get
        self.enterContext(patch.object(self.client, "get_guild", return_value=self.guild))
        for channel in (self.source, self.target):
            channel.permissions_for.return_value = discord.Permissions.all()
            channel.send = AsyncMock()

    async def receive(self, message_id=1001, text="Silver lanterns cross the sky"):
        message = Mock(
            spec=discord.Message, id=message_id, guild=self.guild,
            channel=self.source, author=Mock(id=3001, bot=False),
            content=text, webhook_id=None, created_at=datetime.now(UTC),
        )
        await self.client.on_message(message)

    async def test_test_mode_delivery(self):
        await self.receive()
        self.source.send.assert_not_awaited()
        self.target.send.assert_awaited_once()
        kwargs = self.target.send.await_args.kwargs
        self.assertEqual(set(kwargs), {"embed", "allowed_mentions"})
        self.assertEqual(kwargs["allowed_mentions"].to_dict(), discord.AllowedMentions.none().to_dict())
        self.assertIn("[TEST MODE]", kwargs["embed"].title)
        self.assertIn("/123/789/1001", str(kwargs["embed"].to_dict()))

    async def test_production_label(self):
        self.client.config = replace(self.client.config, test_mode=False)
        await self.receive()
        self.assertNotIn("[TEST MODE]", self.target.send.await_args.kwargs["embed"].title)

    async def test_ordinary_message(self):
        await self.receive(text="Anyone want to play a game?")
        self.target.send.assert_not_awaited()

    async def test_suppression(self):
        await self.receive()
        self.client.pipeline.clear()
        with self.assertLogs("singint.bot", level="DEBUG") as logs:
            await self.receive()
            await self.receive(1002)
        self.assertIn("duplicate", str(logs.output))
        self.assertIn("song_cooldown", str(logs.output))
        self.target.send.assert_awaited_once()

    async def test_destination_permissions(self):
        for index, permission in enumerate(("view_channel", "send_messages", "embed_links")):
            with self.subTest(permission=permission):
                perms = discord.Permissions.all()
                setattr(perms, permission, False)
                self.target.permissions_for.return_value = perms
                with self.assertLogs("singint.bot", level="ERROR"):
                    await self.receive(1001 + index)
        self.target.send.assert_not_awaited()

    async def test_revoked_source_access(self):
        self.source.permissions_for.return_value = discord.Permissions.none()
        with self.assertLogs("singint.bot", level="ERROR"):
            await self.receive()
        self.target.send.assert_not_awaited()

    async def test_wrong_destination(self):
        self.target.id = 999
        with self.assertLogs("singint.bot", level="ERROR"):
            await self.receive()
        self.target.send.assert_not_awaited()

    async def test_wrong_destination_guild(self):
        self.target.guild = Mock(id=999)
        with self.assertLogs("singint.bot", level="ERROR"):
            await self.receive()
        self.target.send.assert_not_awaited()

    async def test_failed_sends_allow_retry_without_logging_payload(self):
        response = Mock(status=403, reason="Forbidden")
        self.target.send.side_effect = [
            discord.Forbidden(response, "private payload"),
            ConnectionError("private payload"),
            None,
        ]
        with self.assertLogs("singint.bot", level="INFO") as logs:
            for _ in range(3):
                self.client.pipeline.clear()
                await self.receive()
        self.assertEqual(self.target.send.await_count, 3)
        self.assertNotIn("private payload", str(logs.output))
        self.assertNotIn("Silver lanterns cross the sky", str(logs.output))
        self.assertIn("Moderation alert delivered", str(logs.output))

    async def test_disconnect_cancels_pending_delivery(self):
        started = asyncio.Event()

        async def blocked(**kwargs):
            started.set()
            await asyncio.Event().wait()

        self.target.send.side_effect = blocked
        pending = asyncio.create_task(self.receive())
        await asyncio.wait_for(started.wait(), timeout=2)
        with self.assertLogs("singint.bot", level="WARNING"):
            await self.client.on_disconnect()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertFalse(self.client._pending_alerts)
        self.assertFalse(self.client.monitoring_ready)
        self.client.monitoring_ready = True
        self.target.send.side_effect = None
        await self.receive()
        self.assertEqual(self.target.send.await_count, 2)

    async def test_shutdown_disables_delivery(self):
        await self.client.close()
        await self.receive()
        self.target.send.assert_not_awaited()
