"""Tests for repeated reference consolidation."""

import unittest
from dataclasses import replace

from singint.detection.models import Song, LyricCandidate, MatchResult
from singint.detection.pipeline import (
    DetectionResult,
    DetectionType,
    consolidate_detections,
)


class TestConsolidation(unittest.TestCase):
    """Verify safe consolidation of repeated reference matches."""

    def setUp(self) -> None:
        self.song = Song("Silver Lanterns", "Example Artist")

    def make_result(
        self,
        index: int = 0,
        score: float = 100.0,
        text: str = "Example reference",
    ) -> DetectionResult:
        """Create a simulated detection."""
        return DetectionResult(
            match=MatchResult(
                LyricCandidate(self.song, text, index),
                score,
            ),
            detection_type=DetectionType.STANDALONE,
            channel_id=2001,
            message_ids=(1001,),
            participant_ids=frozenset({3001}),
        )

    def test_empty_results(self) -> None:
        self.assertEqual(consolidate_detections(()), ())

    def test_single_result(self) -> None:
        result = self.make_result()
        self.assertEqual(consolidate_detections((result,)), (result,))

    def test_repeated_references(self) -> None:
        results = tuple(self.make_result(i) for i in (18, 38, 46))
        combined = consolidate_detections(results)
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0].matching_line_numbers, (19, 39, 47))

    def test_sorted_indices(self) -> None:
        results = tuple(self.make_result(i) for i in (46, 18, 38))
        combined = consolidate_detections(results)
        self.assertEqual(combined[0].matching_line_indices, (18, 38, 46))

    def test_duplicate_indices_removed(self) -> None:
        results = tuple(self.make_result(i) for i in (2, 2, 2))
        combined = consolidate_detections(results)
        self.assertEqual(combined[0].matching_line_indices, (2,))

    def test_strongest_score_retained(self) -> None:
        results = (
            self.make_result(0, 91.0),
            self.make_result(1, 98.0),
        )
        combined = consolidate_detections(results)
        self.assertEqual(combined[0].match.score, 98.0)

    def test_normalized_references(self) -> None:
        results = (
            self.make_result(0, text="Example reference"),
            self.make_result(1, text="EXAMPLE REFERENCE!!!"),
        )
        self.assertEqual(len(consolidate_detections(results)), 1)

    def test_different_references(self) -> None:
        results = (
            self.make_result(0, text="First reference"),
            self.make_result(1, text="Second reference"),
        )
        self.assertEqual(len(consolidate_detections(results)), 2)

    def test_different_songs(self) -> None:
        first = self.make_result()
        self.song = Song("Another Song", "Another Artist")
        second = self.make_result()
        self.assertEqual(len(consolidate_detections((first, second))), 2)

    def test_different_channels(self) -> None:
        first = self.make_result()
        second = replace(first, channel_id=2002)
        self.assertEqual(len(consolidate_detections((first, second))), 2)

    def test_different_participants(self) -> None:
        first = self.make_result()
        second = replace(first, participant_ids=frozenset({3002}))
        self.assertEqual(len(consolidate_detections((first, second))), 2)

    def test_different_messages(self) -> None:
        first = self.make_result()
        second = replace(first, message_ids=(1002,))
        self.assertEqual(len(consolidate_detections((first, second))), 2)

    def test_different_detection_types(self) -> None:
        first = self.make_result()
        second = replace(first, detection_type=DetectionType.FRAGMENTED)
        self.assertEqual(len(consolidate_detections((first, second))), 2)

    def test_idempotence(self) -> None:
        results = tuple(self.make_result(i) for i in (1, 2, 3))
        combined = consolidate_detections(results)
        self.assertEqual(consolidate_detections(combined), combined)


if __name__ == "__main__":
    unittest.main()