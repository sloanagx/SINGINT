"""Tests for SINGINT contextual similarity matching."""

import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

from singint.detection.contextual_matcher import (
    ContextualMatch,
    match_context,
)
from singint.detection.models import ContextMessage, LyricCandidate, Song
from singint.detection.policy import DetectionPolicy


class TestContextualMatcher(unittest.TestCase):
    """Verify similarity matching across assembled fragments."""

    def setUp(self) -> None:
        self.policy = DetectionPolicy()
        self.candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text="Silver lanterns cross the sky",
        )

        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        fragments = (
            (3001, "Silver"),
            (3001, "lanterns"),
            (3002, "cross the"),
            (3002, "sky"),
        )

        self.messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=author,
                timestamp=now + timedelta(seconds=index),
                text=text,
            )
            for index, (author, text) in enumerate(fragments)
        )

    def test_result_type(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        self.assertIsInstance(matches, tuple)
        self.assertIsInstance(matches[0], ContextualMatch)

    def test_exact_reconstructed_match(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        self.assertEqual(matches[0].match.score, 100.0)

    def test_qualifying_match_count(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        self.assertEqual(len(matches), 2)

    def test_descending_score_order(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        scores = [result.match.score for result in matches]

        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_threshold_enforcement(self) -> None:
        policy = replace(
            self.policy,
            min_standalone_similarity=95.0,
            min_contextual_similarity=95.0,
        )

        matches = match_context(
            self.messages, self.candidate, policy
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].match.score, 100.0)

    def test_collaborative_match(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        self.assertTrue(matches[0].phrase.is_collaborative)
        self.assertEqual(
            matches[0].phrase.author_ids,
            frozenset({3001, 3002}),
        )

    def test_single_author_match(self) -> None:
        messages = tuple(
            replace(message, author_id=3001)
            for message in self.messages
        )

        matches = match_context(
            messages, self.candidate, self.policy
        )

        self.assertFalse(matches[0].phrase.is_collaborative)
        self.assertEqual(matches[0].match.score, 100.0)

    def test_message_attribution(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        self.assertEqual(
            matches[0].phrase.message_ids,
            (1001, 1002, 1003, 1004),
        )

    def test_unrelated_reference(self) -> None:
        candidate = replace(
            self.candidate,
            text="A distant mountain overlooks the village",
        )

        matches = match_context(
            self.messages, candidate, self.policy
        )

        self.assertEqual(matches, ())

    def test_empty_context(self) -> None:
        matches = match_context(
            (), self.candidate, self.policy
        )

        self.assertEqual(matches, ())

    def test_single_message_context(self) -> None:
        matches = match_context(
            self.messages[:1], self.candidate, self.policy
        )

        self.assertEqual(matches, ())

    def test_match_immutability(self) -> None:
        matches = match_context(
            self.messages, self.candidate, self.policy
        )

        with self.assertRaises(FrozenInstanceError):
            matches[0].phrase = matches[1].phrase


if __name__ == "__main__":
    unittest.main()