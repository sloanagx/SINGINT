"""Tests for SINGINT text normalization."""

import unittest

from singint.detection.normalizer import normalize_text


class TestNormalizeText(unittest.TestCase):
    """Verify text normalization behavior."""

    def test_lowercase_conversion(self) -> None:
        self.assertEqual(normalize_text("HELLO WORLD"), "hello world")

    def test_mixed_capitalization(self) -> None:
        self.assertEqual(normalize_text("HeLLo WoRLd"), "hello world")

    def test_punctuation_removal(self) -> None:
        self.assertEqual(normalize_text("Hello, world!!!"), "hello world")

    def test_punctuation_separates_words(self) -> None:
        self.assertEqual(normalize_text("Hello...World"), "hello world")

    def test_apostrophe_removal(self) -> None:
        for text in ("I'm singing", "I’m singing", "Im singing"):
            with self.subTest(text=text):
                self.assertEqual(normalize_text(text), "im singing")

    def test_emoji_removal(self) -> None:
        self.assertEqual(normalize_text("Hello 🎶 World"), "hello world")

    def test_emoji_only(self) -> None:
        self.assertEqual(normalize_text("🎤🎶🎵"), "")

    def test_unicode_normalization(self) -> None:
        self.assertEqual(normalize_text("ＨＥＬＬＯ"), "hello")

    def test_accent_preservation(self) -> None:
        self.assertEqual(normalize_text("CAFÉ"), "café")

    def test_number_preservation(self) -> None:
        self.assertEqual(normalize_text("Rule #1"), "rule 1")

    def test_repeated_whitespace(self) -> None:
        self.assertEqual(normalize_text("Hello     World"), "hello world")

    def test_newlines_and_tabs(self) -> None:
        self.assertEqual(normalize_text("Hello\n\tWorld"), "hello world")

    def test_surrounding_whitespace(self) -> None:
        self.assertEqual(normalize_text("   Hello   "), "hello")

    def test_empty_string(self) -> None:
        self.assertEqual(normalize_text(""), "")

    def test_whitespace_only(self) -> None:
        self.assertEqual(normalize_text("   \n\t"), "")

    def test_punctuation_only(self) -> None:
        self.assertEqual(normalize_text("!@#$%^&*"), "")

    def test_idempotence(self) -> None:
        text = "HELLO!!! 🎶 I'm    Singing..."
        normalized = normalize_text(text)

        self.assertEqual(normalize_text(normalized), normalized)


if __name__ == "__main__":
    unittest.main()