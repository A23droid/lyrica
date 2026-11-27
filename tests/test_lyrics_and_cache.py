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


if __name__ == "__main__":
    unittest.main()
