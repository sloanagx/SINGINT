"""Offline tests for SINGINT moderation alert formatting."""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import discord

from singint.alerts import build_detection_alert
from singint.detection.models import LyricCandidate, MatchResult, Song
from singint.detection.pipeline import DetectionResult, DetectionType


class TestDetectionAlert(unittest.TestCase):
    """Verify the information moderators receive without contacting Discord."""

    def setUp(self) -> None:
        candidate = LyricCandidate(
            song=Song(title="Silver Lanterns", artist="Example Artist"),
            text="private reference text",
        )
        self.result = DetectionResult(
            match=MatchResult(candidate=candidate, score=93.126),
            detection_type=DetectionType.COLLABORATIVE,
            channel_id=2001,
            message_ids=(1001, 1002),
            participant_ids=frozenset({3008, 3001}),
        )
        self.embed = build_detection_alert(self.result, guild_id=123)
        self.fields = self._fields(self.embed)

    @staticmethod
    def _fields(embed: discord.Embed) -> dict[str, str]:
        return {field.name: field.value for field in embed.fields}

    def test_embed_type(self) -> None:
        self.assertIsInstance(self.embed, discord.Embed)

    def test_default_test_mode(self) -> None:
        self.assertIn("[TEST MODE]", self.embed.title)
        self.assertIn("Potential Rule #1 Violation", self.embed.title)
        self.assertEqual(self.embed.colour, discord.Colour.orange())

    def test_production_mode(self) -> None:
        embed = build_detection_alert(self.result, guild_id=123, test_mode=False)
        self.assertNotIn("[TEST MODE]", embed.title)
        self.assertIn("Potential Rule #1 Violation", embed.title)
        self.assertEqual(embed.colour, discord.Colour.red())

    def test_song_metadata(self) -> None:
        self.assertEqual(self.fields["Song"], "Silver Lanterns")
        self.assertEqual(self.fields["Artist"], "Example Artist")

    def test_similarity_precision(self) -> None:
        self.assertEqual(self.fields["Similarity"], "93.13%")
        result = replace(self.result, match=replace(self.result.match, score=100.0))
        embed = build_detection_alert(result, guild_id=123)
        self.assertEqual(self._fields(embed)["Similarity"], "100.00%")

    def test_detection_types(self) -> None:
        for kind, label in (
            (DetectionType.STANDALONE, "Standalone"),
            (DetectionType.FRAGMENTED, "Fragmented"),
            (DetectionType.COLLABORATIVE, "Collaborative"),
        ):
            with self.subTest(kind=kind):
                result = replace(self.result, detection_type=kind)
                embed = build_detection_alert(result, guild_id=123)
                self.assertEqual(self._fields(embed)["Detection Type"], label)

    def test_source_channel(self) -> None:
        self.assertEqual(self.fields["Source Channel"], "<#2001>")

    def test_participants_in_numeric_order(self) -> None:
        self.assertEqual(self.fields["Participants (2)"], "<@3001>\n<@3008>")

    def test_evidence_links(self) -> None:
        self.assertEqual(
            self.fields["Evidence"],
            "[Message 1](https://discord.com/channels/123/2001/1001)\n"
            "[Message 2](https://discord.com/channels/123/2001/1002)",
        )

    def test_empty_evidence_and_participants(self) -> None:
        result = replace(self.result, message_ids=(), participant_ids=frozenset())
        fields = self._fields(build_detection_alert(result, guild_id=123))
        self.assertEqual(fields["Participants (0)"], "None identified")
        self.assertEqual(fields["Evidence"], "Unavailable")

    def test_reference_text_excluded(self) -> None:
        for mode in (True, False):
            with self.subTest(test_mode=mode):
                embed = build_detection_alert(self.result, guild_id=123, test_mode=mode)
                self.assertNotIn(self.result.match.candidate.text, str(embed.to_dict()))

    def test_markdown_escaped(self) -> None:
        song = Song(title="*Lanterns*", artist="_Artist_")
        candidate = replace(self.result.match.candidate, song=song)
        result = replace(self.result, match=replace(self.result.match, candidate=candidate))
        fields = self._fields(build_detection_alert(result, guild_id=123))
        self.assertEqual(fields["Song"], r"\*Lanterns\*")
        self.assertEqual(fields["Artist"], r"\_Artist\_")

    def test_current_utc_timestamp(self) -> None:
        before = datetime.now(timezone.utc)
        timestamp = build_detection_alert(self.result, guild_id=123).timestamp
        after = datetime.now(timezone.utc)
        self.assertIsNotNone(timestamp)
        self.assertEqual(timestamp.utcoffset(), timedelta(0))
        self.assertLessEqual(before, timestamp)
        self.assertLessEqual(timestamp, after)

    def test_human_review_reminder(self) -> None:
        for mode in (True, False):
            with self.subTest(test_mode=mode):
                embed = build_detection_alert(self.result, guild_id=123, test_mode=mode)
                self.assertIn("Human review required", embed.description)
                self.assertIn("Human review required", embed.footer.text)


if __name__ == "__main__":
    unittest.main()
