"""Tests for individual fragment contribution validation."""

import unittest
from datetime import datetime, timezone

from singint.detection.assembler import AssembledPhrase
from singint.detection.attribution import all_fragments_contribute
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.matcher import match_candidate
from singint.detection.models import (
    ContextMessage,
    LyricCandidate,
    Song,
)
from singint.detection.policy import DetectionPolicy


class TestFragmentValidation(unittest.TestCase):
    """Verify every fragment contributes to the reference match."""

    def setUp(self) -> None:
        self.policy = DetectionPolicy()
        self.candidate = LyricCandidate(
            Song("Silver Lanterns", "Example Artist"),
            "Silver lanterns cross the sky",
            0,
        )

    def validate(self, *texts: str) -> bool:
        """Evaluate simulated message fragments."""
        messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=3001 + index,
                timestamp=datetime.now(timezone.utc),
                text=text,
            )
            for index, text in enumerate(texts)
        )

        phrase = AssembledPhrase(messages)
        match = match_candidate(phrase.text, self.candidate)

        return all_fragments_contribute(
            ContextualMatch(phrase, match),
            self.policy,
        )

    def test_valid_fragments(self) -> None:
        self.assertTrue(self.validate("Silver lanterns", "cross the sky"))

    def test_unrelated_prefix(self) -> None:
        self.assertFalse(self.validate("kk", "Silver lanterns cross the sky"))

    def test_unrelated_suffix(self) -> None:
        self.assertFalse(self.validate("Silver lanterns cross the sky", "yay"))

    def test_unrelated_middle(self) -> None:
        self.assertFalse(self.validate("Silver lanterns", "lol", "cross the sky"))

    def test_single_matching_word(self) -> None:
        self.assertTrue(self.validate("Silver", "lanterns cross the sky"))

    def test_minor_typo(self) -> None:
        self.assertTrue(self.validate("Silver lanturns", "cross the sky"))

    def test_entirely_unrelated(self) -> None:
        self.assertFalse(self.validate("hello", "everyone"))

    def test_multiple_valid_fragments(self) -> None:
        self.assertTrue(self.validate("Silver", "lanterns", "cross", "the sky"))

    def test_multiple_unrelated_fragments(self) -> None:
        self.assertFalse(self.validate("kk", "lol", "Silver lanterns", "cross the sky"))

    def test_normalized_fragments(self) -> None:
        self.assertTrue(self.validate("SILVER LANTERNS!!!", "CROSS THE SKY"))