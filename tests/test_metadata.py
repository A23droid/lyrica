import unittest

from core.metadata import (
    build_search_candidates,
    clean_artist_list,
    clean_track_title,
    parse_track_metadata,
)


class MetadataTests(unittest.TestCase):
    def test_lyric_video_with_noise_channel(self):
        title, artists = parse_track_metadata(
            "Michael Jackson - They Don't Care About Us (Lyrics Video)",
            ["DREAM LYRICS"],
        )
        self.assertEqual(title, "They Don't Care About Us")
        self.assertEqual(artists, ["Michael Jackson"])

        title2, artists2 = parse_track_metadata(
            "Michael Jackson - Bad (lyrics)",
            ["Lyrixa"],
        )
        self.assertEqual(title2, "Bad")
        self.assertEqual(artists2, ["Michael Jackson"])

    def test_music_video_with_matching_artist(self):
        title, artists = parse_track_metadata(
            "Pink Floyd - Welcome to the Machine (Animation)",
            ["PINK FLOYD"],
        )
        self.assertEqual(title, "Welcome to the Machine")
        self.assertEqual(artists, ["Pink Floyd"])

    def test_topic_suffix_and_featured_artists(self):
        self.assertEqual(
            clean_artist_list(["Pink Floyd - Topic", "Pink Floyd"]),
            ["Pink Floyd"],
        )
        title, artists = parse_track_metadata(
            "We Don't Talk Anymore (feat. Selena Gomez) (Official Video)",
            ["Charlie Puth"],
        )
        self.assertEqual(title, "We Don't Talk Anymore")
        self.assertEqual(artists, ["Charlie Puth", "Selena Gomez"])

    def test_movie_tag_preserves_candidates(self):
        candidates = build_search_candidates(
            'Maangalyam (From "Bangalore Days")',
            ["Gopi Sundar"],
        )
        self.assertIn(("Maangalyam", ["Gopi Sundar"]), candidates)
        self.assertIn(("Maangalyam", []), candidates)

    def test_branding_strip(self):
        self.assertEqual(
            clean_track_title("Have a Cigar | YouTube Music"),
            "Have a Cigar",
        )


if __name__ == "__main__":
    unittest.main()
