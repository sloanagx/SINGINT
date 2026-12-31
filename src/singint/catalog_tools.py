"""Validate and atomically publish local, authorized reference datasets."""

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from singint.detection.catalog import CatalogError, ReferenceCatalog, load_catalog


def _convert_csv(source: Path, output: Path) -> None:
    """Group ordered line rows by stable song ID."""
    songs = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if rows.fieldnames != ["id", "title", "artist", "line"]:
            raise CatalogError("Expected CSV header id,title,artist,line.")
        for row in rows:
            if None in row or not all(value and value.strip() for value in row.values()):
                raise CatalogError(f"Invalid fields at CSV line {rows.line_num}.")
            key, title, artist, line = (value.strip() for value in row.values())
            song = songs.setdefault(
                key, {"id": key, "title": title, "artist": artist, "lines": []}
            )
            if (title, artist) != (song["title"], song["artist"]):
                raise CatalogError(f"Conflicting song metadata at CSV line {rows.line_num}.")
            song["lines"].append(line)

    data = {"schema_version": 1, "songs": list(songs.values())}
    output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def publish(source: Path, destination: Path, *, replace: bool = False) -> ReferenceCatalog:
    """Validate a staged snapshot before making it visible to the bot."""
    if source.resolve() == destination.resolve() or destination.suffix.lower() != ".json":
        raise CatalogError("Choose a separate JSON destination.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / "catalog.json"
        if source.suffix.lower() == ".csv":
            _convert_csv(source, staged)
        else:
            staged.write_bytes(source.read_bytes())
        catalog = load_catalog(staged)
        if replace:
            staged.replace(destination)
        else:
            destination.hardlink_to(staged)
        return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Schema-v1 JSON or ordered CSV")
    parser.add_argument("--output", type=Path, help="Publish as a local JSON file")
    parser.add_argument("--replace", action="store_true", help="Allow replacing the output")
    args = parser.parse_args()
    if args.replace and not args.output:
        parser.error("--replace requires --output")
    try:
        if args.output:
            catalog = publish(args.source, args.output, replace=args.replace)
        elif args.source.suffix.lower() == ".csv":
            with TemporaryDirectory() as directory:
                catalog = publish(args.source, Path(directory) / "validated.json")
        else:
            catalog = load_catalog(args.source)
    except FileExistsError:
        parser.error("Destination exists. Use --replace to update it.")
    except (OSError, UnicodeError, csv.Error, CatalogError) as error:
        parser.error(str(error) if isinstance(error, CatalogError) else type(error).__name__)
    print(f"Validated {len(catalog.songs)} songs, {len(catalog.candidates)} references")


if __name__ == "__main__":
    main()
