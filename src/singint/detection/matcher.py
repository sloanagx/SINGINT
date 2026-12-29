"""Text similarity matching for SINGINT."""

from rapidfuzz import fuzz

from singint.detection.models import LyricCandidate, MatchResult
from singint.detection.normalizer import normalize_text


def match_candidate(
    message: str,
    candidate: LyricCandidate,
) -> MatchResult:
    """Compare a message against a normalized lyric candidate."""
    normalized_message = normalize_text(message)
    normalized_candidate = normalize_text(candidate.text)

    if not normalized_message or not normalized_candidate:
        return MatchResult(candidate=candidate, score=0.0)

    score = fuzz.ratio(
        normalized_message,
        normalized_candidate,
    )

    return MatchResult(candidate=candidate, score=score)