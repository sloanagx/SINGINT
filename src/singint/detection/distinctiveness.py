"""Phrase distinctiveness evaluation for SINGINT."""

from dataclasses import dataclass

from singint.detection.normalizer import normalize_text
from singint.detection.policy import DetectionPolicy


COMMON_PHRASES = frozenset(
    normalize_text(phrase)
    for phrase in (
        "What are we doing tomorrow?",
        "I don't know what happened.",
        "What do you mean by that?",
        "I will be right back.",
        "How are you doing today?",
        "Let me know what you think.",
        "I have no idea what happened.",
        "What time are we leaving?",
    )
)


@dataclass(frozen=True, slots=True)
class DistinctivenessResult:
    """Represent the distinctiveness of a normalized phrase."""

    unique_word_count: int
    word_diversity: float
    is_common_phrase: bool
    meets_requirements: bool


def evaluate_distinctiveness(
    text: str,
    policy: DetectionPolicy,
    common_phrases: frozenset[str] = COMMON_PHRASES,
) -> DistinctivenessResult:
    """Evaluate lexical diversity and common phrase membership."""
    normalized = normalize_text(text)
    words = normalized.split()

    unique_word_count = len(set(words))
    word_diversity = unique_word_count / len(words) if words else 0.0
    is_common_phrase = normalized in common_phrases

    meets_requirements = (
        unique_word_count >= policy.min_unique_words
        and word_diversity >= policy.min_word_diversity
        and not (policy.suppress_common_phrases and is_common_phrase)
    )

    return DistinctivenessResult(
        unique_word_count=unique_word_count,
        word_diversity=word_diversity,
        is_common_phrase=is_common_phrase,
        meets_requirements=meets_requirements,
    )