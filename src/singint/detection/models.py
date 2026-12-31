"""Data models for SINGINT's detection engine."""

from dataclasses import dataclass, field
from datetime import datetime

from singint.detection.normalizer import normalize_text


@dataclass(frozen=True, slots=True)
class Song:
    """Identify a song and its performing artist."""

    title: str
    artist: str
    song_id: str | None = None


@dataclass(frozen=True, slots=True)
class LyricCandidate:
    """Represent a candidate lyric segment for comparison."""

    song: Song
    text: str = field(repr=False)
    line_index: int = 0


@dataclass(frozen=True, slots=True)
class MatchResult:
    """Represent a scored similarity match."""

    candidate: LyricCandidate
    score: float

    def __post_init__(self) -> None:
        """Ensure similarity scores remain within valid bounds."""
        if not 0.0 <= self.score <= 100.0:
            raise ValueError("Match score must be between 0 and 100.")

@dataclass(frozen=True, slots=True)
class ContextMessage:
    """Represent a normalized message retained for contextual analysis."""

    message_id: int
    channel_id: int
    author_id: int
    timestamp: datetime
    text: str = field(repr=False)

    def __post_init__(self) -> None:
        """Validate message metadata and normalize its contents."""
        if self.message_id < 1:
            raise ValueError("Message ID must be positive.")

        if self.channel_id < 1:
            raise ValueError("Channel ID must be positive.")

        if self.author_id < 1:
            raise ValueError("Author ID must be positive.")

        if self.timestamp.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware.")

        normalized = normalize_text(self.text)

        if not normalized:
            raise ValueError("Message must contain analyzable text.")

        object.__setattr__(self, "text", normalized)