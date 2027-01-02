"""Tests for completed detection evidence boundaries."""

import unittest
from datetime import datetime, timedelta, timezone

from singint.detection.context import ContextBuffer
from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


class TestContextBoundaries(unittest.TestCase):
    """Verify completed evidence isolation and expiration."""

    def setUp(self) -> None:
        self.buffer = ContextBuffer(2001, DetectionPolicy())
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def send(self, message_id: int, text: str, seconds: int = 0) -> bool:
        """Insert a simulated message at a controlled timestamp."""
        timestamp = self.now + timedelta(seconds=seconds)

        message = ContextMessage(
            message_id=message_id,
            channel_id=2001,
            author_id=3001,
            timestamp=timestamp,
            text=text,
        )

        return self.buffer.add(message, timestamp)

    def test_empty_boundary(self) -> None:
        self.buffer.mark_completed()
        self.assertEqual(self.buffer.active_snapshot(self.now), ())

    def test_initial_active_snapshot(self) -> None:
        self.send(1001, "Hello")
        self.assertEqual(
            self.buffer.active_snapshot(self.now),
            self.buffer.snapshot(self.now),
        )

    def test_completed_messages_excluded(self) -> None:
        self.send(1001, "Silver lanterns")
        self.send(1002, "cross the sky")
        self.buffer.mark_completed()
        self.assertEqual(self.buffer.active_snapshot(self.now), ())

    def test_history_retained(self) -> None:
        self.send(1001, "Hello")
        self.buffer.mark_completed()
        self.assertEqual(len(self.buffer.snapshot(self.now)), 1)

    def test_new_messages_active(self) -> None:
        self.send(1001, "Hello")
        self.buffer.mark_completed()
        self.send(1002, "yay")
        self.send(1003, "ty")

        active = self.buffer.active_snapshot(self.now)

        self.assertEqual(
            tuple(message.text for message in active),
            ("yay", "ty"),
        )

    def test_duplicate_still_rejected(self) -> None:
        self.send(1001, "Hello")
        self.buffer.mark_completed()
        self.assertFalse(self.send(1001, "Hello"))

    def test_multiple_boundaries(self) -> None:
        self.send(1001, "First")
        self.buffer.mark_completed()
        self.send(1002, "Second")
        self.buffer.mark_completed()
        self.send(1003, "Third")

        active = self.buffer.active_snapshot(self.now)

        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].text, "third")

    def test_boundary_expiration(self) -> None:
        self.send(1001, "First", 0)
        self.buffer.mark_completed()
        self.send(1002, "Second", 5)

        active = self.buffer.active_snapshot(
            self.now + timedelta(seconds=31)
        )

        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].text, "second")

    def test_clear_resets_boundary(self) -> None:
        self.send(1001, "First")
        self.buffer.mark_completed()
        self.buffer.clear()
        self.send(1001, "Second")

        active = self.buffer.active_snapshot(self.now)

        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].text, "second")

    def test_repeated_completion(self) -> None:
        self.send(1001, "Hello")
        self.buffer.mark_completed()
        self.buffer.mark_completed()
        self.assertEqual(self.buffer.active_snapshot(self.now), ())


if __name__ == "__main__":
    unittest.main()