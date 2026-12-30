"""Consecutive message fragment assembly for SINGINT."""

from dataclasses import dataclass, field

from singint.detection.models import ContextMessage
from singint.detection.policy import DetectionPolicy


@dataclass(frozen=True, slots=True)
class AssembledPhrase:
    """Represent a phrase assembled from consecutive messages."""

    messages: tuple[ContextMessage, ...] = field(repr=False)

    @property
    def text(self) -> str:
        """Return the combined normalized message text."""
        return " ".join(message.text for message in self.messages)

    @property
    def author_ids(self) -> frozenset[int]:
        """Return the unique contributing authors."""
        return frozenset(
            message.author_id for message in self.messages
        )

    @property
    def message_ids(self) -> tuple[int, ...]:
        """Return contributing message IDs in chronological order."""
        return tuple(
            message.message_id for message in self.messages
        )

    @property
    def is_collaborative(self) -> bool:
        """Indicate whether multiple authors contributed."""
        return len(self.author_ids) > 1


def assemble_phrases(
    messages: tuple[ContextMessage, ...],
    policy: DetectionPolicy,
) -> tuple[AssembledPhrase, ...]:
    """Build consecutive phrases ending with the newest message."""
    if len(messages) < 2:
        return ()

    channel_id = messages[-1].channel_id

    if any(message.channel_id != channel_id for message in messages):
        raise ValueError("Cannot assemble messages across channels.")

    phrases: list[AssembledPhrase] = []
    maximum = min(len(messages), policy.max_fragments)

    for size in range(2, maximum + 1):
        fragments = messages[-size:]
        phrases.append(AssembledPhrase(messages=fragments))

    return tuple(phrases)