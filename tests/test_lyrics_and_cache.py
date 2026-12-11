import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from core import cache, lyrics


class LyricsAndCacheTests(unittest.TestCase):
    def test_rank_clamped_and_rejects_tiny_duration_mismatch(self):
        bad_cand = {
            "trackName": "Made In Japan",
            "artistName": "Buck Owens And The Buckaroos",
            "duration": 2.0,
            "syncedLyrics": "[00:01.00] Fake",
        }
        good_cand = {
            "trackName": "Made In Japan",
            "artistName": "Buck Owens And The Buckaroos",
            "duration": 165.0,
            "syncedLyrics": "[00:10.00] Real line",
        }
        self.assertFalse(
            lyrics.is_candidate_acceptable(
                bad_cand,
                "Made In Japan",
                ["Buck Owens And The Buckaroos"],
                duration_seconds=165.0,
            )
        )
        self.assertTrue(
            lyrics.is_candidate_acceptable(
                good_cand,
                "Made In Japan",
                ["Buck Owens And The Buckaroos"],
                duration_seconds=165.0,
            )
        )
        score = lyrics.rank_candidate(
            good_cand,
            "Made In Japan",
            ["Buck Owens And The Buckaroos"],
            duration_seconds=165.0,
        )
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)

    def test_instrumental_candidate_and_cache_ttl(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "test.db"
            orig_db = cache.DB_PATH
            cache.DB_PATH = db_file
            try:
                fake_results = [
                    {
                        "trackName": "Orion",
                        "artistName": "Metallica",
                        "albumName": "Master of Puppets",
                        "duration": 507.0,
                        "instrumental": True,
                        "syncedLyrics": None,
                        "plainLyrics": None,
                    }
                ]
                with mock.patch("core.lyrics._request_lrclib", return_value=fake_results) as req:
                    res = lyrics.get_lyrics("Orion", ["Metallica"], duration_us=507_000_000)
                    self.assertIsNotNone(res)
                    self.assertTrue(res["instrumental"])
                    self.assertEqual(req.call_count, 1)

                    # Second lookup should hit cache without calling LRCLIB.
                    res2 = lyrics.get_lyrics("Orion", ["Metallica"], duration_us=507_000_000)
                    self.assertTrue(res2["instrumental"])
                    self.assertEqual(req.call_count, 1)
            finally:
                cache.DB_PATH = orig_db

    def test_cancelable_sleep_exits_immediately(self):
        ev = threading.Event()
        ev.set()
        self.assertFalse(lyrics._sleep_cancelable(10.0, ev))

    def test_consensus_and_clean_title_beat_mismatched_first_candidate(self):
        outlier = {
            "trackName": "Echoes (Echoes)",
            "artistName": "Pink Floyd",
            "albumName": "2008 Greatest Hits",
            "duration": 1412.0,
            "syncedLyrics": "[01:59.96] Overhead the albatross\n[14:21.04] Callin' you across the sky",
        }
        meddle_1 = {
            "trackName": "Echoes",
            "artistName": "Pink Floyd",
            "albumName": "Meddle (2011 Remastered Version)",
            "duration": 1412.0,
            "syncedLyrics": "[02:57.66] Overhead the albatross\n[19:52.17] Callin' you across the sky",
        }
        meddle_2 = {
            "trackName": "Echoes",
            "artistName": "Pink Floyd",
            "albumName": "Meddle",
            "duration": 1415.0,
            "syncedLyrics": "[02:58.01] Overhead the albatross\n[19:52.44] Callin' you across the sky",
        }
        edit_991 = {
            "trackName": "Echoes",
            "artistName": "Pink Floyd",
            "albumName": "Echoes: The Best of Pink Floyd",
            "duration": 991.0,
            "syncedLyrics": "[01:59.93] Overhead the albatross\n[14:21.02] Callin' you across the sky",
        }

        # Tight duration plausibility must separate 991s edit from 1412s album version.
        self.assertFalse(lyrics._duration_is_plausible(1412.0, 991.0))
        self.assertFalse(lyrics._duration_is_plausible(991.0, 1412.0))
        self.assertTrue(lyrics._duration_is_plausible(1412.0, 1415.0))

        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "test.db"
            orig_db = cache.DB_PATH
            cache.DB_PATH = db_file
            try:
                # Pre-populate a legacy v1 poisoned cache entry to ensure it gets refreshed.
                legacy_key = lyrics.make_cache_key("Echoes", ["Pink Floyd"], duration_seconds=1412.0)
                cache.save_cached(legacy_key, {
                    "track": "Echoes (Echoes)",
                    "artist": "Pink Floyd",
                    "duration": 1412.0,
                    "score": 1.0,
                    "syncedLyrics": outlier["syncedLyrics"],
                })

                with mock.patch(
                    "core.lyrics._request_lrclib",
                    return_value=[outlier, meddle_1, meddle_2, edit_991],
                ):
                    res_full = lyrics.get_lyrics("Echoes", ["Pink Floyd"], duration_us=1412_000_000)
                    self.assertIsNotNone(res_full)
                    self.assertEqual(res_full["track"], "Echoes")
                    self.assertIn("[02:57.66]", res_full["syncedLyrics"])

                    res_edit = lyrics.get_lyrics("Echoes", ["Pink Floyd"], duration_us=991_000_000)
                    self.assertIsNotNone(res_edit)
                    self.assertEqual(res_edit["duration"], 991.0)
                    self.assertIn("[01:59.93]", res_edit["syncedLyrics"])
            finally:
                cache.DB_PATH = orig_db


if __name__ == "__main__":
    unittest.main()
