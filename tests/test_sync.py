import unittest

from core.sync import (
    parse_synced_lyrics,
    get_current_lyric,
    get_lyric_context,
    is_instrumental_line,
)
from core.lyrics import normalize, similarity


class SyncTests(unittest.TestCase):
    def test_timestamp_and_current_line(self):
        lines = parse_synced_lyrics(
            "[00:03.00] First\n"
            "[00:04.50] Second\n"
            "[00:06.430] Third\n"
        )
        self.assertEqual(len(lines), 3)
        self.assertEqual(get_current_lyric(lines, 5), "Second")
        self.assertEqual(get_current_lyric(lines, 6.43), "Third")

    def test_context(self):
        lines = parse_synced_lyrics(
            "[00:01.00] One\n"
            "[00:02.00] Two\n"
            "[00:03.00] Three\n"
        )
        self.assertEqual(
            get_lyric_context(lines, 2.5),
            {
                "previous_lyric": "One",
                "current_lyric": "Two",
                "next_lyric": "Three",
            },
        )

    def test_multiple_timestamps(self):
        lines = parse_synced_lyrics("[00:01.00][00:02.00] Repeat")
        self.assertEqual(len(lines), 2)
        self.assertEqual(get_current_lyric(lines, 2), "Repeat")

    def test_offset_and_enhanced_lrc_stripping(self):
        lines = parse_synced_lyrics(
            "[offset:500]\n"
            "[00:05.00] <00:05.00> Hello <00:05.50> world\n"
            "[00:10,25] ♪\n"
        )
        self.assertEqual(len(lines), 2)
        self.assertAlmostEqual(lines[0]["time"], 4.5, places=3)
        self.assertEqual(lines[0]["text"], "Hello world")
        self.assertAlmostEqual(lines[1]["time"], 9.75, places=3)
        self.assertTrue(is_instrumental_line(lines[1]["text"]))
        self.assertTrue(is_instrumental_line(""))
        self.assertTrue(is_instrumental_line("[Instrumental]"))
        self.assertFalse(is_instrumental_line("Hello world"))


class NormalizationTests(unittest.TestCase):
    def test_unicode_is_preserved(self):
        normalized = normalize("മലയാളം പാട്ട്")
        self.assertTrue(normalized)
        self.assertIn("മ", normalized)

    def test_case_and_punctuation(self):
        self.assertEqual(normalize("THE Nights!"), "the nights")
        self.assertEqual(similarity("The Nights", "the nights"), 1.0)


if __name__ == "__main__":
    unittest.main()
