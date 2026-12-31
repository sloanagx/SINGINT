"""Live message detection pipeline for SINGINT."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from singint.detection.context import ContextBuffer
from singint.detection.engine import DetectionEngine
from singint.detection.models import ContextMessage, MatchResult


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
            buffer.snapshot(now)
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

        results.sort(
            key=lambda result: result.match.score,
            reverse=True,
        )

        return tuple(results)

    def expire(self, now: datetime | None = None) -> None:
        """Remove expired messages from every monitored channel."""
        for buffer in self._buffers.values():
            buffer.expire(now)

    def clear(self) -> None:
        """Immediately discard all retained message context."""
        for buffer in self._buffers.values():
            buffer.clear()