"""Word-level alignment for SINGINT participant attribution."""

from dataclasses import dataclass

from singint.detection.contextual_matcher import ContextualMatch
from singint.detection.normalizer import normalize_text


@dataclass(frozen=True, slots=True)
class WordAlignment:
    """Represent an aligned word without retaining its text."""

    message_id: int
    author_id: int
    phrase_index: int
    reference_index: int


def align_words(
    contextual_match: ContextualMatch,
) -> tuple[WordAlignment, ...]:
    """Align exact normalized words in their original sequence."""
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