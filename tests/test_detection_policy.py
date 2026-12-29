"""Tests for SINGINT detection policy validation."""

import unittest
from dataclasses import FrozenInstanceError

from singint.detection.policy import DetectionPolicy


class TestDetectionPolicy(unittest.TestCase):
    """Verify detection thresholds and configuration safeguards."""

    def test_default_policy(self) -> None:
        policy = DetectionPolicy()

        self.assertEqual(policy.min_standalone_words, 5)
        self.assertEqual(policy.min_standalone_characters, 20)
        self.assertEqual(policy.min_standalone_similarity, 90.0)
        self.assertEqual(policy.min_contextual_similarity, 80.0)
        self.assertEqual(policy.context_window_seconds, 30)
        self.assertEqual(policy.min_sequential_matches, 2)

    def test_custom_policy(self) -> None:
        policy = DetectionPolicy(
            min_standalone_words=7,
            min_standalone_characters=30,
            min_standalone_similarity=95.0,
            min_contextual_similarity=85.0,
            context_window_seconds=45,
            min_sequential_matches=3,
        )

        self.assertEqual(policy.min_standalone_words, 7)
        self.assertEqual(policy.min_standalone_similarity, 95.0)
        self.assertEqual(policy.context_window_seconds, 45)

    def test_policy_immutability(self) -> None:
        policy = DetectionPolicy()

        with self.assertRaises(FrozenInstanceError):
            policy.min_standalone_words = 10

    def test_invalid_word_count(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_standalone_words=value)

    def test_invalid_character_count(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_standalone_characters=value)

    def test_invalid_standalone_similarity(self) -> None:
        for value in (-1.0, 100.1, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_standalone_similarity=value)

    def test_invalid_contextual_similarity(self) -> None:
        for value in (-1.0, 100.1, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_contextual_similarity=value)

    def test_contradictory_thresholds(self) -> None:
        with self.assertRaises(ValueError):
            DetectionPolicy(
                min_standalone_similarity=80.0,
                min_contextual_similarity=90.0,
            )

    def test_invalid_context_window(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(context_window_seconds=value)

    def test_invalid_sequential_matches(self) -> None:
        for value in (1, 0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_sequential_matches=value)

    def test_similarity_boundaries(self) -> None:
        for value in (0.0, 100.0):
            with self.subTest(value=value):
                policy = DetectionPolicy(
                    min_standalone_similarity=value,
                    min_contextual_similarity=value,
                )

                self.assertEqual(policy.min_standalone_similarity, value)
                self.assertEqual(policy.min_contextual_similarity, value)

    def test_distinctiveness_defaults(self) -> None:
        policy = DetectionPolicy()

        self.assertEqual(policy.min_unique_words, 4)
        self.assertEqual(policy.min_word_diversity, 0.60)
        self.assertIs(policy.suppress_common_phrases, True)

    def test_custom_distinctiveness_policy(self) -> None:
        policy = DetectionPolicy(
            min_unique_words=6,
            min_word_diversity=0.75,
            suppress_common_phrases=False,
        )

        self.assertEqual(policy.min_unique_words, 6)
        self.assertEqual(policy.min_word_diversity, 0.75)
        self.assertIs(policy.suppress_common_phrases, False)

    def test_invalid_unique_word_count(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_unique_words=value)

    def test_invalid_word_diversity(self) -> None:
        for value in (-0.1, 1.1, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(min_word_diversity=value)

    def test_word_diversity_boundaries(self) -> None:
        for value in (0.0, 1.0):
            with self.subTest(value=value):
                policy = DetectionPolicy(min_word_diversity=value)
                self.assertEqual(policy.min_word_diversity, value)

    def test_invalid_common_phrase_setting(self) -> None:
        for value in ("true", "false", 1, 0, None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(suppress_common_phrases=value)


if __name__ == "__main__":
    unittest.main()
