"""Tests for SINGINT reference catalog searching."""

import unittest
from pathlib import Path

from singint.detection.catalog import ReferenceCatalog, load_catalog
from singint.detection.models import LyricCandidate, MatchResult, Song
from singint.detection.search import search_catalog


class TestCatalogSearch(unittest.TestCase):
    """Verify independent reference catalog searching."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the development catalog once for all tests."""
        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "development"
            / "catalog.json"
        )

        cls.catalog = load_catalog(path)

    def test_exact_song_identification(self) -> None:
        results = search_catalog(
            "Silver lanterns cross the sky",
            self.catalog,
            minimum_score=80.0,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].candidate.song.song_id, "dev-001")
        self.assertEqual(results[0].score, 100.0)

    def test_result_types(self) -> None:
        results = search_catalog(
            "Silver lanterns cross the sky",
            self.catalog,
        )

        self.assertIsInstance(results, tuple)
        self.assertIsInstance(results[0], MatchResult)

    def test_normalized_identification(self) -> None:
        results = search_catalog(
            "SILVER 🎶 LANTERNS CROSS THE SKY!!!",
            self.catalog,
        )

        self.assertEqual(results[0].score, 100.0)

    def test_misspelled_identification(self) -> None:
        results = search_catalog(
            "Silver lanturns cross teh sky",
            self.catalog,
            minimum_score=80.0,
        )

        self.assertEqual(results[0].candidate.song.song_id, "dev-001")
        self.assertGreater(results[0].score, 90.0)

    def test_reference_line_identification(self) -> None:
        results = search_catalog(
            "Electric echoes travel underground",
            self.catalog,
        )

        self.assertEqual(results[0].candidate.song.song_id, "dev-002")
        self.assertEqual(results[0].candidate.line_index, 1)

    def test_artist_identification(self) -> None:
        results = search_catalog(
            "Copper shadows stretch across the water",
            self.catalog,
        )

        self.assertEqual(
            results[0].candidate.song.artist,
            "Northern Meridian",
        )

    def test_conversational_reference_discovered(self) -> None:
        results = search_catalog(
            "What are we doing tomorrow?",
            self.catalog,
        )

        self.assertEqual(results[0].score, 100.0)
        self.assertEqual(results[0].candidate.song.song_id, "dev-003")

    def test_unrelated_message(self) -> None:
        results = search_catalog(
            "Anyone want to play a game?",
            self.catalog,
            minimum_score=80.0,
        )

        self.assertEqual(results, ())

    def test_empty_messages(self) -> None:
        for message in ("", "   ", "🎶🎤", "!!!"):
            with self.subTest(message=message):
                self.assertEqual(
                    search_catalog(message, self.catalog),
                    (),
                )

    def test_descending_score_order(self) -> None:
        results = search_catalog(
            "Silver lanterns cross the sky",
            self.catalog,
        )

        scores = [result.score for result in results]

        self.assertGreater(len(scores), 1)
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_minimum_score_enforcement(self) -> None:
        results = search_catalog(
            "Silver lanturns cross teh sky",
            self.catalog,
            minimum_score=95.0,
        )

        self.assertEqual(results, ())

    def test_exact_score_threshold(self) -> None:
        results = search_catalog(
            "Silver lanterns cross the sky",
            self.catalog,
            minimum_score=100.0,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].score, 100.0)

    def test_invalid_minimum_score(self) -> None:
        for score in (-1.0, 100.1, float("inf"), float("nan")):
            with self.subTest(score=score):
                with self.assertRaises(ValueError):
                    search_catalog("Example", self.catalog, score)

    def test_identical_references_preserved(self) -> None:
        first_song = Song("First Song", "Artist A", "test-001")
        second_song = Song("Second Song", "Artist B", "test-002")

        catalog = ReferenceCatalog(
            schema_version=1,
            songs=(first_song, second_song),
            candidates=(
                LyricCandidate(first_song, "Shared reference phrase"),
                LyricCandidate(second_song, "Shared reference phrase"),
            ),
        )

        results = search_catalog(
            "Shared reference phrase",
            catalog,
            minimum_score=100.0,
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(
            {result.candidate.song.song_id for result in results},
            {"test-001", "test-002"},
        )