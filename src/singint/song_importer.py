"""Interactive reference song importer for SINGINT."""

import re
from uuid import uuid4
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from singint.catalog_tools import publish
from singint.detection.catalog import CatalogError, load_catalog
from singint.detection.normalizer import normalize_text


SECTION_MARKER = re.compile(r"^\[[^\[\]]+\]$")


def clean_lyrics(text: str) -> tuple[str, ...]:
    """Remove blank lines, section markers and unanalyzable text."""
    lines: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        if SECTION_MARKER.fullmatch(line):
            continue

        if not normalize_text(line):
            continue

        lines.append(line)

    return tuple(lines)

def generate_song_id() -> str:
    """Generate a unique identifier for an imported song."""
    return f"song-{uuid4().hex}"


def validate_metadata(value: str, field_name: str) -> str:
    """Validate and clean required song metadata."""
    value = value.strip()

    if not value:
        raise ValueError(f"{field_name} cannot be empty.")

    if len(value) > 200:
        raise ValueError(
            f"{field_name} cannot exceed 200 characters."
        )

    if not value.isprintable():
        raise ValueError(
            f"{field_name} contains invalid characters."
        )

    return value

def build_song_entry(
    title: str,
    artist: str,
    genre: str,
    lyrics: str,
) -> dict[str, str | list[str]]:
    """Build a validated, catalog-ready song entry."""
    title = validate_metadata(title, "Title")
    artist = validate_metadata(artist, "Artist")
    genre = validate_metadata(genre, "Genre")

    lines = clean_lyrics(lyrics)

    if not lines:
        raise ValueError(
            "Song must contain at least one analyzable lyric line."
        )

    return {
        "id": generate_song_id(),
        "title": title,
        "artist": artist,
        "genre": genre,
        "lines": list(lines),
    }

def normalize_metadata(value: str) -> str:
    """Normalize metadata for duplicate comparisons."""
    return " ".join(value.casefold().split())


def is_duplicate_song(
    songs: list[dict],
    title: str,
    artist: str,
) -> bool:
    """Determine whether a song already exists in the catalog."""
    target_title = normalize_metadata(title)
    target_artist = normalize_metadata(artist)

    return any(
        normalize_metadata(song["title"]) == target_title
        and normalize_metadata(song["artist"]) == target_artist
        for song in songs
    )

def load_or_initialize_catalog(path: Path) -> dict:
    """Load an existing catalog or initialize an empty one."""
    if not path.exists():
        return {
            "schema_version": 1,
            "songs": [],
        }

    # Validate the existing catalog before modifying it.
    load_catalog(path)

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CatalogError(
            "Unable to load the existing production catalog."
        ) from error

def save_catalog(path: Path, catalog: dict) -> None:
    """Validate and atomically save a production catalog."""
    with TemporaryDirectory() as directory:
        temporary_path = Path(directory) / "catalog.json"

        temporary_path.write_text(
            json.dumps(catalog, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )

        publish(temporary_path, path, replace=True)

def read_lyrics() -> str:
    """Collect multiline lyrics until the END marker is entered."""
    print("\nPaste authorized lyrics below.")
    print("Enter END on a separate line when finished.\n")

    lines: list[str] = []

    while True:
        line = input()

        if line.strip() == "END":
            break

        lines.append(line)

    return "\n".join(lines)

def main() -> int:
    """Run the interactive SINGINT song importer."""
    print("\nSINGINT — Song Importer")
    print("=" * 40)

    path = Path("data/production/catalog.json")

    try:
        catalog = load_or_initialize_catalog(path)

        print(f"Current catalog: {len(catalog['songs'])} songs\n")

        title = validate_metadata(input("Song title: "), "Title")
        artist = validate_metadata(input("Artist: "), "Artist")
        genre = validate_metadata(input("Genre: "), "Genre")

        if is_duplicate_song(catalog["songs"], title, artist):
            print("\nThis song already exists in the catalog.")
            return 1

        lyrics = read_lyrics()
        song = build_song_entry(title, artist, genre, lyrics)

        print("\nImport summary")
        print("-" * 40)
        print(f"Title: {song['title']}")
        print(f"Artist: {song['artist']}")
        print(f"Genre: {song['genre']}")
        print(f"Reference lines: {len(song['lines'])}")

        confirmation = input("\nSave this song? [y/N]: ")

        if confirmation.strip().lower() not in ("y", "yes"):
            print("Import cancelled.")
            return 0

        catalog["songs"].append(song)
        save_catalog(path, catalog)

        print("\nSong imported successfully.")
        print(f"Song ID: {song['id']}")
        print(f"Total songs: {len(catalog['songs'])}")

        return 0

    except (ValueError, OSError) as error:
        print(f"\nImport failed: {error}")
        return 1

    except (KeyboardInterrupt, EOFError):
        print("\nImport cancelled.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())