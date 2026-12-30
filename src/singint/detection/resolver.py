"""Overlapping contextual evidence resolution for SINGINT."""

from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.policy import DetectionPolicy


def resolve_overlaps(
    matches: tuple[ContextualMatch, ...],
    policy: DetectionPolicy,
) -> tuple[ContextualMatch, ...]:
    """Retain the strongest non-overlapping contextual matches."""
    if not policy.resolve_overlapping_matches:
        return matches

    ranked_matches = sorted(
        matches,
        key=lambda item: (
            -item.match.score,
            len(item.phrase.messages),
        ),
    )

    accepted: list[ContextualMatch] = []

    for current in ranked_matches:
        current_ids = set(current.phrase.message_ids)

        overlaps = any(
            current.match.candidate == existing.match.candidate
            and not current_ids.isdisjoint(existing.phrase.message_ids)
            for existing in accepted
        )

        if not overlaps:
            accepted.append(current)

    return tuple(accepted)