"""Tests for SINGINT word-level alignment."""

import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

from singint.detection.alignment import (
    AttributionStatus,
    ReferenceAttribution,
    WordAlignment,
    _build_backward_table,
    _build_forward_table,
    align_words,
    classify_reference_words,
    find_optimal_pairings,
)
from singint.detection.assembler import AssembledPhrase
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.matcher import match_candidate
from singint.detection.models import ContextMessage, LyricCandidate, Song
from singint.detection.attribution import select_eligible_participants
from singint.detection.policy import DetectionPolicy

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

    def test_default_alignment_limits(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(len(align_words(match)), 5)

    def test_exact_alignment_boundaries(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=5,
            max_alignment_reference_words=5,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(len(align_words(match, policy)), 5)

    def test_oversized_phrase_rejected(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=4,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(align_words(match, policy), ())

    def test_oversized_reference_rejected(self) -> None:
        policy = DetectionPolicy(
            max_alignment_reference_words=4,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(align_words(match, policy), ())

    def test_large_phrase_rejected(self) -> None:
        match = self._create_match(
            ("silver " * 500, "lanterns " * 500)
        )

        self.assertEqual(align_words(match), ())

    def test_large_reference_rejected(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky"),
            reference="silver " * 1000,
        )

        self.assertEqual(align_words(match), ())

    def test_phrase_limit_prevents_attribution(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=4,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        participants = select_eligible_participants(match, policy)

        self.assertEqual(participants, ())

    def test_reference_limit_prevents_attribution(self) -> None:
        policy = DetectionPolicy(
            max_alignment_reference_words=4,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        participants = select_eligible_participants(match, policy)

        self.assertEqual(participants, ())

    def test_valid_limits_preserve_attribution(self) -> None:
        policy = DetectionPolicy(
            max_alignment_phrase_words=5,
            max_alignment_reference_words=5,
        )

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        participants = select_eligible_participants(match, policy)

        self.assertEqual(len(participants), 2)

    def test_unique_optimal_pairings(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        pairings = find_optimal_pairings(match)

        self.assertEqual(len(pairings), 5)

    def test_ambiguous_optimal_pairings(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        pairings = find_optimal_pairings(match)

        self.assertEqual(len(pairings), 7)

    def test_competing_authors_identified(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        pairings = find_optimal_pairings(match)

        for index in (0, 1):
            with self.subTest(reference_index=index):
                authors = {
                    item.author_id
                    for item in pairings
                    if item.reference_index == index
                }

                self.assertEqual(authors, {3001, 3002})

    def test_unique_author_preserved(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        pairings = find_optimal_pairings(match)

        for index in (2, 3, 4):
            with self.subTest(reference_index=index):
                authors = {
                    item.author_id
                    for item in pairings
                    if item.reference_index == index
                }

                self.assertEqual(authors, {3003})

    def test_unrelated_words_excluded(self) -> None:
        match = self._create_match(
            ("Hey", "Silver lanterns", "Cross the sky")
        )

        pairings = find_optimal_pairings(match)

        self.assertNotIn(
            3001,
            {item.author_id for item in pairings},
        )

    def test_repeated_reference_words(self) -> None:
        match = self._create_match(
            ("Silver", "lanterns"),
            reference="Silver silver lanterns",
        )

        pairings = find_optimal_pairings(match)

        silver_indices = {
            item.reference_index
            for item in pairings
            if item.phrase_index == 0
        }

        self.assertEqual(silver_indices, {0, 1})

    def test_nonoptimal_pairings_excluded(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver"),
            reference="Silver lanterns",
        )

        pairings = find_optimal_pairings(match)

        self.assertEqual(len(pairings), 2)
        self.assertNotIn(
            3002,
            {item.author_id for item in pairings},
        )

    def test_no_optimal_pairings(self) -> None:
        match = self._create_match(
            ("Purple mountains", "Distant villages")
        )

        self.assertEqual(find_optimal_pairings(match), ())

    def test_optimal_pairing_phrase_limit(self) -> None:
        policy = DetectionPolicy(max_alignment_phrase_words=4)

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(find_optimal_pairings(match, policy), ())

    def test_optimal_pairing_reference_limit(self) -> None:
        policy = DetectionPolicy(max_alignment_reference_words=4)

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(find_optimal_pairings(match, policy), ())

    def test_confirmed_reference_words(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        results = classify_reference_words(match)

        self.assertEqual(len(results), 5)

        for item in results:
            self.assertEqual(item.status, AttributionStatus.CONFIRMED)
            self.assertTrue(item.mandatory)

    def test_ambiguous_competing_authors(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        results = classify_reference_words(match)

        for item in results[:2]:
            self.assertEqual(item.status, AttributionStatus.AMBIGUOUS)
            self.assertEqual(
                item.possible_author_ids,
                frozenset({3001, 3002}),
            )

    def test_unambiguous_remaining_words(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        results = classify_reference_words(match)

        for item in results[2:]:
            self.assertEqual(item.status, AttributionStatus.CONFIRMED)
            self.assertEqual(
                item.possible_author_ids,
                frozenset({3003}),
            )

    def test_repeated_reference_ambiguity(self) -> None:
        match = self._create_match(
            ("Silver", "lanterns"),
            reference="Silver silver lanterns",
        )

        results = classify_reference_words(match)

        for item in results[:2]:
            self.assertFalse(item.mandatory)
            self.assertEqual(item.status, AttributionStatus.AMBIGUOUS)

        self.assertEqual(results[2].status, AttributionStatus.CONFIRMED)

    def test_same_author_repetition(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Silver lanterns", "Cross the sky")
        )

        messages = tuple(
            replace(message, author_id=3001)
            for message in match.phrase.messages
        )

        match = replace(
            match,
            phrase=AssembledPhrase(messages),
        )

        results = classify_reference_words(match)

        self.assertEqual(len(results), 5)

        for item in results:
            self.assertEqual(item.status, AttributionStatus.CONFIRMED)
            self.assertEqual(item.possible_author_ids, frozenset({3001}))

    def test_unmatched_reference_word(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross sky")
        )

        results = classify_reference_words(match)

        self.assertEqual(results[3].status, AttributionStatus.UNMATCHED)
        self.assertFalse(results[3].mandatory)
        self.assertEqual(results[3].possible_author_ids, frozenset())

    def test_completely_unmatched_reference(self) -> None:
        match = self._create_match(
            ("Purple mountains", "Distant villages")
        )

        results = classify_reference_words(match)

        self.assertEqual(len(results), 5)

        for item in results:
            self.assertEqual(item.status, AttributionStatus.UNMATCHED)

    def test_classification_phrase_limit(self) -> None:
        policy = DetectionPolicy(max_alignment_phrase_words=4)

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(classify_reference_words(match, policy), ())

    def test_classification_reference_limit(self) -> None:
        policy = DetectionPolicy(max_alignment_reference_words=4)

        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        self.assertEqual(classify_reference_words(match, policy), ())

    def test_reference_attribution_immutability(self) -> None:
        match = self._create_match(
            ("Silver lanterns", "Cross the sky")
        )

        result = classify_reference_words(match)[0]

        self.assertIsInstance(result, ReferenceAttribution)

        with self.assertRaises(FrozenInstanceError):
            result.mandatory = False

class TestAlignmentTables(unittest.TestCase):
    """Verify forward and backward alignment calculations."""

    def setUp(self) -> None:
        self.phrase = (
            "silver lanterns silver lanterns cross the sky"
        ).split()
        self.reference = "silver lanterns cross the sky".split()

    def test_forward_optimal_length(self) -> None:
        table = _build_forward_table(self.phrase, self.reference)

        self.assertEqual(table[-1][-1], 5)

    def test_backward_optimal_length(self) -> None:
        table = _build_backward_table(self.phrase, self.reference)

        self.assertEqual(table[0][0], 5)

    def test_table_dimensions(self) -> None:
        for builder in (_build_forward_table, _build_backward_table):
            with self.subTest(builder=builder.__name__):
                table = builder(self.phrase, self.reference)

                self.assertEqual(len(table), 8)
                self.assertTrue(
                    all(len(row) == 6 for row in table)
                )

    def test_forward_prefix_alignment(self) -> None:
        table = _build_forward_table(self.phrase, self.reference)

        self.assertEqual(table[2][2], 2)
        self.assertEqual(table[4][2], 2)

    def test_backward_suffix_alignment(self) -> None:
        table = _build_backward_table(self.phrase, self.reference)

        self.assertEqual(table[4][2], 3)
        self.assertEqual(table[2][0], 5)

    def test_matching_sequences(self) -> None:
        words = ["silver", "lanterns", "sky"]

        forward = _build_forward_table(words, words)
        backward = _build_backward_table(words, words)

        self.assertEqual(forward[-1][-1], 3)
        self.assertEqual(backward[0][0], 3)

    def test_unrelated_sequences(self) -> None:
        phrase = ["purple", "mountains"]
        reference = ["silver", "lanterns"]

        forward = _build_forward_table(phrase, reference)
        backward = _build_backward_table(phrase, reference)

        self.assertEqual(forward[-1][-1], 0)
        self.assertEqual(backward[0][0], 0)

    def test_repeated_words(self) -> None:
        phrase = ["silver", "silver", "silver"]
        reference = ["silver"]

        forward = _build_forward_table(phrase, reference)
        backward = _build_backward_table(phrase, reference)

        self.assertEqual(forward[-1][-1], 1)
        self.assertEqual(backward[0][0], 1)

    def test_reversed_sequences(self) -> None:
        phrase = ["one", "two", "three"]
        reference = ["three", "two", "one"]

        forward = _build_forward_table(phrase, reference)
        backward = _build_backward_table(phrase, reference)

        self.assertEqual(forward[-1][-1], 1)
        self.assertEqual(backward[0][0], 1)

    def test_empty_sequences(self) -> None:
        for phrase, reference in (
            ([], []),
            (["silver"], []),
            ([], ["silver"]),
        ):
            with self.subTest(phrase=phrase, reference=reference):
                forward = _build_forward_table(phrase, reference)
                backward = _build_backward_table(phrase, reference)

                self.assertEqual(forward[-1][-1], 0)
                self.assertEqual(backward[0][0], 0)

    def test_table_agreement(self) -> None:
        forward = _build_forward_table(self.phrase, self.reference)
        backward = _build_backward_table(self.phrase, self.reference)

        self.assertEqual(forward[-1][-1], backward[0][0])

if __name__ == "__main__":
    unittest.main()