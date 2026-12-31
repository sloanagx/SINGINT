"""Offline tests for catalog publication, searching and replacement."""

import asyncio
import os
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from singint.bot import SingintClient
from singint.catalog_tools import publish
from singint.config import Config, load_config
from singint.detection.catalog import CatalogError, load_catalog
from singint.detection.matcher import match_candidate
from singint.detection.models import ContextMessage
from singint.detection.search import search_catalog


CSV = """id,title,artist,line
one,"First, Song",Artist,Silver lanterns cross the sky
two,Second,Artist,Silver lanterns cross the sky
one,"First, Song",Artist,Copper shadows stretch across the water
"""


class TestCatalogUpdates(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.source = root / "input.csv"
        self.source.write_text(CSV, encoding="utf-8-sig")
        self.target = root / "production" / "catalog.json"
        self.catalog = publish(self.source, self.target)

    def test_order_and_indices(self):
        self.assertEqual(self.catalog, load_catalog(self.target))
        self.assertEqual(self.catalog.songs[0].title, "First, Song")
        self.assertEqual([c.line_index for c in self.catalog.candidates], [0, 1, 0])

    def test_no_accidental_overwrite(self):
        with self.assertRaises(FileExistsError):
            publish(self.source, self.target)
        with self.assertRaises(CatalogError):
            publish(self.target, self.target, replace=True)

    def test_invalid_import_preserves_snapshot(self):
        before = self.target.read_bytes()
        for content in (
            "title,artist,line\na,b,c",
            CSV + "one,Different,Artist,Text",
            CSV + "three,Title,Artist,🎵",
            CSV + "three,Title,Artist",
            CSV + "three,Title,Artist,Text,Extra",
        ):
            with self.subTest(content=content):
                self.source.write_text(content, encoding="utf-8")
                with self.assertRaises(CatalogError):
                    publish(self.source, self.target, replace=True)
                self.assertEqual(self.target.read_bytes(), before)

    def test_json_publication(self):
        result = publish(self.target, self.target.with_name("other.json"))
        self.assertEqual(result, self.catalog)

    def test_search_preserves_thresholds_and_ties(self):
        for query in ("silver lanturns cross teh sky", "SILVER lanterns", "🎶"):
            matches = [match_candidate(query, c) for c in self.catalog.candidates]
            matches.sort(key=lambda match: -match.score)
            for score in (0, 80, 90, 100, matches[0].score):
                expected = tuple(m for m in matches if m.score and m.score >= score)
                self.assertEqual(search_catalog(query, self.catalog, score), expected)

    def test_config_path(self):
        env = dict(DISCORD_TOKEN="fake", DISCORD_GUILD_ID="1",
                   DISCORD_ALERT_CHANNEL_ID="2", DISCORD_MONITORED_CHANNEL_IDS="3",
                   SINGINT_CATALOG_PATH=f" {self.target} ")
        with patch.dict(os.environ, env, clear=True), patch("singint.config.load_dotenv"):
            self.assertEqual(load_config().catalog_path, str(self.target))
            os.environ["SINGINT_CATALOG_PATH"] = " "
            self.assertIsNone(load_config().catalog_path)

    async def asyncSetUp(self):
        self.client = SingintClient(Config("fake", 1, 2, (3,), catalog_path=str(self.target)))
        self.addAsyncCleanup(self.client.close)

    async def test_missing_startup_catalog_fails_closed(self):
        self.target.unlink()
        with self.assertRaises(CatalogError):
            await self.client.setup_hook()
        self.assertIsNone(self.client.pipeline)
        self.assertFalse(self.client._watch_catalog.is_running())

    async def test_recovery_after_invalid_or_missing_update(self):
        await self.client._refresh_catalog()
        original = self.client.pipeline
        self.target.write_text("{", encoding="utf-8")
        with self.assertLogs("singint.bot", level="WARNING"):
            await self.client._watch_catalog()
        self.assertIs(self.client.pipeline, original)
        self.target.unlink()
        await self.client._watch_catalog()
        self.assertIs(self.client.pipeline, original)
        self.source.write_text(CSV.replace("Second", "Updated"), encoding="utf-8")
        publish(self.source, self.target)
        await self.client._watch_catalog()
        self.assertEqual(self.client.pipeline.engine.catalog.songs[1].title, "Updated")

    async def test_update_resets_context_only_on_change(self):
        await self.client._refresh_catalog()
        original = self.client.pipeline
        now = datetime.now(UTC)
        original.process_message(ContextMessage(1, 3, 4, now, "Silver lanterns"), now)
        await self.client._watch_catalog()
        self.assertIs(original, self.client.pipeline)
        publish(self.source, self.target, replace=True)
        await self.client._watch_catalog()
        self.assertIsNot(original, self.client.pipeline)
        second = ContextMessage(2, 3, 4, now, "cross the sky")
        self.assertFalse(self.client.pipeline.process_message(second, now))
        self.assertTrue(original.process_message(second, now))

    async def test_watcher_lifecycle(self):
        await self.client.setup_hook()
        self.assertTrue(self.client._watch_catalog.is_running())
        await self.client.close()
        await asyncio.sleep(0)
        self.assertFalse(self.client._watch_catalog.is_running())
