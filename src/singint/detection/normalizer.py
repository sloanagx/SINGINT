"""Text normalization for SINGINT's detection engine."""

import unicodedata


def normalize_text(text: str) -> str:
    """Normalize text for consistent lyric comparison."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.casefold()

    characters: list[str] = []

    for character in normalized:
        if character in {"'", "’"}:
            continue

        if character.isalnum():
            characters.append(character)
        else:
            characters.append(" ")

    return " ".join("".join(characters).split())