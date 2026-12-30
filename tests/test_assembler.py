"""Tests for SINGINT message fragment assembly."""

import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

from singint.detection.assembler import AssembledPhrase, assemble_phrases
from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


class TestFragmentAssembly(unittest.TestCase):
    """Verify consecutive message fragment assembly."""

    def setUp(self) -> None:
        self.policy = DetectionPolicy()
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

    def test_empty_input(self) -> None:
        self.assertEqual(assemble_phrases((), self.policy), ())

    def test_single_message(self) -> None:
        result = assemble_phrases(self.messages[:1], self.policy)
        self.assertEqual(result, ())

    def test_candidate_count(self) -> None:
        phrases = assemble_phrases(self.messages, self.policy)
        self.assertEqual(len(phrases), 3)

    def test_phrase_reconstruction(self) -> None:
        phrases = assemble_phrases(self.messages, self.policy)

        self.assertEqual(
            [phrase.text for phrase in phrases],
            [
                "cross the sky",
                "lanterns cross the sky",
                "silver lanterns cross the sky",
            ],
        )

    def test_message_order_preserved(self) -> None:
        phrases = assemble_phrases(self.messages, self.policy)

        self.assertEqual(
            phrases[-1].message_ids,
            (1001, 1002, 1003, 1004),
        )

    def test_author_tracking(self) -> None:
        phrase = AssembledPhrase(self.messages)

        self.assertEqual(
            phrase.author_ids,
            frozenset({3001, 3002}),
        )

    def test_collaborative_phrase(self) -> None:
        phrase = AssembledPhrase(self.messages)
        self.assertTrue(phrase.is_collaborative)

    def test_single_author_phrase(self) -> None:
        phrase = AssembledPhrase(self.messages[:2])
        self.assertFalse(phrase.is_collaborative)

    def test_fragment_limit(self) -> None:
        policy = replace(self.policy, max_fragments=2)
        phrases = assemble_phrases(self.messages, policy)

        self.assertEqual(len(phrases), 1)
        self.assertEqual(phrases[0].text, "cross the sky")

    def test_cross_channel_rejection(self) -> None:
        foreign_message = replace(
            self.messages[-1],
            channel_id=9999,
        )

        messages = self.messages[:-1] + (foreign_message,)

        with self.assertRaises(ValueError):
            assemble_phrases(messages, self.policy)

    def test_newest_message_always_included(self) -> None:
        phrases = assemble_phrases(self.messages, self.policy)

        for phrase in phrases:
            self.assertEqual(phrase.message_ids[-1], 1004)

    def test_phrase_immutability(self) -> None:
        phrase = AssembledPhrase(self.messages)

        with self.assertRaises(FrozenInstanceError):
            phrase.messages = ()

    def test_message_content_hidden(self) -> None:
        phrase = AssembledPhrase(self.messages)

        self.assertNotIn("silver", repr(phrase))
        self.assertNotIn("lanterns", repr(phrase))


if __name__ == "__main__":
    unittest.main()