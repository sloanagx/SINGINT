"""Individual contribution analysis for contextual matches."""

from dataclasses import dataclass

from singint.detection.alignment import (
    AttributionStatus,
    align_words,
    classify_reference_words,
)
from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.matcher import match_candidate
from singint.detection.policy import DetectionPolicy

@dataclass(frozen=True, slots=True)
class MessageContribution:
    """Represent an individual message's similarity contribution."""

    message_id: int
    author_id: int
    original_score: float
    reduced_score: float

    @property
    def improvement(self) -> float:
        """Calculate the similarity gained by including this message."""
        return self.original_score - self.reduced_score


def analyze_contributions(
    contextual_match: ContextualMatch,
) -> tuple[MessageContribution, ...]:
    """Measure each message's contribution to a contextual match."""
    messages = contextual_match.phrase.messages
    candidate = contextual_match.match.candidate
    original_score = contextual_match.match.score

    contributions: list[MessageContribution] = []

    for index, message in enumerate(messages):
        remaining_text = " ".join(
            other.text
            for position, other in enumerate(messages)
            if position != index
        )

        reduced_match = match_candidate(
            remaining_text,
            candidate,
        )

        contributions.append(
            MessageContribution(
                message_id=message.message_id,
                author_id=message.author_id,
                original_score=original_score,
                reduced_score=reduced_match.score,
            )
        )

    return tuple(contributions)

@dataclass(frozen=True, slots=True)
class ParticipantEvidence:
    """Represent aggregated evidence for an individual participant."""

    author_id: int
    message_ids: tuple[int, ...]
    matched_word_count: int
    original_score: float
    reduced_score: float
    confirmed_word_count: int = 0
    ambiguous_word_count: int = 0

    @property
    def improvement(self) -> float:
        """Calculate the participant's overall similarity contribution."""
        return self.original_score - self.reduced_score


def aggregate_participants(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy | None = None,
) -> tuple[ParticipantEvidence, ...]:
    """Aggregate contextual evidence by individual author."""
    messages = contextual_match.phrase.messages
    candidate = contextual_match.match.candidate
    alignments = align_words(contextual_match, policy)
    classifications = classify_reference_words(
        contextual_match,
        policy,
    )
    participants: list[ParticipantEvidence] = []

    for author_id in dict.fromkeys(message.author_id for message in messages):
        message_ids = tuple(
            message.message_id
            for message in messages
            if message.author_id == author_id
        )
        matched_word_count = sum(
            1 for alignment in alignments if alignment.author_id == author_id
        )
        confirmed_word_count = sum(
            1
            for item in classifications
            if item.status == AttributionStatus.CONFIRMED
            and author_id in item.possible_author_ids
        )

        ambiguous_word_count = sum(
            1
            for item in classifications
            if item.status == AttributionStatus.AMBIGUOUS
            and author_id in item.possible_author_ids
        )
        remaining_text = " ".join(
            message.text for message in messages if message.author_id != author_id
        )
        reduced_match = match_candidate(remaining_text, candidate)
        participants.append(
            ParticipantEvidence(
                author_id=author_id,
                message_ids=message_ids,
                matched_word_count=matched_word_count,
                original_score=contextual_match.match.score,
                reduced_score=reduced_match.score,
                confirmed_word_count=confirmed_word_count,
                ambiguous_word_count=ambiguous_word_count,
            )
        )

    return tuple(participants)

def is_eligible_participant(
    participant: ParticipantEvidence,
    policy: DetectionPolicy,
) -> bool:
    """Determine eligibility using conservative attribution rules."""
    credited_words = (
        participant.matched_word_count
        if policy.allow_ambiguous_word_credit
        else participant.confirmed_word_count
    )

    return (
        credited_words >= policy.min_participant_matching_words
        and participant.improvement
        >= policy.min_contribution_improvement
    )

def select_eligible_participants(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy,
) -> tuple[ParticipantEvidence, ...]:
    """Select participants meeting individual evidence thresholds."""
    participants = aggregate_participants(contextual_match, policy)

    return tuple(
        participant
        for participant in participants
        if is_eligible_participant(participant, policy)
    )

def all_fragments_contribute(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy,
) -> bool:
    """Require every fragment to contribute an aligned word."""
    alignments = align_words(contextual_match, policy)

    contributing_ids = {
        alignment.message_id
        for alignment in alignments
    }

    return all(
        message.message_id in contributing_ids
        for message in contextual_match.phrase.messages
    )
