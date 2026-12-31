"""Integration tests for SINGINT's detection pipeline."""

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from singint.detection.catalog import load_catalog
from singint.detection.engine import DetectionEngine
from singint.detection.models import ContextMessage
from singint.detection.pipeline import (
    DetectionPipeline,
    DetectionResult,
    DetectionType,
)


class TestDetectionPipeline(unittest.TestCase):
    """Verify end-to-end message detection behavior."""

    @classmethod
    def setUpClass(cls) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "development"
            / "catalog.json"
        )

        cls.catalog = load_catalog(path)

    def setUp(self) -> None:
        self.engine = DetectionEngine(self.catalog)
        self.pipeline = DetectionPipeline(self.engine, (2001, 2002))
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def _send(
        self,
        text: str,
        author_id: int = 3001,
        message_id: int = 1001,
        channel_id: int = 2001,
        seconds: int = 0,
    ) -> tuple[DetectionResult, ...]:
        """Simulate an incoming Discord message."""
        timestamp = self.now + timedelta(seconds=seconds)

        message = ContextMessage(
            message_id=message_id,
            channel_id=channel_id,
            author_id=author_id,
            timestamp=timestamp,
            text=text,
        )

        return self.pipeline.process_message(message, timestamp)

    def test_standalone_detection(self) -> None:
        results = self._send("Silver lanterns cross the sky")

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].detection_type,
            DetectionType.STANDALONE,
        )

    def test_fragmented_detection(self) -> None:
        self._send("Silver lanterns")

        results = self._send(
            "Cross the sky", message_id=1002, seconds=2
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].detection_type,
            DetectionType.FRAGMENTED,
        )

    def test_collaborative_detection(self) -> None:
        self._send("Silver lanterns")

        results = self._send(
            "Cross the sky",
            author_id=3002,
            message_id=1002,
            seconds=2,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].detection_type,
            DetectionType.COLLABORATIVE,
        )
        self.assertEqual(
            results[0].participant_ids,
            frozenset({3001, 3002}),
        )

    def test_innocent_bystander_exclusion(self) -> None:
        self._send("Hey", author_id=3003)

        self._send(
            "Silver lanterns",
            message_id=1002,
            seconds=1,
        )

        results = self._send(
            "Cross the sky",
            author_id=3002,
            message_id=1003,
            seconds=2,
        )

        self.assertEqual(len(results), 1)
        self.assertNotIn(3003, results[0].participant_ids)
        self.assertEqual(results[0].message_ids, (1002, 1003))

    def test_common_phrase_suppressed(self) -> None:
        results = self._send("What are we doing tomorrow?")

        self.assertEqual(results, ())

    def test_unrelated_conversation(self) -> None:
        results = self._send("Anyone interested in playing tonight?")

        self.assertEqual(results, ())

    def test_unauthorized_channel_rejected(self) -> None:
        results = self._send(
            "Silver lanterns cross the sky",
            channel_id=9999,
        )

        self.assertEqual(results, ())

    def test_cross_channel_isolation(self) -> None:
        self._send("Silver lanterns", channel_id=2001)

        results = self._send(
            "Cross the sky",
            channel_id=2002,
            message_id=1002,
            seconds=1,
        )

        self.assertEqual(results, ())

    def test_duplicate_message_rejected(self) -> None:
        first = self._send("Silver lanterns cross the sky")
        second = self._send("Silver lanterns cross the sky")

        self.assertEqual(len(first), 1)
        self.assertEqual(second, ())

    def test_expired_context(self) -> None:
        self._send("Silver lanterns")

        self.pipeline.expire(
            self.now + timedelta(seconds=31)
        )

        results = self._send(
            "Cross the sky",
            message_id=1002,
            seconds=32,
        )

        self.assertEqual(results, ())

    def test_cleared_context(self) -> None:
        self._send("Silver lanterns")
        self.pipeline.clear()

        results = self._send(
            "Cross the sky",
            message_id=1002,
            seconds=1,
        )

        self.assertEqual(results, ())

    def test_detection_metadata(self) -> None:
        results = self._send("Silver lanterns cross the sky")
        result = results[0]

        self.assertIsInstance(result, DetectionResult)
        self.assertEqual(result.channel_id, 2001)
        self.assertEqual(result.message_ids, (1001,))
        self.assertEqual(result.match.score, 100.0)
        self.assertEqual(
            result.match.candidate.song.song_id,
            "dev-001",
        )