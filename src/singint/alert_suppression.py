"""Bounded, in-memory suppression of repeated moderation alerts."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from time import monotonic

from singint.alert_policy import AlertPolicy
from singint.detection.pipeline import DetectionResult


class AlertDecision(Enum):
    """Explain whether an alert may be delivered."""

    ALLOW = "allow"
    DUPLICATE = "duplicate"
    SONG_COOLDOWN = "song_cooldown"


@dataclass(frozen=True, slots=True)
class _AlertRecord:
    """Keep only delivery time and identifiers needed for suppression."""

    sent_at: float
    channel_id: int
    song_key: tuple[str, ...]
    message_ids: frozenset[int]


def _song_key(result: DetectionResult) -> tuple[str, ...]:
    """Prefer stable catalog IDs, falling back to title and artist."""
    song = result.match.candidate.song
    if song.song_id:
        return (song.song_id,)
    return (song.title, song.artist)


class AlertSuppressionManager:
    """Serialize delivery attempts and retain only successful alerts."""

    def __init__(
        self,
        policy: AlertPolicy = AlertPolicy(),
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._policy = policy
        self._clock = clock
        self._records: deque[_AlertRecord] = deque(maxlen=policy.max_alert_records)
        self._lock = asyncio.Lock()

    def expire(self) -> None:
        """Discard records once both windows have elapsed."""
        cutoff = self._clock() - max(
            self._policy.duplicate_window_seconds,
            self._policy.song_cooldown_seconds,
        )
        while self._records and self._records[0].sent_at <= cutoff:
            self._records.popleft()

    def check(self, result: DetectionResult) -> AlertDecision:
        """Check eligibility without starting or extending either window."""
        self.expire()
        now = self._clock()
        song_key = _song_key(result)
        evidence = frozenset(result.message_ids)
        decision = AlertDecision.ALLOW

        for record in reversed(self._records):
            if record.channel_id != result.channel_id or record.song_key != song_key:
                continue

            age = now - record.sent_at
            if (
                age < self._policy.duplicate_window_seconds
                and evidence == record.message_ids
            ):
                return AlertDecision.DUPLICATE

            if age < self._policy.song_cooldown_seconds:
                decision = AlertDecision.SONG_COOLDOWN

        return decision

    async def deliver(
        self,
        result: DetectionResult,
        send: Callable[[], Awaitable[object]],
    ) -> AlertDecision:
        """Call send only if eligible. The callback must raise on failure."""
        async with self._lock:
            decision = self.check(result)
            if decision is AlertDecision.ALLOW:
                await send()
                self._records.append(
                    _AlertRecord(
                        sent_at=self._clock(),
                        channel_id=result.channel_id,
                        song_key=_song_key(result),
                        message_ids=frozenset(result.message_ids),
                    )
                )
            return decision
