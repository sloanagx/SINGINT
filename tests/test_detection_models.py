"""Tests for SINGINT detection data models."""

import unittest
from dataclasses import FrozenInstanceError

from singint.detection.models import LyricCandidate, MatchResult, Song


class TestDetectionModels(unittest.TestCase):
    """Verify detection model behavior and validation."""

    def setUp(self) -> None:
        """Prepare fictional song and candidate data."""
        self.song = Song(
            title="Silver Lanterns",
            artist="Example Artist",
        )

        self.candidate = LyricCandidate(
            song=self.song,
            text="Silver lanterns cross the sky",
        )

    def test_song_metadata(self) -> None:
        self.assertEqual(self.song.title, "Silver Lanterns")
        self.assertEqual(self.song.artist, "Example Artist")

    def test_song_immutability(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.song.title = "Modified Title"

    def test_candidate_song_reference(self) -> None:
        self.assertIs(self.candidate.song, self.song)

    def test_default_line_index(self) -> None:
        self.assertEqual(self.candidate.line_index, 0)

    def test_candidate_text_hidden(self) -> None:
        self.assertNotIn(self.candidate.text, repr(self.candidate))

    def test_candidate_immutability(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.candidate.line_index = 5

    def test_valid_match_score(self) -> None:
        result = MatchResult(self.candidate, 95.5)
        self.assertEqual(result.score, 95.5)

    def test_score_boundaries(self) -> None:
        for score in (0.0, 100.0):
            with self.subTest(score=score):
                result = MatchResult(self.candidate, score)
                self.assertEqual(result.score, score)

    def test_invalid_scores(self) -> None:
        for score in (-1.0, 100.1, float("inf"), float("nan")):
            with self.subTest(score=score):
                with self.assertRaises(ValueError):
                    MatchResult(self.candidate, score)

    def test_match_result_immutability(self) -> None:
        result = MatchResult(self.candidate, 95.5)

        with self.assertRaises(FrozenInstanceError):
            result.score = 50.0

    def test_match_result_text_hidden(self) -> None:
        result = MatchResult(self.candidate, 95.5)
        self.assertNotIn(self.candidate.text, repr(result))


if __name__ == "__main__":
    unittest.main()