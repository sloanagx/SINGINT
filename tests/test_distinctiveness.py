"""Tests for SINGINT phrase distinctiveness evaluation."""

import unittest
from dataclasses import FrozenInstanceError, replace

from singint.detection.distinctiveness import (
    DistinctivenessResult,
    evaluate_distinctiveness,
)
from singint.detection.policy import DetectionPolicy


class TestDistinctiveness(unittest.TestCase):
    """Verify phrase distinctiveness and suppression behavior."""

    def setUp(self) -> None:
        self.policy = DetectionPolicy()

    def test_result_type(self) -> None:
        result = evaluate_distinctiveness(
            "Silver lanterns cross the sky", self.policy
        )
        self.assertIsInstance(result, DistinctivenessResult)

    def test_distinctive_phrase(self) -> None:
        result = evaluate_distinctiveness(
            "Silver lanterns cross the sky", self.policy
        )
        self.assertTrue(result.meets_requirements)
        self.assertFalse(result.is_common_phrase)

    def test_unique_word_count(self) -> None:
        result = evaluate_distinctiveness(
            "One more time one more time", self.policy
        )
        self.assertEqual(result.unique_word_count, 3)

    def test_word_diversity(self) -> None:
        result = evaluate_distinctiveness(
            "One more time one more time", self.policy
        )
        self.assertAlmostEqual(result.word_diversity, 0.5)

    def test_repeated_words_rejected(self) -> None:
        result = evaluate_distinctiveness(
            "Go go go go go", self.policy
        )
        self.assertFalse(result.meets_requirements)

    def test_common_phrase_rejected(self) -> None:
        result = evaluate_distinctiveness(
            "What are we doing tomorrow?", self.policy
        )
        self.assertTrue(result.is_common_phrase)
        self.assertFalse(result.meets_requirements)

    def test_normalized_common_phrase(self) -> None:
        result = evaluate_distinctiveness(
            "WHAT ARE WE DOING TOMORROW!!!", self.policy
        )
        self.assertTrue(result.is_common_phrase)
        self.assertFalse(result.meets_requirements)

    def test_suppression_disabled(self) -> None:
        policy = replace(self.policy, suppress_common_phrases=False)
        result = evaluate_distinctiveness(
            "What are we doing tomorrow?", policy
        )
        self.assertTrue(result.is_common_phrase)
        self.assertTrue(result.meets_requirements)

    def test_custom_common_phrases(self) -> None:
        phrases = frozenset({"silver lanterns cross the sky"})
        result = evaluate_distinctiveness(
            "Silver lanterns cross the sky",
            self.policy,
            common_phrases=phrases,
        )
        self.assertTrue(result.is_common_phrase)
        self.assertFalse(result.meets_requirements)

    def test_empty_inputs(self) -> None:
        for text in ("", "   ", "🎶🎤", "!!!"):
            with self.subTest(text=text):
                result = evaluate_distinctiveness(text, self.policy)

                self.assertEqual(result.unique_word_count, 0)
                self.assertEqual(result.word_diversity, 0.0)
                self.assertFalse(result.meets_requirements)

    def test_diversity_threshold_boundary(self) -> None:
        policy = replace(self.policy, min_unique_words=3)
        result = evaluate_distinctiveness(
            "Blue sky blue sky lantern", policy
        )
        self.assertAlmostEqual(result.word_diversity, 0.60)
        self.assertTrue(result.meets_requirements)

    def test_insufficient_unique_words(self) -> None:
        result = evaluate_distinctiveness(
            "Blue silver lanterns", self.policy
        )
        self.assertEqual(result.word_diversity, 1.0)
        self.assertFalse(result.meets_requirements)

    def test_insufficient_diversity(self) -> None:
        result = evaluate_distinctiveness(
            "Blue sky silver lantern blue sky silver lantern",
            self.policy,
        )
        self.assertEqual(result.unique_word_count, 4)
        self.assertEqual(result.word_diversity, 0.5)
        self.assertFalse(result.meets_requirements)

    def test_result_immutability(self) -> None:
        result = evaluate_distinctiveness(
            "Silver lanterns cross the sky", self.policy
        )

        with self.assertRaises(FrozenInstanceError):
            result.word_diversity = 0.0


if __name__ == "__main__":
    unittest.main()