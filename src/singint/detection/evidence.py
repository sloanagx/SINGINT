"""Evidence evaluation for SINGINT detection."""

from dataclasses import dataclass

from singint.detection.distinctiveness import (
    DistinctivenessResult,
    evaluate_distinctiveness,
)
from singint.detection.matcher import match_candidate
from singint.detection.models import LyricCandidate, MatchResult
from singint.detection.normalizer import normalize_text
from singint.detection.policy import DetectionPolicy


@dataclass(frozen=True, slots=True)
class StandaloneEvidence:
    """Represent evidence collected from a single message."""

    match: MatchResult
    word_count: int
    character_count: int
    meets_minimum_requirements: bool
    distinctiveness: DistinctivenessResult

    @property
    def qualifies_as_standalone(self) -> bool:
        """Determine whether all standalone evidence checks pass."""
        return (
            self.meets_minimum_requirements
            and self.distinctiveness.meets_requirements
        )


def evaluate_standalone(
    message: str,
    candidate: LyricCandidate,
    policy: DetectionPolicy,
) -> StandaloneEvidence:
    """Evaluate whether a message meets standalone thresholds."""
    normalized = normalize_text(message)
    words = normalized.split()

    word_count = len(words)
    character_count = sum(len(word) for word in words)

    match = match_candidate(message, candidate)
    distinctiveness = evaluate_distinctiveness(message, policy)

    meets_requirements = (
        word_count >= policy.min_standalone_words
        and character_count >= policy.min_standalone_characters
        and match.score >= policy.min_standalone_similarity
    )

    return StandaloneEvidence(
        match=match,
        word_count=word_count,
        character_count=character_count,
        meets_minimum_requirements=meets_requirements,
        distinctiveness=distinctiveness,
    )
