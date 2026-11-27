import json
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from importlib import import_module
from unittest import mock

from core import main as core_main


class IntegrationPipelineTests(unittest.TestCase):
    def test_receiver_playback_and_lyrics_roundtrip_plus_drift(self):
        receiver = import_module("lyrica-extension.python.receiver")
        server = ThreadingHTTPServer(("127.0.0.1", 0), receiver.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{port}"

        try:
            # Verify /health
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as resp:
                health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])

            # Post playback state from extension
            payload = {
                "currentTime": 17.5,
                "duration": 180.0,
                "paused": False,
                "ended": False,
                "playbackRate": 1.0,
                "pageUrl": "https://music.youtube.com/",
                "videoId": "abc123",
                "mediaTitle": "Kudukku",
                "mediaArtist": ["Vineeth Sreenivasan"],
            }
            req = urllib.request.Request(
                f"{base_url}/playback",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2) as resp:
                self.assertEqual(resp.status, 200)

            state = core_main.get_extension_state(base_url=base_url)
            self.assertIsNotNone(state)
            self.assertEqual(state["videoId"], "abc123")

            # Verify latency drift compensation advances effective position when playing
            effective = core_main.compute_effective_position({
                "currentTime": 10.0,
                "duration": 100.0,
                "paused": False,
                "ended": False,
                "playbackRate": 1.0,
                "serverReceivedAt": time.time() - 0.35,
            })
            self.assertGreater(effective, 10.25)
            self.assertLess(effective, 11.0)

            # Verify paused position does NOT drift
            paused_pos = core_main.compute_effective_position({
                "currentTime": 10.0,
                "duration": 100.0,
                "paused": True,
                "ended": False,
                "playbackRate": 1.0,
                "serverReceivedAt": time.time() - 1.0,
            })
            self.assertEqual(paused_pos, 10.0)

            # Verify lyrics publish and retrieval
            published = core_main.publish_lyrics(
                {
                    "status": "success",
                    "track": "Kudukku",
                    "current_lyric": "കുടുക്ക് പൊട്ടിയ കുപ്പായം",
                    "romanized_current_lyric": "kudukku pottiya kuppaayam",
                },
                base_url=base_url,
            )
            self.assertTrue(published)

            with urllib.request.urlopen(f"{base_url}/lyrics-state", timeout=2) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(
                    body["state"]["romanized_current_lyric"],
                    "kudukku pottiya kuppaayam",
                )
        finally:
            server.shutdown()
            server.server_close()

    def test_match_player_single_player_mini_player_fallback(self):
        players = [
            {
                "player": "org.mpris.MediaPlayer2.firefox.instance_1_215",
                "title": "Have a Cigar",
                "artist": ["Pink Floyd"],
                "video_id": None,
                "duration_us": 308000000,
            }
        ]
        matched = core_main.match_player(players, None)
        self.assertIsNotNone(matched)
        self.assertEqual(matched["title"], "Have a Cigar")

        # Do not adopt mismatched video_id
        self.assertIsNone(core_main.match_player(players, "other_id"))


if __name__ == "__main__":
    unittest.main()
