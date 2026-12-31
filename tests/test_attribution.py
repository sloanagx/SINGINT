"""Tests for SINGINT individual contribution analysis."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

from singint.detection.assembler import AssembledPhrase
from singint.detection.attribution import (
    MessageContribution,
    ParticipantEvidence,
    aggregate_participants,
    analyze_contributions,
    is_eligible_participant,
    select_eligible_participants,
)
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.matcher import match_candidate
from singint.detection.models import ContextMessage, LyricCandidate, Song
from singint.detection.policy import DetectionPolicy

class TestContributionAnalysis(unittest.TestCase):
    """Verify individual message contribution measurements."""

    def setUp(self) -> None:
        self.candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text="Silver lanterns cross the sky",
        )

        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        fragments = (
            (3001, "Hey"),
            (3002, "Silver lanterns"),
            (3002, "Cross the sky"),
        )

        messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=author,
                timestamp=now + timedelta(seconds=index),
                text=text,
            )
            for index, (author, text) in enumerate(fragments)
        )

        phrase = AssembledPhrase(messages)

        self.contextual_match = ContextualMatch(
            phrase=phrase,
            match=match_candidate(phrase.text, self.candidate),
        )

        self.contributions = analyze_contributions(
            self.contextual_match
        )

    def test_contribution_count(self) -> None:
        self.assertEqual(len(self.contributions), 3)

    def test_contribution_type(self) -> None:
        for contribution in self.contributions:
            self.assertIsInstance(contribution, MessageContribution)

    def test_message_identity_preserved(self) -> None:
        self.assertEqual(
            [item.message_id for item in self.contributions],
            [1001, 1002, 1003],
        )

    def test_author_identity_preserved(self) -> None:
        self.assertEqual(
            [item.author_id for item in self.contributions],
            [3001, 3002, 3002],
        )

    def test_innocent_bystander_negative_contribution(self) -> None:
        greeting = self.contributions[0]

        self.assertLess(greeting.improvement, 0.0)
        self.assertEqual(greeting.reduced_score, 100.0)

    def test_matching_fragments_positive_contribution(self) -> None:
        for contribution in self.contributions[1:]:
            with self.subTest(message_id=contribution.message_id):
                self.assertGreater(contribution.improvement, 5.0)

    def test_original_score_preserved(self) -> None:
        for contribution in self.contributions:
            self.assertEqual(
                contribution.original_score,
                self.contextual_match.match.score,
            )

    def test_improvement_calculation(self) -> None:
        contribution = MessageContribution(
            message_id=1001,
            author_id=3001,
            original_score=95.0,
            reduced_score=70.0,
        )

        self.assertEqual(contribution.improvement, 25.0)

    def test_zero_contribution(self) -> None:
        contribution = MessageContribution(
            message_id=1001,
            author_id=3001,
            original_score=85.0,
            reduced_score=85.0,
        )

        self.assertEqual(contribution.improvement, 0.0)

    def test_contribution_immutability(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.contributions[0].original_score = 100.0

class TestParticipantAggregation(unittest.TestCase):
    """Verify evidence aggregation across individual authors."""

    def setUp(self) -> None:
        candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text="Silver lanterns cross the sky",
        )

        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        fragments = (
            (3001, "Hey"),
            (3002, "Silver"),
            (3002, "lanterns"),
            (3003, "Cross the sky"),
        )

        messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=author,
                timestamp=now + timedelta(seconds=index),
                text=text,
            )
            for index, (author, text) in enumerate(fragments)
        )

        phrase = AssembledPhrase(messages)

        self.contextual_match = ContextualMatch(
            phrase=phrase,
            match=match_candidate(phrase.text, candidate),
        )

        self.participants = aggregate_participants(
            self.contextual_match
        )

    def test_participant_count(self) -> None:
        self.assertEqual(len(self.participants), 3)

    def test_participant_type(self) -> None:
        for participant in self.participants:
            self.assertIsInstance(participant, ParticipantEvidence)

    def test_author_order_preserved(self) -> None:
        self.assertEqual(
            [item.author_id for item in self.participants],
            [3001, 3002, 3003],
        )

    def test_multiple_messages_aggregated(self) -> None:
        participant = self.participants[1]

        self.assertEqual(participant.author_id, 3002)
        self.assertEqual(participant.message_ids, (1002, 1003))

    def test_matched_word_counts(self) -> None:
        self.assertEqual(
            [item.matched_word_count for item in self.participants],
            [0, 2, 3],
        )

    def test_bystander_negative_contribution(self) -> None:
        bystander = self.participants[0]

        self.assertEqual(bystander.matched_word_count, 0)
        self.assertLess(bystander.improvement, 0.0)
        self.assertEqual(bystander.reduced_score, 100.0)

    def test_contributors_positive_improvement(self) -> None:
        for participant in self.participants[1:]:
            with self.subTest(author_id=participant.author_id):
                self.assertGreater(participant.improvement, 5.0)

    def test_original_similarity_preserved(self) -> None:
        for participant in self.participants:
            self.assertEqual(
                participant.original_score,
                self.contextual_match.match.score,
            )

    def test_author_removal_score(self) -> None:
        participant = self.participants[1]

        expected = match_candidate(
            "Hey cross the sky",
            self.contextual_match.match.candidate,
        )

        self.assertAlmostEqual(
            participant.reduced_score,
            expected.score,
        )

    def test_participant_evidence_immutability(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            self.participants[0].author_id = 9999

    def test_bystander_ineligible(self) -> None:
        policy = DetectionPolicy()

        self.assertFalse(
            is_eligible_participant(self.participants[0], policy)
        )

    def test_contributors_eligible(self) -> None:
        policy = DetectionPolicy()

        for participant in self.participants[1:]:
            with self.subTest(author_id=participant.author_id):
                self.assertTrue(
                    is_eligible_participant(participant, policy)
                )

    def test_insufficient_matching_words(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=1,
            confirmed_word_count=1,
            original_score=95.0,
            reduced_score=60.0,
        )

        self.assertFalse(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_insufficient_improvement(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=4,
            confirmed_word_count=4,
            original_score=95.0,
            reduced_score=93.0,
        )

        self.assertFalse(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_exact_eligibility_boundaries(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=2,
            confirmed_word_count=2,
            original_score=95.0,
            reduced_score=90.0,
        )

        self.assertTrue(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_stricter_participant_policy(self) -> None:
        policy = DetectionPolicy(
            min_participant_matching_words=3,
        )

        eligible = select_eligible_participants(
            self.contextual_match, policy
        )

        self.assertEqual(
            [participant.author_id for participant in eligible],
            [3003],
        )

    def test_integrated_bystander_exclusion(self) -> None:
        eligible = select_eligible_participants(
            self.contextual_match, DetectionPolicy()
        )

        author_ids = [participant.author_id for participant in eligible]

        self.assertNotIn(3001, author_ids)
        self.assertEqual(author_ids, [3002, 3003])

    def test_eligible_participant_message_preservation(self) -> None:
        eligible = select_eligible_participants(
            self.contextual_match, DetectionPolicy()
        )

        self.assertEqual(eligible[0].message_ids, (1002, 1003))
        self.assertEqual(eligible[1].message_ids, (1004,))

    def test_no_eligible_participants(self) -> None:
        policy = DetectionPolicy(
            min_participant_matching_words=10,
        )

        eligible = select_eligible_participants(
            self.contextual_match, policy
        )

        self.assertEqual(eligible, ())

class TestAmbiguousParticipantEvidence(unittest.TestCase):
    """Verify ambiguity-aware participant evidence aggregation."""

    def _aggregate(
        self,
        fragments: tuple[tuple[int, str], ...],
        reference: str = "Silver lanterns cross the sky",
    ) -> tuple[ParticipantEvidence, ...]:
        """Build and evaluate a controlled conversation."""
        candidate = LyricCandidate(
            song=Song("Silver Lanterns", "Example Artist"),
            text=reference,
        )

        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        messages = tuple(
            ContextMessage(
                message_id=1001 + index,
                channel_id=2001,
                author_id=author,
                timestamp=now + timedelta(seconds=index),
                text=text,
            )
            for index, (author, text) in enumerate(fragments)
        )

        phrase = AssembledPhrase(messages)

        match = ContextualMatch(
            phrase=phrase,
            match=match_candidate(phrase.text, candidate),
        )

        return aggregate_participants(match)

    def test_unambiguous_contributions(self) -> None:
        participants = self._aggregate((
            (3001, "Silver lanterns"),
            (3002, "Cross the sky"),
        ))

        self.assertEqual(participants[0].confirmed_word_count, 2)
        self.assertEqual(participants[1].confirmed_word_count, 3)

        for participant in participants:
            self.assertEqual(participant.ambiguous_word_count, 0)

    def test_competing_authors_receive_no_confirmed_credit(self) -> None:
        participants = self._aggregate((
            (3001, "Silver lanterns"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        for participant in participants[:2]:
            self.assertEqual(participant.confirmed_word_count, 0)
            self.assertEqual(participant.ambiguous_word_count, 2)

    def test_uncontested_author_retains_credit(self) -> None:
        participants = self._aggregate((
            (3001, "Silver lanterns"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        self.assertEqual(participants[2].confirmed_word_count, 3)
        self.assertEqual(participants[2].ambiguous_word_count, 0)

    def test_same_author_repetition(self) -> None:
        participants = self._aggregate((
            (3001, "Silver lanterns"),
            (3001, "Silver lanterns"),
            (3001, "Cross the sky"),
        ))

        self.assertEqual(len(participants), 1)
        self.assertEqual(participants[0].confirmed_word_count, 5)
        self.assertEqual(participants[0].ambiguous_word_count, 0)

    def test_innocent_bystander_receives_no_credit(self) -> None:
        participants = self._aggregate((
            (3001, "Hey"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        self.assertEqual(participants[0].confirmed_word_count, 0)
        self.assertEqual(participants[0].ambiguous_word_count, 0)

    def test_repeated_reference_positions(self) -> None:
        participants = self._aggregate(
            (
                (3001, "Silver"),
                (3002, "Lanterns"),
            ),
            reference="Silver silver lanterns",
        )

        self.assertEqual(participants[0].confirmed_word_count, 0)
        self.assertEqual(participants[0].ambiguous_word_count, 2)
        self.assertEqual(participants[1].confirmed_word_count, 1)

    def test_ambiguous_only_participant_rejected(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=2,
            confirmed_word_count=0,
            ambiguous_word_count=2,
            original_score=95.0,
            reduced_score=65.0,
        )

        self.assertFalse(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_insufficient_confirmed_words(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=3,
            confirmed_word_count=1,
            ambiguous_word_count=2,
            original_score=95.0,
            reduced_score=65.0,
        )

        self.assertFalse(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_sufficient_confirmed_words(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=3,
            confirmed_word_count=3,
            ambiguous_word_count=0,
            original_score=95.0,
            reduced_score=65.0,
        )

        self.assertTrue(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_mixed_evidence_with_sufficient_confirmation(self) -> None:
        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=4,
            confirmed_word_count=2,
            ambiguous_word_count=2,
            original_score=95.0,
            reduced_score=65.0,
        )

        self.assertTrue(
            is_eligible_participant(participant, DetectionPolicy())
        )

    def test_ambiguous_credit_override(self) -> None:
        policy = DetectionPolicy(allow_ambiguous_word_credit=True)

        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=2,
            confirmed_word_count=0,
            ambiguous_word_count=2,
            original_score=95.0,
            reduced_score=65.0,
        )

        self.assertTrue(is_eligible_participant(participant, policy))

    def test_ambiguous_credit_cannot_override_improvement(self) -> None:
        policy = DetectionPolicy(allow_ambiguous_word_credit=True)

        participant = ParticipantEvidence(
            author_id=3001,
            message_ids=(1001,),
            matched_word_count=3,
            confirmed_word_count=0,
            ambiguous_word_count=3,
            original_score=95.0,
            reduced_score=94.0,
        )

        self.assertFalse(is_eligible_participant(participant, policy))

    def test_competing_authors_excluded_from_eligibility(self) -> None:
        participants = self._aggregate((
            (3001, "Silver lanterns"),
            (3002, "Silver lanterns"),
            (3003, "Cross the sky"),
        ))

        policy = DetectionPolicy()

        eligible = [
            participant.author_id
            for participant in participants
            if is_eligible_participant(participant, policy)
        ]

        self.assertEqual(eligible, [3003])

if __name__ == "__main__":
    unittest.main()
