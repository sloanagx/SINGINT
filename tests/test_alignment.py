"""Tests for SINGINT word-level alignment."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

from singint.detection.alignment import WordAlignment, align_words
from singint.detection.assembler import AssembledPhrase
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.matcher import match_candidate
from singint.detection.models import ContextMessage, LyricCandidate, Song


class TestWordAlignment(unittest.TestCase):
    """Verify word alignment and participant attribution."""

    def _create_match(
        self,
        fragments: tuple[str, ...],
        reference: str = "Silver lanterns cross the sky",
    ) -> ContextualMatch:
        """Create a controlled contextual match."""
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text=reference,
        )

        messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=3001 + index,
                timestamp=now + timedelta(seconds=index),
                text=text,
            )
            for index, text in enumerate(fragments)
        )

        phrase = AssembledPhrase(messages)

        return ContextualMatch(
            phrase=phrase,
            match=match_candidate(phrase.text, candidate),
        )

    def test_exact_alignment(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(len(align_words(match)), 5)

    def test_alignment_type(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        alignments = align_words(match)

        self.assertIsInstance(alignments, tuple)
        self.assertIsInstance(alignments[0], WordAlignment)

    def test_innocent_bystander_excluded(self) -> None:
        match = self._create_match(
            ("Hey", "Silver lanterns", "Cross the sky")
        )

        authors = {item.author_id for item in align_words(match)}

        self.assertNotIn(3001, authors)
        self.assertEqual(authors, {3002, 3003})

    def test_author_word_counts(self) -> None:
        match = self._create_match(
            ("Hey", "Silver lanterns", "Cross the sky")
        )

        authors = [item.author_id for item in align_words(match)]

        self.assertEqual(authors.count(3001), 0)
        self.assertEqual(authors.count(3002), 2)
        self.assertEqual(authors.count(3003), 3)

    def test_reference_order_preserved(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        indices = [
            item.reference_index for item in align_words(match)
        ]

        self.assertEqual(indices, [0, 1, 2, 3, 4])

    def test_unrelated_message_excluded(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Good morning", "Cross the sky")
        )

        message_ids = {
            item.message_id for item in align_words(match)
        }

        self.assertNotIn(1002, message_ids)
        self.assertEqual(message_ids, {1001, 1003})

    def test_repeated_words_not_overcounted(self) -> None:
        match = self._create_match(
            ("Silver silver silver", "lanterns"),
            reference="Silver lanterns",
        )

        self.assertEqual(len(align_words(match)), 2)

    def test_reversed_word_order(self) -> None:
        match = self._create_match(
            ("Sky the cross", "lanterns silver")
        )

        self.assertEqual(len(align_words(match)), 1)

    def test_normalized_alignment(self) -> None:
        match = self._create_match(
            ("SILVER 🎶 LANTERNS!!!", "CROSS THE SKY")
        )

        self.assertEqual(len(align_words(match)), 5)

    def test_unrelated_reference(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky"),
            reference="Purple mountains overlook distant villages",
        )

        self.assertEqual(align_words(match), ())

    def test_misspelled_word_excluded(self) -> None:
        match = self._create_match(
            ("Silver lanturns", "Cross the sky")
        )

        self.assertEqual(len(align_words(match)), 4)

    def test_alignment_immutability(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        alignment = align_words(match)[0]

        with self.assertRaises(FrozenInstanceError):
            alignment.author_id = 9999


if __name__ == "__main__":
    unittest.main()