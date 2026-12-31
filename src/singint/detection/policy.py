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
    max_buffered_messages: int = 25
    max_fragments: int = 4
    min_contribution_improvement: float = 5.0
    min_participant_matching_words: int = 2
    resolve_overlapping_matches: bool = True
    max_alignment_phrase_words: int = 100
    max_alignment_reference_words: int = 100
    allow_ambiguous_word_credit: bool = False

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

        if self.max_buffered_messages < 2:
            raise ValueError(
                "Context buffer must support at least two messages."
            )


        if self.max_fragments < 2:
            raise ValueError(
                "Fragment assembly requires at least two fragments."
            )

        if self.max_fragments > self.max_buffered_messages:
            raise ValueError(
                "Maximum fragments cannot exceed buffer capacity."
            )

        if self.min_sequential_matches > self.max_buffered_messages:
            raise ValueError(
                "Minimum sequential matches cannot exceed buffer capacity."
            )

        if not 0.0 <= self.min_contribution_improvement <= 100.0:
            raise ValueError(
                "Contribution improvement must be between 0 and 100."
            )

        if self.min_participant_matching_words < 1:
            raise ValueError(
                "Minimum participant matching words must be positive."
            )

        if not isinstance(self.resolve_overlapping_matches, bool):
            raise ValueError(
                "Overlap resolution must be a Boolean."
            )

        if self.max_alignment_phrase_words < 1:
            raise ValueError(
                "Maximum alignment phrase words must be positive."
            )

        if self.max_alignment_reference_words < 1:
            raise ValueError(
                "Maximum alignment reference words must be positive."
            )

        if not isinstance(self.allow_ambiguous_word_credit, bool):
            raise ValueError(
                "Ambiguous word credit must be a Boolean."
            )