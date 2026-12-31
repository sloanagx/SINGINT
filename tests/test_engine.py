"""Tests for SINGINT's integrated detection engine."""

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from singint.detection.catalog import load_catalog
from singint.detection.context import ContextBuffer
from singint.detection.engine import ContextualDetection, DetectionEngine
from singint.detection.evidence import StandaloneEvidence
from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


class TestDetectionEngine(unittest.TestCase):
    """Verify integrated standalone detection behavior."""

    @classmethod
    def setUpClass(cls) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "development"
            / "catalog.json"
        )

        cls.catalog = load_catalog(path)

    def setUp(self) -> None:
        self.engine = DetectionEngine(self.catalog)

    def test_exact_detection(self) -> None:
        results = self.engine.detect_standalone(
            "Silver lanterns cross the sky"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].match.score, 100.0)

    def test_result_type(self) -> None:
        results = self.engine.detect_standalone(
            "Silver lanterns cross the sky"
        )

        self.assertIsInstance(results, tuple)
        self.assertIsInstance(results[0], StandaloneEvidence)

    def test_normalized_detection(self) -> None:
        results = self.engine.detect_standalone(
            "SILVER 🎶 LANTERNS CROSS THE SKY!!!"
        )

        self.assertEqual(results[0].match.score, 100.0)

    def test_misspelled_detection(self) -> None:
        results = self.engine.detect_standalone(
            "Silver lanturns cross teh sky"
        )

        self.assertEqual(len(results), 1)
        self.assertGreater(results[0].match.score, 90.0)

    def test_independent_song_identification(self) -> None:
        results = self.engine.detect_standalone(
            "Copper shadows stretch across the water"
        )

        self.assertEqual(
            results[0].match.candidate.song.song_id,
            "dev-005",
        )

    def test_midnight_circuit_detection(self) -> None:
        results = self.engine.detect_standalone(
            "Neon signals flood the midnight circuit"
        )

        self.assertEqual(
            results[0].match.candidate.song.song_id,
            "dev-002",
        )

    def test_common_phrase_suppression(self) -> None:
        phrases = (
            "What are we doing tomorrow?",
            "I don't know what happened.",
            "Let me know what you think.",
        )

        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertEqual(
                    self.engine.detect_standalone(phrase),
                    (),
                )

    def test_short_reference_rejected(self) -> None:
        results = self.engine.detect_standalone(
            "Electric echoes travel underground"
        )

        self.assertEqual(results, ())

    def test_custom_word_threshold(self) -> None:
        policy = DetectionPolicy(min_standalone_words=4)
        engine = DetectionEngine(self.catalog, policy)

        results = engine.detect_standalone(
            "Electric echoes travel underground"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].match.score, 100.0)

    def test_unrelated_conversation(self) -> None:
        results = self.engine.detect_standalone(
            "Anyone want to play a game?"
        )

        self.assertEqual(results, ())

    def test_insufficient_fragment(self) -> None:
        results = self.engine.detect_standalone(
            "Silver lanterns"
        )

        self.assertEqual(results, ())

    def test_empty_input(self) -> None:
        for message in ("", "   ", "🎶🎤", "!!!"):
            with self.subTest(message=message):
                self.assertEqual(
                    self.engine.detect_standalone(message),
                    (),
                )


class TestContextualDetectionEngine(unittest.TestCase):
    """Verify integrated contextual and collaborative detection."""

    @classmethod
    def setUpClass(cls) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "development"
            / "catalog.json"
        )

        cls.catalog = load_catalog(path)

    def setUp(self) -> None:
        self.engine = DetectionEngine(self.catalog)
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def _create_messages(
        self,
        fragments: tuple[tuple[int, str], ...],
    ) -> tuple[ContextMessage, ...]:
        """Create a controlled conversation in one channel."""
        return tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=author,
                timestamp=self.now + timedelta(seconds=index),
                text=text,
            )
            for index, (author, text) in enumerate(fragments)
        )

    def test_collaborative_detection(self) -> None:
        messages = self._create_messages((
            (3001, "Silver lanterns"),
            (3002, "Cross the sky"),
        ))

        results = self.engine.detect_contextual(messages)

        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], ContextualDetection)
        self.assertTrue(results[0].is_collaborative)

    def test_song_identification(self) -> None:
        messages = self._create_messages((
            (3001, "Silver lanterns"),
            (3002, "Cross the sky"),
        ))

        results = self.engine.detect_contextual(messages)
        match = results[0].contextual_match.match

        self.assertEqual(match.candidate.song.song_id, "dev-001")
        self.assertEqual(match.candidate.song.title, "Silver Lanterns")
        self.assertEqual(match.score, 100.0)

    def test_single_author_fragmentation(self) -> None:
        messages = self._create_messages((
            (3001, "Silver lanterns"),
            (3001, "Cross the sky"),
        ))

        results = self.engine.detect_contextual(messages)

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].is_collaborative)
        self.assertEqual(len(results[0].participants), 1)

    def test_four_message_reconstruction(self) -> None:
        messages = self._create_messages((
            (3001, "Silver"),
            (3001, "lanterns"),
            (3002, "Cross the"),
            (3002, "sky"),
        ))

        results = self.engine.detect_contextual(messages)

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].contextual_match.match.score,
            100.0,
        )

    def test_innocent_bystander_excluded(self) -> None:
        messages = self._create_messages((
            (3001, "Hey"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        results = self.engine.detect_contextual(messages)

        authors = {
            participant.author_id
            for participant in results[0].participants
        }

        self.assertEqual(authors, {3002, 3003})
        self.assertNotIn(3001, authors)

    def test_overlapping_evidence_consolidated(self) -> None:
        messages = self._create_messages((
            (3001, "Hey"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        results = self.engine.detect_contextual(messages)

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0].contextual_match.phrase.message_ids,
            (1002, 1003),
        )

    def test_common_phrase_suppression(self) -> None:
        messages = self._create_messages((
            (3001, "What are we"),
            (3002, "doing tomorrow?"),
        ))

        self.assertEqual(
            self.engine.detect_contextual(messages),
            (),
        )

    def test_unrelated_conversation(self) -> None:
        messages = self._create_messages((
            (3001, "Anyone online?"),
            (3002, "Yes I am"),
            (3003, "Let's play something"),
        ))

        self.assertEqual(
            self.engine.detect_contextual(messages),
            (),
        )

    def test_empty_context(self) -> None:
        self.assertEqual(
            self.engine.detect_contextual(()),
            (),
        )

    def test_single_message_context(self) -> None:
        messages = self._create_messages((
            (3001, "Silver lanterns cross the sky"),
        ))

        self.assertEqual(
            self.engine.detect_contextual(messages),
            (),
        )

    def test_insufficient_participant_evidence(self) -> None:
        policy = DetectionPolicy(
            min_participant_matching_words=6,
        )
        engine = DetectionEngine(self.catalog, policy)

        messages = self._create_messages((
            (3001, "Silver lanterns"),
            (3002, "Cross the sky"),
        ))

        self.assertEqual(engine.detect_contextual(messages), ())

    def test_expired_context_prevents_detection(self) -> None:
        buffer = ContextBuffer(2001, self.engine.policy)

        messages = self._create_messages((
            (3001, "Silver lanterns"),
            (3002, "Cross the sky"),
        ))

        for message in messages:
            buffer.add(message, message.timestamp)

        initial = buffer.snapshot(self.now + timedelta(seconds=1))

        self.assertEqual(
            len(self.engine.detect_contextual(initial)),
            1,
        )

        expired = buffer.snapshot(self.now + timedelta(seconds=32))

        self.assertEqual(
            self.engine.detect_contextual(expired),
            (),
        )
