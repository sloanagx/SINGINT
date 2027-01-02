"""Temporary message context management for SINGINT."""

from collections import deque
from datetime import datetime, timedelta, timezone

from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


class ContextBuffer:
    """Maintain a bounded collection of recent channel messages."""

    def __init__(
        self,
        channel_id: int,
        policy: DetectionPolicy,
    ) -> None:
        """Initialize an isolated channel context buffer."""
        if channel_id < 1:
            raise ValueError("Channel ID must be positive.")

        self.channel_id = channel_id
        self.policy = policy

        self._messages: deque[ContextMessage] = deque(
            maxlen=policy.max_buffered_messages
        )

        self._completed_message_id: int | None = None

    def expire(self, now: datetime | None = None) -> None:
        """Remove messages outside the configured context window."""
        if now is None:
            now = datetime.now(timezone.utc)

        if now.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware.")

        cutoff = now - timedelta(
            seconds=self.policy.context_window_seconds
        )

        while self._messages and self._messages[0].timestamp <= cutoff:
            self._messages.popleft()

    def add(
        self,
        message: ContextMessage,
        now: datetime | None = None,
    ) -> bool:
        """Add an eligible message to the context buffer."""
        if message.channel_id != self.channel_id:
            return False

        if now is None:
            now = datetime.now(timezone.utc)

        self.expire(now)

        age = now - message.timestamp

        if age < timedelta(0):
            return False

        if age >= timedelta(seconds=self.policy.context_window_seconds):
            return False

        if any(
            existing.message_id == message.message_id
            for existing in self._messages
        ):
            return False

        if self._messages and message.timestamp < self._messages[-1].timestamp:
            return False

        self._messages.append(message)
        return True

    def mark_completed(self) -> None:
        """Mark all current messages as completed evidence."""
        if self._messages:
            self._completed_message_id = self._messages[-1].message_id

    def snapshot(
        self,
        now: datetime | None = None,
    ) -> tuple[ContextMessage, ...]:
        """Return an immutable snapshot of current messages."""
        self.expire(now)
        return tuple(self._messages)

    def active_snapshot(
        self,
        now: datetime | None = None,
    ) -> tuple[ContextMessage, ...]:
        """Return messages received after the last completed detection."""
        messages = self.snapshot(now)

        if self._completed_message_id is None:
            return messages

        for index, message in enumerate(messages):
            if message.message_id == self._completed_message_id:
                return messages[index + 1:]

        return messages

    def clear(self) -> None:
        """Immediately discard all buffered messages and boundaries."""
        self._messages.clear()
        self._completed_message_id = None