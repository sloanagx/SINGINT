"""Data models for SINGINT's detection engine."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Song:
    """Identify a song and its performing artist."""

    title: str
    artist: str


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