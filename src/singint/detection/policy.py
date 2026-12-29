"""Configurable detection thresholds for SINGINT."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DetectionPolicy:
    """Define thresholds for evaluating singing evidence."""

    min_standalone_words: int = 5
    min_standalone_characters: int = 20
    min_standalone_similarity: float = 90.0
    min_contextual_similarity: float = 80.0
    context_window_seconds: int = 30
    min_sequential_matches: int = 2
    min_unique_words: int = 4
    min_word_diversity: float = 0.60
    suppress_common_phrases: bool = True

    def __post_init__(self) -> None:
        """Validate detection policy settings."""
        if self.min_standalone_words < 1:
            raise ValueError("Minimum word count must be positive.")

        if self.min_standalone_characters < 1:
            raise ValueError("Minimum character count must be positive.")

        if not 0.0 <= self.min_standalone_similarity <= 100.0:
            raise ValueError(
                "Standalone similarity must be between 0 and 100."
            )

        if not 0.0 <= self.min_contextual_similarity <= 100.0:
            raise ValueError(
                "Contextual similarity must be between 0 and 100."
            )

        if self.min_contextual_similarity > self.min_standalone_similarity:
            raise ValueError(
                "Contextual similarity cannot exceed standalone similarity."
            )

        if self.context_window_seconds < 1:
            raise ValueError("Context window must be positive.")

        if self.min_sequential_matches < 2:
            raise ValueError(
                "Sequential matching requires at least two matches."
            )
        if self.min_unique_words < 1:
            raise ValueError(
                "Minimum unique word count must be positive."
            )

        if not 0.0 <= self.min_word_diversity <= 1.0:
            raise ValueError(
                "Word diversity must be between 0 and 1."
            )

        if not isinstance(self.suppress_common_phrases, bool):
            raise ValueError(
                "Common phrase suppression must be a Boolean."
            )