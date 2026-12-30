"""Contextual similarity matching for SINGINT."""

from dataclasses import dataclass

from singint.detection.assembler import AssembledPhrase, assemble_phrases
from singint.detection.matcher import match_candidate
from singint.detection.models import ContextMessage, LyricCandidate, MatchResult
from singint.detection.policy import DetectionPolicy


@dataclass(frozen=True, slots=True)
class ContextualMatch:
    """Associate an assembled phrase with a similarity result."""

    phrase: AssembledPhrase
    match: MatchResult


def match_context(
    messages: tuple[ContextMessage, ...],
    candidate: LyricCandidate,
    policy: DetectionPolicy,
) -> tuple[ContextualMatch, ...]:
    """Find assembled phrases meeting contextual similarity thresholds."""
    phrases = assemble_phrases(messages, policy)
    matches: list[ContextualMatch] = []

    for phrase in phrases:
        result = match_candidate(phrase.text, candidate)

        if result.score >= policy.min_contextual_similarity:
            matches.append(
                ContextualMatch(
                    phrase=phrase,
                    match=result,
                )
            )

    matches.sort(
        key=lambda item: item.match.score,
        reverse=True,
    )

    return tuple(matches)