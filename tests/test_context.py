"""Tests for SINGINT contextual message buffering."""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from singint.detection.context import ContextBuffer
from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


class TestContextBuffer(unittest.TestCase):
    """Verify message retention, expiration and isolation."""

    def setUp(self) -> None:
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.policy = DetectionPolicy()
        self.buffer = ContextBuffer(2001, self.policy)

        self.message = ContextMessage(
            message_id=1001,
            channel_id=2001,
            author_id=3001,
            timestamp=self.now,
            text="Example message",
        )

    def test_initial_buffer_empty(self) -> None:
        self.assertEqual(self.buffer.snapshot(self.now), ())

    def test_valid_message_accepted(self) -> None:
        self.assertTrue(self.buffer.add(self.message, self.now))
        self.assertEqual(self.buffer.snapshot(self.now), (self.message,))

    def test_invalid_channel_id(self) -> None:
        with self.assertRaises(ValueError):
            ContextBuffer(0, self.policy)

    def test_wrong_channel_rejected(self) -> None:
        message = replace(self.message, channel_id=9999)

        self.assertFalse(self.buffer.add(message, self.now))
        self.assertEqual(self.buffer.snapshot(self.now), ())

    def test_duplicate_message_rejected(self) -> None:
        self.buffer.add(self.message, self.now)

        self.assertFalse(self.buffer.add(self.message, self.now))
        self.assertEqual(len(self.buffer.snapshot(self.now)), 1)

    def test_expired_message_rejected(self) -> None:
        message = replace(
            self.message,
            timestamp=self.now - timedelta(seconds=31),
        )

        self.assertFalse(self.buffer.add(message, self.now))

    def test_future_message_rejected(self) -> None:
        message = replace(
            self.message,
            timestamp=self.now + timedelta(seconds=1),
        )

        self.assertFalse(self.buffer.add(message, self.now))

    def test_expiration_boundary(self) -> None:
        self.buffer.add(self.message, self.now)

        before = self.now + timedelta(seconds=29)
        boundary = self.now + timedelta(seconds=30)

        self.assertEqual(len(self.buffer.snapshot(before)), 1)
        self.assertEqual(len(self.buffer.snapshot(boundary)), 0)

    def test_out_of_order_message_rejected(self) -> None:
        self.buffer.add(self.message, self.now)

        earlier = replace(
            self.message,
            message_id=1002,
            timestamp=self.now - timedelta(seconds=1),
        )

        self.assertFalse(self.buffer.add(earlier, self.now))

    def test_capacity_enforcement(self) -> None:
        policy = replace(
            self.policy,
            max_buffered_messages=3,
            max_fragments=3,
        )
        buffer = ContextBuffer(2001, policy)

        for index in range(5):
            message = replace(
                self.message,
                message_id=1001 + index,
            )
            self.assertTrue(buffer.add(message, self.now))

        messages = buffer.snapshot(self.now)

        self.assertEqual(len(messages), 3)
        self.assertEqual(
            [message.message_id for message in messages],
            [1003, 1004, 1005],
        )

    def test_multiple_authors_supported(self) -> None:
        second = replace(
            self.message,
            message_id=1002,
            author_id=3002,
        )

        self.buffer.add(self.message, self.now)
        self.buffer.add(second, self.now)

        messages = self.buffer.snapshot(self.now)

        self.assertEqual(
            [message.author_id for message in messages],
            [3001, 3002],
        )

    def test_channel_isolation(self) -> None:
        other_buffer = ContextBuffer(2002, self.policy)

        self.buffer.add(self.message, self.now)

        self.assertEqual(len(self.buffer.snapshot(self.now)), 1)
        self.assertEqual(len(other_buffer.snapshot(self.now)), 0)

    def test_clear_buffer(self) -> None:
        self.buffer.add(self.message, self.now)
        self.buffer.clear()

        self.assertEqual(self.buffer.snapshot(self.now), ())

    def test_snapshot_is_tuple(self) -> None:
        self.buffer.add(self.message, self.now)

        self.assertIsInstance(self.buffer.snapshot(self.now), tuple)

    def test_naive_expiration_timestamp_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.buffer.expire(datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()