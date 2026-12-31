"""Tests for SINGINT reference catalog loading."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from tempfile import TemporaryDirectory

from singint.detection.catalog import (
    CatalogError,
    ReferenceCatalog,
    load_catalog,
)


class TestCatalog(unittest.TestCase):
    """Verify catalog loading and validation safeguards."""

    def setUp(self) -> None:
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.path = Path(self.temp_dir.name) / "catalog.json"

        self.data = {
            "schema_version": 1,
            "songs": [
                {
                    "id": "dev-001",
                    "title": "Silver Lanterns",
                    "artist": "Example Artist",
                    "lines": [
                        "Silver lanterns cross the sky",
                        "Crimson rivers wander by",
                    ],
                }
            ],
        }

    def _write_catalog(self) -> None:
        """Write the current test catalog to temporary storage."""
        self.path.write_text(
            json.dumps(self.data),
            encoding="utf-8",
        )

    def test_valid_catalog(self) -> None:
        self._write_catalog()
        catalog = load_catalog(self.path)

        self.assertIsInstance(catalog, ReferenceCatalog)
        self.assertEqual(catalog.schema_version, 1)
        self.assertEqual(len(catalog.songs), 1)
        self.assertEqual(len(catalog.candidates), 2)

    def test_song_metadata(self) -> None:
        self._write_catalog()
        song = load_catalog(self.path).songs[0]

        self.assertEqual(song.song_id, "dev-001")
        self.assertEqual(song.title, "Silver Lanterns")
        self.assertEqual(song.artist, "Example Artist")

    def test_reference_line_order(self) -> None:
        self._write_catalog()
        candidates = load_catalog(self.path).candidates

        self.assertEqual(candidates[0].line_index, 0)
        self.assertEqual(candidates[1].line_index, 1)
        self.assertEqual(
            candidates[0].text,
            "Silver lanterns cross the sky",
        )

    def test_candidate_song_reference(self) -> None:
        self._write_catalog()
        catalog = load_catalog(self.path)

        for candidate in catalog.candidates:
            self.assertIs(candidate.song, catalog.songs[0])

    def test_catalog_immutability(self) -> None:
        self._write_catalog()
        catalog = load_catalog(self.path)

        with self.assertRaises(FrozenInstanceError):
            catalog.schema_version = 2

    def test_missing_file(self) -> None:
        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_json(self) -> None:
        self.path.write_text("{invalid json", encoding="utf-8")

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_encoding(self) -> None:
        self.path.write_bytes(b"\xff\xfe\xfa")

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_root_type(self) -> None:
        self.path.write_text("[]", encoding="utf-8")

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_schema_version(self) -> None:
        for value in (0, 2, "1", True, None):
            with self.subTest(value=value):
                self.data["schema_version"] = value
                self._write_catalog()

                with self.assertRaises(CatalogError):
                    load_catalog(self.path)

    def test_empty_song_collection(self) -> None:
        self.data["songs"] = []
        self._write_catalog()

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_song_entry(self) -> None:
        self.data["songs"] = ["invalid"]
        self._write_catalog()

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_missing_metadata(self) -> None:
        for field in ("id", "title", "artist"):
            with self.subTest(field=field):
                song = self.data["songs"][0]
                original = song.pop(field)
                self._write_catalog()

                with self.assertRaises(CatalogError):
                    load_catalog(self.path)

                song[field] = original

    def test_duplicate_song_ids(self) -> None:
        self.data["songs"].append(
            self.data["songs"][0].copy()
        )
        self._write_catalog()

        with self.assertRaisesRegex(CatalogError, "Duplicate"):
            load_catalog(self.path)

    def test_empty_reference_lines(self) -> None:
        self.data["songs"][0]["lines"] = []
        self._write_catalog()

        with self.assertRaises(CatalogError):
            load_catalog(self.path)

    def test_invalid_reference_text(self) -> None:
        for value in ("", "   ", "!!!", "🎶", None, 123):
            with self.subTest(value=value):
                self.data["songs"][0]["lines"] = [value]
                self._write_catalog()

                with self.assertRaises(CatalogError):
                    load_catalog(self.path)

    def test_repeated_reference_lines_allowed(self) -> None:
        self.data["songs"][0]["lines"] = [
            "Silver lanterns cross the sky",
            "Silver lanterns cross the sky",
        ]

        self._write_catalog()
        catalog = load_catalog(self.path)

        self.assertEqual(len(catalog.candidates), 2)
        self.assertEqual(catalog.candidates[1].line_index, 1)


if __name__ == "__main__":
    unittest.main()