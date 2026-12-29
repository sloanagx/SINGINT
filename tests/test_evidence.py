"""Tests for SINGINT standalone evidence evaluation."""

import unittest
from dataclasses import FrozenInstanceError, replace

from singint.detection.evidence import (
    StandaloneEvidence,
    evaluate_standalone,
)
from singint.detection.models import LyricCandidate, Song
from singint.detection.policy import DetectionPolicy


class TestStandaloneEvidence(unittest.TestCase):
    """Verify standalone evidence evaluation and thresholds."""

    def setUp(self) -> None:
        """Prepare fictional reference data and default policy."""
        self.policy = DetectionPolicy()
        self.candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text="Silver lanterns cross the sky",
        )

    def test_evidence_type(self) -> None:
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )
        self.assertIsInstance(evidence, StandaloneEvidence)

    def test_exact_match(self) -> None:
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )
        self.assertEqual(evidence.match.score, 100.0)
        self.assertTrue(evidence.meets_minimum_requirements)

    def test_word_count(self) -> None:
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )
        self.assertEqual(evidence.word_count, 5)

    def test_character_count(self) -> None:
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )
        self.assertEqual(evidence.character_count, 25)

    def test_normalized_evidence(self) -> None:
        evidence = evaluate_standalone(
            "SILVER 🎶 LANTERNS CROSS THE SKY!!!",
            self.candidate,
            self.policy,
        )
        self.assertEqual(evidence.word_count, 5)
        self.assertEqual(evidence.character_count, 25)
        self.assertTrue(evidence.meets_minimum_requirements)

    def test_misspelled_match(self) -> None:
        evidence = evaluate_standalone(
            "Silver lanturns cross teh sky",
            self.candidate,
            self.policy,
        )
        self.assertTrue(evidence.meets_minimum_requirements)

    def test_short_perfect_match_rejected(self) -> None:
        for text in ("How are you?", "I love you", "Hello"):
            with self.subTest(text=text):
                candidate = replace(self.candidate, text=text)
                evidence = evaluate_standalone(
                    text, candidate, self.policy
                )

                self.assertEqual(evidence.match.score, 100.0)
                self.assertFalse(evidence.meets_minimum_requirements)

    def test_insufficient_word_count(self) -> None:
        text = "Extraordinary lanterns illuminate mountains"
        candidate = replace(self.candidate, text=text)

        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertEqual(evidence.word_count, 4)
        self.assertGreaterEqual(evidence.character_count, 20)
        self.assertFalse(evidence.meets_minimum_requirements)

    def test_insufficient_character_count(self) -> None:
        text = "I am on my way"
        candidate = replace(self.candidate, text=text)

        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertEqual(evidence.word_count, 5)
        self.assertLess(evidence.character_count, 20)
        self.assertFalse(evidence.meets_minimum_requirements)

    def test_exact_threshold_boundaries(self) -> None:
        text = "Blue moss grows on stone"
        candidate = replace(self.candidate, text=text)

        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertEqual(evidence.word_count, 5)
        self.assertEqual(evidence.character_count, 20)
        self.assertTrue(evidence.meets_minimum_requirements)

    def test_low_similarity_rejected(self) -> None:
        evidence = evaluate_standalone(
            "What are we doing tomorrow?",
            self.candidate,
            self.policy,
        )

        self.assertGreaterEqual(evidence.word_count, 5)
        self.assertGreaterEqual(evidence.character_count, 20)
        self.assertFalse(evidence.meets_minimum_requirements)

    def test_empty_input(self) -> None:
        for text in ("", "   ", "🎶🎤", "!!!"):
            with self.subTest(text=text):
                evidence = evaluate_standalone(
                    text, self.candidate, self.policy
                )

                self.assertEqual(evidence.word_count, 0)
                self.assertEqual(evidence.character_count, 0)
                self.assertFalse(evidence.meets_minimum_requirements)

    def test_custom_policy(self) -> None:
        policy = replace(self.policy, min_standalone_words=6)

        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, policy
        )

        self.assertFalse(evidence.meets_minimum_requirements)

    def test_evidence_immutability(self) -> None:
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )

        with self.assertRaises(FrozenInstanceError):
            evidence.word_count = 100

    def test_distinctive_match_qualifies(self) -> None:
        """Ensure sufficiently distinctive matches qualify."""
        evidence = evaluate_standalone(
            self.candidate.text, self.candidate, self.policy
        )

        self.assertTrue(evidence.meets_minimum_requirements)
        self.assertTrue(evidence.distinctiveness.meets_requirements)
        self.assertTrue(evidence.qualifies_as_standalone)

    def test_common_phrase_disqualified(self) -> None:
        """Reject common phrases despite perfect similarity."""
        text = "What are we doing tomorrow?"
        candidate = replace(self.candidate, text=text)
        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertEqual(evidence.match.score, 100.0)
        self.assertTrue(evidence.meets_minimum_requirements)
        self.assertTrue(evidence.distinctiveness.is_common_phrase)
        self.assertFalse(evidence.qualifies_as_standalone)

    def test_repetitive_phrase_disqualified(self) -> None:
        """Reject repetitive phrases despite sufficient length."""
        text = "Silver lantern silver lantern silver lantern"
        candidate = replace(self.candidate, text=text)
        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertTrue(evidence.meets_minimum_requirements)
        self.assertFalse(evidence.distinctiveness.meets_requirements)
        self.assertFalse(evidence.qualifies_as_standalone)

    def test_short_distinctive_phrase_disqualified(self) -> None:
        """Ensure diversity cannot override minimum length."""
        text = "Silver lanterns cross mountains"
        candidate = replace(self.candidate, text=text)
        evidence = evaluate_standalone(text, candidate, self.policy)

        self.assertTrue(evidence.distinctiveness.meets_requirements)
        self.assertFalse(evidence.meets_minimum_requirements)
        self.assertFalse(evidence.qualifies_as_standalone)

    def test_disabled_suppression_allows_common_phrase(self) -> None:
        """Respect the policy when common phrase suppression is disabled."""
        text = "What are we doing tomorrow?"
        candidate = replace(self.candidate, text=text)
        policy = replace(self.policy, suppress_common_phrases=False)
        evidence = evaluate_standalone(text, candidate, policy)

        self.assertTrue(evidence.distinctiveness.is_common_phrase)
        self.assertTrue(evidence.qualifies_as_standalone)

    def test_normalization_preserves_qualification(self) -> None:
        """Ensure formatting variations preserve eligibility."""
        evidence = evaluate_standalone(
            "SILVER 🎶 LANTERNS CROSS THE SKY!!!",
            self.candidate,
            self.policy,
        )

        self.assertTrue(evidence.qualifies_as_standalone)


if __name__ == "__main__":
    unittest.main()
