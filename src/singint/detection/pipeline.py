"""Live message detection pipeline for SINGINT."""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from singint.detection.context import ContextBuffer
from singint.detection.engine import DetectionEngine
from singint.detection.models import ContextMessage, MatchResult
from singint.detection.normalizer import normalize_text


class DetectionType(Enum):
    """Identify how a potential singing match was detected."""

    STANDALONE = "standalone"
    FRAGMENTED = "fragmented"
    COLLABORATIVE = "collaborative"


@dataclass(frozen=True, slots=True)
class DetectionResult:
    """Represent a consolidated detection result."""

    match: MatchResult
    detection_type: DetectionType
    channel_id: int
    message_ids: tuple[int, ...]
    participant_ids: frozenset[int]
    matching_line_indices: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        """Preserve the original reference position by default."""
        if not self.matching_line_indices:
            object.__setattr__(
                self,
                "matching_line_indices",
                (self.match.candidate.line_index,),
            )

    @property
    def matching_line_numbers(self) -> tuple[int, ...]:
        """Return human-readable, one-based reference positions."""
        return tuple(
            index + 1 for index in self.matching_line_indices
        )

def consolidate_detections(
    results: tuple[DetectionResult, ...],
) -> tuple[DetectionResult, ...]:
    """Combine repeated references supported by identical evidence."""
    grouped: dict[tuple, list[DetectionResult]] = {}

    for result in results:
        candidate = result.match.candidate

        key = (
            candidate.song,
            normalize_text(candidate.text),
            result.detection_type,
            result.channel_id,
            result.message_ids,
            result.participant_ids,
        )

        grouped.setdefault(key, []).append(result)

    consolidated: list[DetectionResult] = []

    for group in grouped.values():
        strongest = max(
            group,
            key=lambda result: result.match.score,
        )

        indices = tuple(sorted({
            index
            for result in group
            for index in result.matching_line_indices
        }))

        consolidated.append(
            replace(
                strongest,
                matching_line_indices=indices,
            )
        )

    consolidated.sort(
        key=lambda result: result.match.score,
        reverse=True,
    )

    return tuple(consolidated)

class DetectionPipeline:
    """Coordinate authorized channel buffers and detection."""

    def __init__(
        self,
        engine: DetectionEngine,
        channel_ids: tuple[int, ...],
    ) -> None:
        """Initialize independent buffers for monitored channels."""
        self.engine = engine

        self._buffers = {
            channel_id: ContextBuffer(channel_id, engine.policy)
            for channel_id in channel_ids
        }

    def process_message(
        self,
        message: ContextMessage,
        now: datetime | None = None,
    ) -> tuple[DetectionResult, ...]:
        """Process an authorized message and return detection results."""
        buffer = self._buffers.get(message.channel_id)

        if buffer is None:
            return ()

        if not buffer.add(message, now):
            return ()

        results: list[DetectionResult] = []

        standalone = self.engine.detect_standalone(message.text)

        for evidence in standalone:
            results.append(
                DetectionResult(
                    match=evidence.match,
                    detection_type=DetectionType.STANDALONE,
                    channel_id=message.channel_id,
                    message_ids=(message.message_id,),
                    participant_ids=frozenset({message.author_id}),
                )
            )

        standalone_candidates = {
            result.match.candidate for result in results
        }

        contextual = self.engine.detect_contextual(
            buffer.active_snapshot(now)
        )

        for detection in contextual:
            match = detection.contextual_match.match

            if match.candidate in standalone_candidates:
                continue

            participant_ids = frozenset(
                participant.author_id
                for participant in detection.participants
            )

            if message.author_id not in participant_ids:
                continue

            detection_type = (
                DetectionType.COLLABORATIVE
                if detection.is_collaborative
                else DetectionType.FRAGMENTED
            )

            results.append(
                DetectionResult(
                    match=match,
                    detection_type=detection_type,
                    channel_id=message.channel_id,
                    message_ids=detection.contextual_match.phrase.message_ids,
                    participant_ids=participant_ids,
                )
            )

        consolidated = consolidate_detections(tuple(results))

        if any(result.match.score == 100.0 for result in consolidated):
            buffer.mark_completed()

        return consolidated

    def expire(self, now: datetime | None = None) -> None:
        """Remove expired messages from every monitored channel."""
        for buffer in self._buffers.values():
            buffer.expire(now)

    def clear(self) -> None:
        """Immediately discard all retained message context."""
        for buffer in self._buffers.values():
            buffer.clear()