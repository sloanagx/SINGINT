"""Tests for SINGINT detection data models."""

import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone

from singint.detection.models import (
    ContextMessage,
    LyricCandidate,
    MatchResult,
    Song,
)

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

class TestContextMessage(unittest.TestCase):
    """Verify contextual message validation and normalization."""

    def setUp(self) -> None:
        self.message = ContextMessage(
            message_id=1001,
            channel_id=2001,
            author_id=3001,
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            text="SILVER 🎶 LANTERNS!!!",
        )

    def test_message_metadata(self) -> None:
        self.assertEqual(self.message.message_id, 1001)
        self.assertEqual(self.message.channel_id, 2001)
        self.assertEqual(self.message.author_id, 3001)

    def test_text_normalization(self) -> None:
        self.assertEqual(self.message.text, "silver lanterns")

    def test_text_hidden_from_repr(self) -> None:
        self.assertNotIn(self.message.text, repr(self.message))

    def test_message_immutability(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.message.text = "Modified message"

    def test_invalid_message_id(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    replace(self.message, message_id=value)

    def test_invalid_channel_id(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    replace(self.message, channel_id=value)

    def test_invalid_author_id(self) -> None:
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    replace(self.message, author_id=value)

    def test_naive_timestamp_rejected(self) -> None:
        with self.assertRaises(ValueError):
            replace(self.message, timestamp=datetime(2026, 1, 1))

    def test_aware_timestamp_preserved(self) -> None:
        self.assertEqual(
            self.message.timestamp,
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

    def test_empty_normalized_text_rejected(self) -> None:
        for text in ("", "   ", "!!!", "🎶🎤", "\n\t"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    replace(self.message, text=text)

if __name__ == "__main__":
    unittest.main()