"""Tests for the SINGINT song importer."""

import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from singint.detection.catalog import CatalogError

from singint.song_importer import (
    build_song_entry,
    clean_lyrics,
    generate_song_id,
    is_duplicate_song,
    load_or_initialize_catalog,
    normalize_metadata,
    validate_metadata,
    save_catalog,
    main,
    read_lyrics,

)

from contextlib import chdir, redirect_stdout
from io import StringIO
from unittest.mock import patch

class TestCleanLyrics(unittest.TestCase):
    """Verify lyric preprocessing behavior."""

    def test_basic_lines(self) -> None:
        result = clean_lyrics("First line\nSecond line")
        self.assertEqual(result, ("First line", "Second line"))

    def test_blank_lines(self) -> None:
        result = clean_lyrics("\nFirst line\n\nSecond line\n")
        self.assertEqual(result, ("First line", "Second line"))

    def test_section_markers(self) -> None:
        result = clean_lyrics("[Verse 1]\nHello\n[Chorus]\nWorld")
        self.assertEqual(result, ("Hello", "World"))

    def test_surrounding_whitespace(self) -> None:
        result = clean_lyrics("  Hello  \n  World  ")
        self.assertEqual(result, ("Hello", "World"))

    def test_repeated_lines_preserved(self) -> None:
        result = clean_lyrics("Hello\nHello\nHello")
        self.assertEqual(result, ("Hello", "Hello", "Hello"))

    def test_emoji_only_lines(self) -> None:
        self.assertEqual(clean_lyrics("🎶🎤"), ())

    def test_punctuation_only_lines(self) -> None:
        self.assertEqual(clean_lyrics("!!!\n..."), ())

    def test_empty_input(self) -> None:
        self.assertEqual(clean_lyrics(""), ())

    def test_inline_brackets_preserved(self) -> None:
        result = clean_lyrics("Hello [again] world")
        self.assertEqual(result, ("Hello [again] world",))

    def test_return_type(self) -> None:
        self.assertIsInstance(clean_lyrics("Hello"), tuple)

class TestGenerateSongID(unittest.TestCase):
    """Verify automatic song ID generation."""

    def test_id_format(self) -> None:
        self.assertRegex(generate_song_id(), r"^song-[0-9a-f]{32}$")

    def test_unique_ids(self) -> None:
        ids = {generate_song_id() for _ in range(1000)}
        self.assertEqual(len(ids), 1000)

    def test_return_type(self) -> None:
        self.assertIsInstance(generate_song_id(), str)


class TestValidateMetadata(unittest.TestCase):
    """Verify song metadata validation."""

    def test_valid_metadata(self) -> None:
        self.assertEqual(
            validate_metadata("Tate McRae", "Artist"),
            "Tate McRae",
        )

    def test_whitespace_removed(self) -> None:
        self.assertEqual(validate_metadata("  Pop  ", "Genre"), "Pop")

    def test_empty_value(self) -> None:
        with self.assertRaises(ValueError):
            validate_metadata("", "Title")

    def test_whitespace_only(self) -> None:
        with self.assertRaises(ValueError):
            validate_metadata("   ", "Title")

    def test_maximum_length(self) -> None:
        value = "a" * 200
        self.assertEqual(validate_metadata(value, "Title"), value)

    def test_excessive_length(self) -> None:
        with self.assertRaises(ValueError):
            validate_metadata("a" * 201, "Title")

    def test_control_characters(self) -> None:
        with self.assertRaises(ValueError):
            validate_metadata("Invalid\nTitle", "Title")

    def test_unicode_metadata(self) -> None:
        self.assertEqual(validate_metadata("Beyoncé", "Artist"), "Beyoncé")

class TestBuildSongEntry(unittest.TestCase):
    """Verify catalog-ready song construction."""

    def setUp(self) -> None:
        self.song = build_song_entry(
            title="Silver Lanterns",
            artist="Example Artist",
            genre="Pop",
            lyrics="[Verse 1]\nFirst line\nSecond line",
        )

    def test_required_fields(self) -> None:
        self.assertEqual(
            set(self.song),
            {"id", "title", "artist", "genre", "lines"},
        )

    def test_generated_id(self) -> None:
        self.assertRegex(self.song["id"], r"^song-[0-9a-f]{32}$")

    def test_metadata(self) -> None:
        self.assertEqual(self.song["title"], "Silver Lanterns")
        self.assertEqual(self.song["artist"], "Example Artist")
        self.assertEqual(self.song["genre"], "Pop")

    def test_cleaned_lyrics(self) -> None:
        self.assertEqual(
            self.song["lines"],
            ["First line", "Second line"],
        )

    def test_lines_are_list(self) -> None:
        self.assertIsInstance(self.song["lines"], list)

    def test_empty_lyrics(self) -> None:
        with self.assertRaises(ValueError):
            build_song_entry("Title", "Artist", "Pop", "")

    def test_unanalyzable_lyrics(self) -> None:
        with self.assertRaises(ValueError):
            build_song_entry("Title", "Artist", "Pop", "🎶🎤")

    def test_invalid_metadata(self) -> None:
        for title, artist, genre in (
            ("", "Artist", "Pop"),
            ("Title", "", "Pop"),
            ("Title", "Artist", ""),
        ):
            with self.subTest(title=title, artist=artist, genre=genre):
                with self.assertRaises(ValueError):
                    build_song_entry(title, artist, genre, "Hello")

    def test_unique_entries(self) -> None:
        other = build_song_entry("Title", "Artist", "Pop", "Hello")
        self.assertNotEqual(self.song["id"], other["id"])

class TestNormalizeMetadata(unittest.TestCase):
    """Verify metadata comparison normalization."""

    def test_lowercase(self) -> None:
        self.assertEqual(normalize_metadata("POP"), "pop")

    def test_extra_whitespace(self) -> None:
        self.assertEqual(
            normalize_metadata("  Silver   Lanterns  "),
            "silver lanterns",
        )

    def test_unicode_casefold(self) -> None:
        self.assertEqual(normalize_metadata("Straße"), "strasse")

    def test_punctuation_preserved(self) -> None:
        self.assertEqual(normalize_metadata("Hello!"), "hello!")


class TestDuplicateSong(unittest.TestCase):
    """Verify duplicate song identification."""

    def setUp(self) -> None:
        self.songs = [
            {"title": "Silver Lanterns", "artist": "Example Artist"},
        ]

    def test_exact_duplicate(self) -> None:
        self.assertTrue(
            is_duplicate_song(self.songs, "Silver Lanterns", "Example Artist")
        )

    def test_case_insensitive(self) -> None:
        self.assertTrue(
            is_duplicate_song(self.songs, "SILVER LANTERNS", "example artist")
        )

    def test_whitespace_insensitive(self) -> None:
        self.assertTrue(
            is_duplicate_song(self.songs, " Silver  Lanterns ", "Example Artist")
        )

    def test_different_artist(self) -> None:
        self.assertFalse(
            is_duplicate_song(self.songs, "Silver Lanterns", "Another Artist")
        )

    def test_different_title(self) -> None:
        self.assertFalse(
            is_duplicate_song(self.songs, "Midnight Circuit", "Example Artist")
        )

    def test_empty_catalog(self) -> None:
        self.assertFalse(is_duplicate_song([], "Title", "Artist"))

class TestLoadOrInitializeCatalog(unittest.TestCase):
    """Verify safe catalog loading and initialization."""

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "catalog.json"

        self.catalog = {
            "schema_version": 1,
            "songs": [
                {
                    "id": "song-001",
                    "title": "Silver Lanterns",
                    "artist": "Example Artist",
                    "genre": "Pop",
                    "lines": ["Silver lanterns cross the sky"],
                }
            ],
        }

    def test_missing_catalog(self) -> None:
        result = load_or_initialize_catalog(self.path)
        self.assertEqual(result, {"schema_version": 1, "songs": []})

    def test_no_file_created(self) -> None:
        load_or_initialize_catalog(self.path)
        self.assertFalse(self.path.exists())

    def test_existing_catalog(self) -> None:
        self.path.write_text(json.dumps(self.catalog), encoding="utf-8")
        self.assertEqual(load_or_initialize_catalog(self.path), self.catalog)

    def test_genre_preserved(self) -> None:
        self.path.write_text(json.dumps(self.catalog), encoding="utf-8")
        result = load_or_initialize_catalog(self.path)
        self.assertEqual(result["songs"][0]["genre"], "Pop")

    def test_invalid_json(self) -> None:
        self.path.write_text("{invalid", encoding="utf-8")
        with self.assertRaises(CatalogError):
            load_or_initialize_catalog(self.path)

    def test_invalid_schema(self) -> None:
        self.catalog["schema_version"] = 999
        self.path.write_text(json.dumps(self.catalog), encoding="utf-8")
        with self.assertRaises(CatalogError):
            load_or_initialize_catalog(self.path)

    def test_empty_existing_catalog(self) -> None:
        self.catalog["songs"] = []
        self.path.write_text(json.dumps(self.catalog), encoding="utf-8")
        with self.assertRaises(CatalogError):
            load_or_initialize_catalog(self.path)

    def test_corrupted_catalog_unchanged(self) -> None:
        self.path.write_text("{invalid", encoding="utf-8")
        with self.assertRaises(CatalogError):
            load_or_initialize_catalog(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{invalid")

class TestSaveCatalog(unittest.TestCase):
    """Verify validated atomic catalog saving."""

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "catalog.json"

        self.catalog = {
            "schema_version": 1,
            "songs": [
                build_song_entry(
                    "Silver Lanterns",
                    "Example Artist",
                    "Pop",
                    "Silver lanterns cross the sky",
                )
            ],
        }

    def test_file_created(self) -> None:
        save_catalog(self.path, self.catalog)
        self.assertTrue(self.path.exists())

    def test_round_trip(self) -> None:
        save_catalog(self.path, self.catalog)
        self.assertEqual(
            load_or_initialize_catalog(self.path),
            self.catalog,
        )

    def test_nested_directory(self) -> None:
        path = self.path.parent / "nested" / "catalog.json"
        save_catalog(path, self.catalog)
        self.assertTrue(path.exists())

    def test_unicode_preserved(self) -> None:
        self.catalog["songs"][0]["artist"] = "Beyoncé"
        save_catalog(self.path, self.catalog)
        loaded = load_or_initialize_catalog(self.path)
        self.assertEqual(loaded["songs"][0]["artist"], "Beyoncé")

    def test_multiple_songs(self) -> None:
        self.catalog["songs"].append(
            build_song_entry(
                "Midnight Circuit",
                "Static Avenue",
                "Electronic",
                "Electric echoes travel underground",
            )
        )
        save_catalog(self.path, self.catalog)
        loaded = load_or_initialize_catalog(self.path)
        self.assertEqual(len(loaded["songs"]), 2)

    def test_invalid_catalog_rejected(self) -> None:
        with self.assertRaises(CatalogError):
            save_catalog(self.path, {"schema_version": 999, "songs": []})

    def test_existing_catalog_protected(self) -> None:
        save_catalog(self.path, self.catalog)
        original = self.path.read_bytes()

        with self.assertRaises(CatalogError):
            save_catalog(self.path, {"schema_version": 1, "songs": []})

        self.assertEqual(self.path.read_bytes(), original)

    def test_duplicate_ids_rejected(self) -> None:
        self.catalog["songs"].append(self.catalog["songs"][0])

        with self.assertRaises(CatalogError):
            save_catalog(self.path, self.catalog)

class TestReadLyrics(unittest.TestCase):
    """Verify multiline terminal input."""

    def test_multiline_input(self) -> None:
        with patch("builtins.input", side_effect=["First", "Second", "END"]):
            with redirect_stdout(StringIO()):
                self.assertEqual(read_lyrics(), "First\nSecond")

    def test_empty_input(self) -> None:
        with patch("builtins.input", side_effect=["END"]):
            with redirect_stdout(StringIO()):
                self.assertEqual(read_lyrics(), "")

    def test_whitespace_marker(self) -> None:
        with patch("builtins.input", side_effect=["Hello", " END "]):
            with redirect_stdout(StringIO()):
                self.assertEqual(read_lyrics(), "Hello")


class TestInteractiveImporter(unittest.TestCase):
    """Verify the complete interactive import workflow."""

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.enterContext(chdir(self.directory.name))
        self.path = Path("data/production/catalog.json")

    def run_import(self, responses: list) -> int:
        """Simulate terminal input without modifying real catalogs."""
        with patch("builtins.input", side_effect=responses):
            with redirect_stdout(StringIO()):
                return main()

    def test_successful_import(self) -> None:
        result = self.run_import([
            "Title", "Artist", "Pop", "First line", "END", "y",
        ])
        self.assertEqual(result, 0)
        self.assertTrue(self.path.exists())

    def test_cancel_import(self) -> None:
        result = self.run_import([
            "Title", "Artist", "Pop", "First line", "END", "n",
        ])
        self.assertEqual(result, 0)
        self.assertFalse(self.path.exists())

    def test_default_cancel(self) -> None:
        result = self.run_import([
            "Title", "Artist", "Pop", "First line", "END", "",
        ])
        self.assertEqual(result, 0)
        self.assertFalse(self.path.exists())

    def test_duplicate_rejected(self) -> None:
        self.run_import([
            "Title", "Artist", "Pop", "First line", "END", "y",
        ])
        result = self.run_import(["TITLE", "artist", "Pop"])
        self.assertEqual(result, 1)
        self.assertEqual(len(load_or_initialize_catalog(self.path)["songs"]), 1)

    def test_invalid_title(self) -> None:
        self.assertEqual(self.run_import([""]), 1)
        self.assertFalse(self.path.exists())

    def test_empty_lyrics(self) -> None:
        result = self.run_import(["Title", "Artist", "Pop", "END"])
        self.assertEqual(result, 1)

    def test_keyboard_interrupt(self) -> None:
        self.assertEqual(self.run_import([KeyboardInterrupt()]), 1)
        self.assertFalse(self.path.exists())

    def test_end_of_input(self) -> None:
        self.assertEqual(self.run_import([EOFError()]), 1)
        self.assertFalse(self.path.exists())

    def test_existing_songs_preserved(self) -> None:
        self.run_import([
            "First", "Artist", "Pop", "First line", "END", "y",
        ])
        self.run_import([
            "Second", "Artist", "Pop", "Second line", "END", "yes",
        ])
        catalog = load_or_initialize_catalog(self.path)
        self.assertEqual(len(catalog["songs"]), 2)

if __name__ == "__main__":
    unittest.main()