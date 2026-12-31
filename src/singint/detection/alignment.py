"""Word-level alignment for SINGINT participant attribution."""

from dataclasses import dataclass

from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.normalizer import normalize_text
from singint.detection.policy import DetectionPolicy
from enum import Enum

@dataclass(frozen=True, slots=True)
class WordAlignment:
    """Represent an aligned word without retaining its text."""

    message_id: int
    author_id: int
    phrase_index: int
    reference_index: int

def _build_forward_table(
    phrase_words: list[str],
    reference_words: list[str],
) -> list[list[int]]:
    """Build prefix-based longest common subsequence lengths."""
    rows = len(phrase_words)
    columns = len(reference_words)

    table = [
        [0] * (columns + 1)
        for _ in range(rows + 1)
    ]

    for i in range(1, rows + 1):
        for j in range(1, columns + 1):
            if phrase_words[i - 1] == reference_words[j - 1]:
                table[i][j] = table[i - 1][j - 1] + 1
            else:
                table[i][j] = max(
                    table[i - 1][j],
                    table[i][j - 1],
                )

    return table

def _build_backward_table(
    phrase_words: list[str],
    reference_words: list[str],
) -> list[list[int]]:
    """Build suffix-based longest common subsequence lengths."""
    rows = len(phrase_words)
    columns = len(reference_words)

    table = [
        [0] * (columns + 1)
        for _ in range(rows + 1)
    ]

    for i in range(rows - 1, -1, -1):
        for j in range(columns - 1, -1, -1):
            if phrase_words[i] == reference_words[j]:
                table[i][j] = table[i + 1][j + 1] + 1
            else:
                table[i][j] = max(
                    table[i + 1][j],
                    table[i][j + 1],
                )

    return table

def align_words(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy | None = None,
) -> tuple[WordAlignment, ...]:
    """Align exact normalized words in their original sequence."""
    if policy is None:
        policy = DetectionPolicy()

    phrase_words = [
        (word, message.message_id, message.author_id)
        for message in contextual_match.phrase.messages
        for word in message.text.split()
    ]

    reference_words = normalize_text(
        contextual_match.match.candidate.text
    ).split()

    rows = len(phrase_words)
    columns = len(reference_words)

    if rows > policy.max_alignment_phrase_words:
        return ()

    if columns > policy.max_alignment_reference_words:
        return ()

    table = [
        [0] * (columns + 1)
        for _ in range(rows + 1)
    ]

    for i in range(rows - 1, -1, -1):
        for j in range(columns - 1, -1, -1):
            if phrase_words[i][0] == reference_words[j]:
                table[i][j] = 1 + table[i + 1][j + 1]
            else:
                table[i][j] = max(
                    table[i + 1][j],
                    table[i][j + 1],
                )

    alignments: list[WordAlignment] = []
    i = 0
    j = 0

    while i < rows and j < columns:
        word, message_id, author_id = phrase_words[i]

        if word == reference_words[j]:
            alignments.append(
                WordAlignment(
                    message_id=message_id,
                    author_id=author_id,
                    phrase_index=i,
                    reference_index=j,
                )
            )
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1

    return tuple(alignments)

def find_optimal_pairings(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy | None = None,
) -> tuple[WordAlignment, ...]:
    """Identify every word pairing belonging to an optimal alignment."""
    if policy is None:
        policy = DetectionPolicy()

    phrase_words = [
        (word, message.message_id, message.author_id)
        for message in contextual_match.phrase.messages
        for word in message.text.split()
    ]

    reference_words = normalize_text(
        contextual_match.match.candidate.text
    ).split()

    if len(phrase_words) > policy.max_alignment_phrase_words:
        return ()

    if len(reference_words) > policy.max_alignment_reference_words:
        return ()

    if not phrase_words or not reference_words:
        return ()

    words = [item[0] for item in phrase_words]

    forward = _build_forward_table(words, reference_words)
    backward = _build_backward_table(words, reference_words)

    optimal_length = forward[-1][-1]

    pairings: list[WordAlignment] = []

    for i, (word, message_id, author_id) in enumerate(phrase_words):
        for j, reference_word in enumerate(reference_words):
            if word != reference_word:
                continue

            combined_length = (
                forward[i][j]
                + 1
                + backward[i + 1][j + 1]
            )

            if combined_length == optimal_length:
                pairings.append(
                    WordAlignment(
                        message_id=message_id,
                        author_id=author_id,
                        phrase_index=i,
                        reference_index=j,
                    )
                )

    return tuple(pairings)

class AttributionStatus(Enum):
    """Describe the certainty of a reference word assignment."""

    CONFIRMED = "confirmed"
    AMBIGUOUS = "ambiguous"
    UNMATCHED = "unmatched"


@dataclass(frozen=True, slots=True)
class ReferenceAttribution:
    """Represent possible authors for a reference word."""

    reference_index: int
    possible_author_ids: frozenset[int]
    mandatory: bool
    status: AttributionStatus

def _is_mandatory_position(
    reference_index: int,
    forward: list[list[int]],
    backward: list[list[int]],
) -> bool:
    """Determine whether an optimal alignment must use a reference word."""
    optimal_length = forward[-1][-1]

    best_without_position = max(
        forward[i][reference_index]
        + backward[i][reference_index + 1]
        for i in range(len(forward))
    )

    return best_without_position < optimal_length

def classify_reference_words(
    contextual_match: ContextualMatch,
    policy: DetectionPolicy | None = None,
) -> tuple[ReferenceAttribution, ...]:
    """Classify reference positions using all optimal alignments."""
    if policy is None:
        policy = DetectionPolicy()

    phrase_words = [
        word
        for message in contextual_match.phrase.messages
        for word in message.text.split()
    ]

    reference_words = normalize_text(
        contextual_match.match.candidate.text
    ).split()

    if len(phrase_words) > policy.max_alignment_phrase_words:
        return ()

    if len(reference_words) > policy.max_alignment_reference_words:
        return ()

    forward = _build_forward_table(phrase_words, reference_words)
    backward = _build_backward_table(phrase_words, reference_words)

    pairings = find_optimal_pairings(contextual_match, policy)

    authors_by_position: dict[int, set[int]] = {}

    for pairing in pairings:
        authors_by_position.setdefault(
            pairing.reference_index, set()
        ).add(pairing.author_id)

    classifications: list[ReferenceAttribution] = []

    for index in range(len(reference_words)):
        authors = frozenset(
            authors_by_position.get(index, set())
        )

        mandatory = _is_mandatory_position(
            index,
            forward,
            backward,
        )

        if not authors:
            status = AttributionStatus.UNMATCHED
        elif mandatory and len(authors) == 1:
            status = AttributionStatus.CONFIRMED
        else:
            status = AttributionStatus.AMBIGUOUS

        classifications.append(
            ReferenceAttribution(
                reference_index=index,
                possible_author_ids=authors,
                mandatory=mandatory,
                status=status,
            )
        )

    return tuple(classifications)