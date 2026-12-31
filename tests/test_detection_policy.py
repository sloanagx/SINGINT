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

    def test_buffer_policy_defaults(self) -> None:
        policy = DetectionPolicy()

        self.assertEqual(policy.max_buffered_messages, 25)
        self.assertEqual(policy.max_fragments, 4)

    def test_custom_buffer_policy(self) -> None:
        policy = DetectionPolicy(
            max_buffered_messages=50,
            max_fragments=8,
        )

        self.assertEqual(policy.max_buffered_messages, 50)
        self.assertEqual(policy.max_fragments, 8)

    def test_invalid_buffer_capacity(self) -> None:
        for value in (1, 0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(max_buffered_messages=value)

    def test_invalid_fragment_limit(self) -> None:
        for value in (1, 0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(max_fragments=value)

    def test_fragments_exceed_buffer_capacity(self) -> None:
        with self.assertRaises(ValueError):
            DetectionPolicy(
                max_buffered_messages=3,
                max_fragments=5,
            )

    def test_sequential_matches_exceed_capacity(self) -> None:
        with self.assertRaises(ValueError):
            DetectionPolicy(
                max_buffered_messages=5,
                min_sequential_matches=6,
            )

    def test_minimum_buffer_boundaries(self) -> None:
        policy = DetectionPolicy(
            max_buffered_messages=2,
            max_fragments=2,
            min_sequential_matches=2,
        )

        self.assertEqual(policy.max_buffered_messages, 2)
        self.assertEqual(policy.max_fragments, 2)

    def test_attribution_defaults(self) -> None:
        policy = DetectionPolicy()

        self.assertEqual(policy.min_contribution_improvement, 5.0)
        self.assertEqual(policy.min_participant_matching_words, 2)
        self.assertIs(policy.resolve_overlapping_matches, True)

    def test_custom_attribution_policy(self) -> None:
        policy = DetectionPolicy(
            min_contribution_improvement=10.0,
            min_participant_matching_words=3,
            resolve_overlapping_matches=False,
        )

        self.assertEqual(policy.min_contribution_improvement, 10.0)
        self.assertEqual(policy.min_participant_matching_words, 3)
        self.assertIs(policy.resolve_overlapping_matches, False)

    def test_invalid_contribution_improvement(self) -> None:
        for value in (-1.0, 100.1, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        min_contribution_improvement=value
                    )

    def test_contribution_improvement_boundaries(self) -> None:
        for value in (0.0, 100.0):
            with self.subTest(value=value):
                policy = DetectionPolicy(
                    min_contribution_improvement=value
                )
                self.assertEqual(
                    policy.min_contribution_improvement,
                    value,
                )

    def test_invalid_participant_matching_words(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        min_participant_matching_words=value
                    )

    def test_invalid_overlap_resolution_setting(self) -> None:
        for value in ("true", "false", 1, 0, None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        resolve_overlapping_matches=value
                    )

    def test_alignment_policy_defaults(self) -> None:
        policy = DetectionPolicy()

        self.assertEqual(policy.max_alignment_phrase_words, 100)
        self.assertEqual(policy.max_alignment_reference_words, 100)
        self.assertIs(policy.allow_ambiguous_word_credit, False)

    def test_custom_alignment_policy(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=75,
            max_alignment_reference_words=150,
            allow_ambiguous_word_credit=True,
        )

        self.assertEqual(policy.max_alignment_phrase_words, 75)
        self.assertEqual(policy.max_alignment_reference_words, 150)
        self.assertIs(policy.allow_ambiguous_word_credit, True)

    def test_invalid_alignment_phrase_limit(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        max_alignment_phrase_words=value
                    )

    def test_invalid_alignment_reference_limit(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        max_alignment_reference_words=value
                    )

    def test_invalid_ambiguous_word_credit(self) -> None:
        for value in ("true", "false", 1, 0, None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DetectionPolicy(
                        allow_ambiguous_word_credit=value
                    )

    def test_minimum_alignment_limits(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=1,
            max_alignment_reference_words=1,
        )

        self.assertEqual(policy.max_alignment_phrase_words, 1)
        self.assertEqual(policy.max_alignment_reference_words, 1)

if __name__ == "__main__":
    unittest.main()
