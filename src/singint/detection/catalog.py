"""Reference catalog loading and validation for SINGINT."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from singint.detection.models import LyricCandidate, Song
from singint.detection.normalizer import normalize_text


SUPPORTED_SCHEMA_VERSION = 1


class CatalogError(ValueError):
    """Raised when a reference catalog cannot be loaded or validated."""


@dataclass(frozen=True, slots=True)
class ReferenceCatalog:
    """Store validated songs and searchable reference candidates."""

    schema_version: int
    songs: tuple[Song, ...]
    candidates: tuple[LyricCandidate, ...]
    normalized: tuple[str, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        references = tuple(normalize_text(item.text) for item in self.candidates)
        if not all(references):
            raise CatalogError("Reference lines must contain analyzable text.")
        object.__setattr__(self, "normalized", references)


def _required_string(entry: dict, key: str) -> str:
    """Retrieve a required non-empty string from a catalog entry."""
    value = entry.get(key)

    if not isinstance(value, str) or not value.strip():
        raise CatalogError(
            f"Catalog field '{key}' must be a non-empty string."
        )

    return value.strip()


def load_catalog(path: Path) -> ReferenceCatalog:
    """Load and validate a JSON reference catalog."""
    try:
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)
    except OSError as error:
        raise CatalogError("Unable to read reference catalog.") from error
    except (ValueError, RecursionError) as error:
        raise CatalogError("Invalid catalog encoding or JSON.") from error

    if not isinstance(data, dict):
        raise CatalogError("Catalog root must be an object.")

    schema_version = data.get("schema_version")

    if (
        type(schema_version) is not int
        or schema_version != SUPPORTED_SCHEMA_VERSION
    ):
        raise CatalogError("Unsupported catalog schema version.")

    entries = data.get("songs")

    if not isinstance(entries, list) or not entries:
        raise CatalogError("Catalog must contain at least one song.")

    songs: list[Song] = []
    candidates: list[LyricCandidate] = []
    seen_ids: set[str] = set()

    for entry in entries:
        if not isinstance(entry, dict):
            raise CatalogError("Each song must be an object.")

        song_id = _required_string(entry, "id")
        title = _required_string(entry, "title")
        artist = _required_string(entry, "artist")

        if song_id in seen_ids:
            raise CatalogError("Duplicate song ID detected.")

        seen_ids.add(song_id)

        lines = entry.get("lines")

        if not isinstance(lines, list) or not lines:
            raise CatalogError(
                "Each song must contain at least one reference line."
            )

        song = Song(
            title=title,
            artist=artist,
            song_id=song_id,
        )

        songs.append(song)

        for index, line in enumerate(lines):
            if not isinstance(line, str):
                raise CatalogError(
                    "Reference lines must contain analyzable text."
                )

            candidates.append(
                LyricCandidate(
                    song=song,
                    text=line.strip(),
                    line_index=index,
                )
            )

    return ReferenceCatalog(
        schema_version=schema_version,
        songs=tuple(songs),
        candidates=tuple(candidates),
    )
