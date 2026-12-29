"""Tests for SINGINT similarity matching."""

import unittest

from singint.detection.matcher import match_candidate
from singint.detection.models import LyricCandidate, MatchResult, Song


class TestMatchCandidate(unittest.TestCase):
    """Verify normalized similarity matching."""

    def setUp(self) -> None:
        """Prepare a fictional lyric candidate."""
        self.candidate = LyricCandidate(
            song=Song(
                title="Silver Lanterns",
                artist="Example Artist",
            ),
            text="Silver lanterns cross the sky",
        )

    def test_result_type(self) -> None:
        result = match_candidate("Hello", self.candidate)
        self.assertIsInstance(result, MatchResult)

    def test_candidate_reference(self) -> None:
        result = match_candidate("Hello", self.candidate)
        self.assertIs(result.candidate, self.candidate)

    def test_exact_match(self) -> None:
        result = match_candidate(self.candidate.text, self.candidate)
        self.assertEqual(result.score, 100.0)

    def test_normalized_match(self) -> None:
        samples = (
            "SILVER LANTERNS CROSS THE SKY!!!",
            "Silver 🎶 lanterns cross the sky",
            "  Silver   lanterns cross the sky  ",
            "Silver\nlanterns\tcross the sky",
        )

        for sample in samples:
            with self.subTest(sample=sample):
                result = match_candidate(sample, self.candidate)
                self.assertEqual(result.score, 100.0)

    def test_misspelled_match(self) -> None:
        result = match_candidate(
            "Silver lanturns cross teh sky",
            self.candidate,
        )

        self.assertGreater(result.score, 90.0)
        self.assertLess(result.score, 100.0)

    def test_partial_match(self) -> None:
        result = match_candidate("Silver lanterns", self.candidate)

        self.assertGreater(result.score, 0.0)
        self.assertLess(result.score, 100.0)

    def test_unrelated_message(self) -> None:
        result = match_candidate(
            "What are we doing tomorrow?",
            self.candidate,
        )

        self.assertLess(result.score, 40.0)

    def test_empty_message(self) -> None:
        result = match_candidate("", self.candidate)
        self.assertEqual(result.score, 0.0)

    def test_empty_candidate(self) -> None:
        candidate = LyricCandidate(
            song=self.candidate.song,
            text="",
        )

        result = match_candidate("Hello", candidate)
        self.assertEqual(result.score, 0.0)

    def test_both_inputs_empty(self) -> None:
        candidate = LyricCandidate(
            song=self.candidate.song,
            text="",
        )

        result = match_candidate("", candidate)
        self.assertEqual(result.score, 0.0)

    def test_non_textual_message(self) -> None:
        for sample in ("🎤🎶", "!!!", "   ", "\n\t"):
            with self.subTest(sample=sample):
                result = match_candidate(sample, self.candidate)
                self.assertEqual(result.score, 0.0)


if __name__ == "__main__":
    unittest.main()