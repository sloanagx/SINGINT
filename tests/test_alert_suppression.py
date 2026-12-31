"""Offline checks for moderation alert delivery and suppression."""

import asyncio
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from singint.alert_policy import AlertPolicy
from singint.alert_suppression import AlertDecision, AlertSuppressionManager
from singint.detection.models import LyricCandidate, MatchResult, Song
from singint.detection.pipeline import DetectionResult, DetectionType


class TestAlertSuppression(unittest.IsolatedAsyncioTestCase):
    """Exercise the real manager with a controlled clock and fake delivery."""

    def setUp(self) -> None:
        self.now = 0.0
        self.manager = self._manager()
        self.send = AsyncMock()
        song = Song("Silver Lanterns", "Example Artist", "dev-001")
        self.result = DetectionResult(
            match=MatchResult(LyricCandidate(song, "private text"), 99.0),
            detection_type=DetectionType.COLLABORATIVE,
            channel_id=2001,
            message_ids=(1001, 1002),
            participant_ids=frozenset({3001, 3002}),
        )
        self.other = replace(self.result, message_ids=(1003, 1004))

    def _manager(self, **settings) -> AlertSuppressionManager:
        return AlertSuppressionManager(AlertPolicy(**settings), clock=lambda: self.now)

    def _with_song(self, song: Song) -> DetectionResult:
        candidate = replace(self.result.match.candidate, song=song)
        return replace(self.result, match=replace(self.result.match, candidate=candidate))

    async def test_checks_do_not_record_delivery(self) -> None:
        self.assertIs(self.manager.check(self.result), AlertDecision.ALLOW)
        decision = await self.manager.deliver(self.result, self.send)
        self.assertIs(decision, AlertDecision.ALLOW)
        self.send.assert_awaited_once_with()

    async def test_duplicate_ignores_message_order(self) -> None:
        await self.manager.deliver(self.result, self.send)
        reversed_ids = replace(self.result, message_ids=(1002, 1001))
        decision = await self.manager.deliver(reversed_ids, self.send)
        self.assertIs(decision, AlertDecision.DUPLICATE)
        self.send.assert_awaited_once()

    async def test_duplicate_boundary(self) -> None:
        await self.manager.deliver(self.result, self.send)
        self.now = 299.99
        self.assertIs(self.manager.check(self.result), AlertDecision.DUPLICATE)
        self.now = 300
        self.assertIs(self.manager.check(self.result), AlertDecision.ALLOW)
        self.assertFalse(self.manager._records)

    async def test_cooldown_not_extended_by_suppression(self) -> None:
        await self.manager.deliver(self.result, self.send)
        self.now = 29.99
        decision = await self.manager.deliver(self.other, self.send)
        self.assertIs(decision, AlertDecision.SONG_COOLDOWN)
        self.send.assert_awaited_once()
        self.now = 30
        self.assertIs(self.manager.check(self.other), AlertDecision.ALLOW)

    async def test_older_duplicate_precedes_newer_cooldown(self) -> None:
        await self.manager.deliver(self.result, self.send)
        self.now = 31
        await self.manager.deliver(self.other, self.send)
        self.assertIs(self.manager.check(self.result), AlertDecision.DUPLICATE)

    async def test_independent_channels(self) -> None:
        await self.manager.deliver(self.result, self.send)
        other = replace(self.result, channel_id=2002)
        self.assertIs(self.manager.check(other), AlertDecision.ALLOW)

    async def test_catalog_identity(self) -> None:
        await self.manager.deliver(self.result, self.send)
        other = self._with_song(Song("Silver Lanterns", "Example Artist", "dev-002"))
        renamed = self._with_song(Song("New title", "Artist", "dev-001"))
        self.assertIs(self.manager.check(other), AlertDecision.ALLOW)
        self.assertIs(self.manager.check(renamed), AlertDecision.DUPLICATE)

    async def test_fallback_song_identity(self) -> None:
        first = self._with_song(Song("Title", "Artist"))
        await self.manager.deliver(first, self.send)
        other = self._with_song(Song("Title", "Other"))
        self.assertIs(self.manager.check(first), AlertDecision.DUPLICATE)
        self.assertIs(self.manager.check(other), AlertDecision.ALLOW)

    async def test_zero_cooldown_keeps_duplicate_protection(self) -> None:
        manager = self._manager(song_cooldown_seconds=0)
        await manager.deliver(self.result, self.send)
        self.assertIs(manager.check(self.other), AlertDecision.ALLOW)
        self.assertIs(manager.check(self.result), AlertDecision.DUPLICATE)

    async def test_longer_cooldown_survives_duplicate_expiration(self) -> None:
        manager = self._manager(duplicate_window_seconds=5)
        await manager.deliver(self.result, self.send)
        self.now = 5
        self.assertIs(manager.check(self.result), AlertDecision.SONG_COOLDOWN)
        self.now = 30
        self.assertIs(manager.check(self.result), AlertDecision.ALLOW)

    async def test_failed_delivery_allows_retry(self) -> None:
        with self.assertRaises(OSError):
            await self.manager.deliver(self.result, AsyncMock(side_effect=OSError))
        await self.manager.deliver(self.result, self.send)
        self.send.assert_awaited_once()

    async def test_concurrent_duplicate_sent_once(self) -> None:
        async def slow_send():
            await asyncio.sleep(0)

        send = AsyncMock(side_effect=slow_send)
        decisions = await asyncio.gather(
            self.manager.deliver(self.result, send),
            self.manager.deliver(self.result, send),
        )
        self.assertCountEqual(decisions, [AlertDecision.ALLOW, AlertDecision.DUPLICATE])
        send.assert_awaited_once()

    async def test_oldest_record_evicted_at_capacity(self) -> None:
        manager = self._manager(max_alert_records=1, song_cooldown_seconds=0)
        await manager.deliver(self.result, self.send)
        await manager.deliver(self.other, self.send)
        self.assertIs(manager.check(self.result), AlertDecision.ALLOW)
        self.assertIs(manager.check(self.other), AlertDecision.DUPLICATE)

    async def test_record_excludes_reference_text_and_participants(self) -> None:
        await self.manager.deliver(self.result, self.send)
        record = repr(self.manager._records[0])
        self.assertNotIn("private text", record)
        self.assertNotIn("3001", record)


if __name__ == "__main__":
    unittest.main()
