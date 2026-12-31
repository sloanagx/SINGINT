"""Configuration policy for moderation alert suppression."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AlertPolicy:
    """Define duplicate suppression and cooldown limits."""

    duplicate_window_seconds: int = 300
    song_cooldown_seconds: int = 30
    max_alert_records: int = 1000

    def __post_init__(self) -> None:
        """Validate alert policy settings."""
        if self.duplicate_window_seconds < 1:
            raise ValueError(
                "Duplicate window must be positive."
            )

        if self.song_cooldown_seconds < 0:
            raise ValueError(
                "Song cooldown cannot be negative."
            )

        if self.max_alert_records < 1:
            raise ValueError(
                "Maximum alert records must be positive."
            )