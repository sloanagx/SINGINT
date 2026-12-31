"""Tests for moderation alert suppression settings."""

import unittest
from dataclasses import FrozenInstanceError

from singint.alert_policy import AlertPolicy


class TestAlertPolicy(unittest.TestCase):
    """Verify alert policy defaults, immutability and validation."""

    def test_defaults(self) -> None:
        policy = AlertPolicy()
        self.assertEqual(policy.duplicate_window_seconds, 300)
        self.assertEqual(policy.song_cooldown_seconds, 30)
        self.assertEqual(policy.max_alert_records, 1000)

    def test_custom_values(self) -> None:
        policy = AlertPolicy(
            duplicate_window_seconds=120,
            song_cooldown_seconds=15,
            max_alert_records=250,
        )
        self.assertEqual(policy.duplicate_window_seconds, 120)
        self.assertEqual(policy.song_cooldown_seconds, 15)
        self.assertEqual(policy.max_alert_records, 250)

    def test_immutability(self) -> None:
        policy = AlertPolicy()
        with self.assertRaises(FrozenInstanceError):
            setattr(policy, "song_cooldown_seconds", 60)

    def test_invalid_duplicate_window(self) -> None:
        for seconds in (0, -1):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                AlertPolicy(duplicate_window_seconds=seconds)

    def test_negative_cooldown(self) -> None:
        with self.assertRaises(ValueError):
            AlertPolicy(song_cooldown_seconds=-1)

    def test_zero_cooldown(self) -> None:
        policy = AlertPolicy(song_cooldown_seconds=0)
        self.assertEqual(policy.song_cooldown_seconds, 0)

    def test_invalid_record_capacity(self) -> None:
        for capacity in (0, -1):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                AlertPolicy(max_alert_records=capacity)

    def test_minimum_boundaries(self) -> None:
        policy = AlertPolicy(
            duplicate_window_seconds=1,
            song_cooldown_seconds=0,
            max_alert_records=1,
        )
        self.assertEqual(policy.duplicate_window_seconds, 1)
        self.assertEqual(policy.song_cooldown_seconds, 0)
        self.assertEqual(policy.max_alert_records, 1)


if __name__ == "__main__":
    unittest.main()
