"""Tests for SINGINT overlapping evidence resolution."""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from singint.detection.assembler import AssembledPhrase
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.models import (
    ContextMessage,
    LyricCandidate,
    MatchResult,
    Song,
)
from singint.detection.policy import DetectionPolicy
from singint.detection.resolver import resolve_overlaps


class TestOverlapResolver(unittest.TestCase):
    """Verify overlapping contextual evidence resolution."""

    def setUp(self) -> None:
        self.policy = DetectionPolicy()
        self.candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text="Silver lanterns cross the sky",
        )

        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        self.messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=3001,
                timestamp=now + timedelta(seconds=index),
                text=f"Fragment {index + 1}",
            )
            for index in range(6)
        )

    def _create_match(
        self,
        start: int,
        end: int,
        score: float,
        candidate: LyricCandidate | None = None,
    ) -> ContextualMatch:
        """Create controlled evidence for resolver testing."""
        return ContextualMatch(
            phrase=AssembledPhrase(self.messages[start:end]),
            match=MatchResult(
                candidate=candidate or self.candidate,
                score=score,
            ),
        )

    def test_empty_matches(self) -> None:
        self.assertEqual(resolve_overlaps((), self.policy), ())

    def test_single_match_preserved(self) -> None:
        match = self._create_match(0, 3, 95.0)

        self.assertEqual(
            resolve_overlaps((match,), self.policy),
            (match,),
        )

    def test_strongest_overlap_retained(self) -> None:
        strong = self._create_match(0, 4, 100.0)
        weak = self._create_match(1, 4, 86.27)

        result = resolve_overlaps((strong, weak), self.policy)

        self.assertEqual(result, (strong,))

    def test_input_order_independence(self) -> None:
        strong = self._create_match(0, 4, 100.0)
        weak = self._create_match(1, 4, 86.27)

        result = resolve_overlaps((weak, strong), self.policy)

        self.assertEqual(result, (strong,))

    def test_equal_scores_prefer_fewer_fragments(self) -> None:
        longer = self._create_match(0, 4, 95.0)
        shorter = self._create_match(1, 4, 95.0)

        result = resolve_overlaps((longer, shorter), self.policy)

        self.assertEqual(result, (shorter,))

    def test_independent_matches_preserved(self) -> None:
        first = self._create_match(0, 3, 98.0)
        second = self._create_match(3, 6, 95.0)

        result = resolve_overlaps((first, second), self.policy)

        self.assertEqual(result, (first, second))

    def test_different_songs_preserved(self) -> None:
        other_candidate = replace(
            self.candidate,
            song=Song("Another Song", "Another Artist"),
        )

        first = self._create_match(0, 4, 98.0)
        second = self._create_match(1, 4, 95.0, other_candidate)

        result = resolve_overlaps((first, second), self.policy)

        self.assertEqual(len(result), 2)

    def test_different_reference_lines_preserved(self) -> None:
        other_candidate = replace(
            self.candidate,
            line_index=1,
        )

        first = self._create_match(0, 4, 98.0)
        second = self._create_match(1, 4, 95.0, other_candidate)

        result = resolve_overlaps((first, second), self.policy)

        self.assertEqual(len(result), 2)

    def test_duplicate_match_removed(self) -> None:
        match = self._create_match(0, 4, 100.0)

        result = resolve_overlaps((match, match), self.policy)

        self.assertEqual(result, (match,))

    def test_resolution_disabled(self) -> None:
        policy = replace(
            self.policy,
            resolve_overlapping_matches=False,
        )

        first = self._create_match(0, 4, 95.0)
        second = self._create_match(1, 4, 100.0)

        matches = (first, second)

        self.assertEqual(resolve_overlaps(matches, policy), matches)

    def test_shared_single_message(self) -> None:
        first = self._create_match(0, 3, 98.0)
        second = self._create_match(2, 5, 90.0)

        result = resolve_overlaps((first, second), self.policy)

        self.assertEqual(result, (first,))


if __name__ == "__main__":
    unittest.main()