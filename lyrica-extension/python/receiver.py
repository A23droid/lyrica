
#!/usr/bin/env python3
"""Local HTTP receiver for Lyrica."""

from __future__ import annotations

import asyncio
import json
import threading
import time

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from dbus_next.aio import MessageBus
from dbus_next import BusType


HOST = "127.0.0.1"
PORT = 8765

_state_lock = threading.Lock()

_latest_state: dict[str, Any] | None = None
_latest_lyrics_state: dict[str, Any] | None = None


def is_extension_origin(origin: str | None) -> bool:
    """Allow requests originating from browser extensions only."""
    return bool(origin and origin.startswith("moz-extension://"))


async def toggle_play_pause(
    video_id: str | None = None
) -> tuple[bool, str | None]:

    bus = await MessageBus(bus_type=BusType.SESSION).connect()

    try:
        intro = await bus.introspect(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus"
        )

        obj = bus.get_proxy_object(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            intro
        )

        dbus = obj.get_interface("org.freedesktop.DBus")
        names = await dbus.call_list_names()

        candidates = []

        for name in names:
            if not name.startswith("org.mpris.MediaPlayer2."):
                continue

            try:
                player_intro = await bus.introspect(
                    name,
                    "/org/mpris/MediaPlayer2"
                )

                player_obj = bus.get_proxy_object(
                    name,
                    "/org/mpris/MediaPlayer2",
                    player_intro
                )

                props = player_obj.get_interface(
                    "org.freedesktop.DBus.Properties"
                )

                metadata = await props.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "Metadata"
                )

                status = await props.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "PlaybackStatus"
                )

                values = {
                    key: value.value
                    for key, value in metadata.value.items()
                }

                url = values.get("xesam:url", "")

                parsed_id = parse_qs(
                    urlparse(url).query
                ).get("v", [None])[0]

                if status.value in ("Playing", "Paused"):
                    candidates.append(
                        (name, player_obj, parsed_id)
                    )

            except Exception:
                continue

        selected = None

        if video_id:
            selected = next(
                (
                    item for item in candidates
                    if item[2] == video_id
                ),
                None
            )

        if selected is None and len(candidates) == 1:
            selected = candidates[0]

        if selected is None:
            return False, "No unambiguous active MPRIS player"

        player_interface = selected[1].get_interface(
            "org.mpris.MediaPlayer2.Player"
        )

        await player_interface.call_play_pause()

        return True, None

    finally:
        bus.disconnect()


class Handler(BaseHTTPRequestHandler):

    server_version = "LyricaReceiver/0.3"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin")

        if is_extension_origin(origin):
            self.send_header(
                "Access-Control-Allow-Origin",
                origin
            )

        self.send_header(
            "Access-Control-Allow-Methods",
            "GET, POST, OPTIONS"
        )

        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Cache-Control"
        )

        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any]
    ) -> None:

        body = json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8")

        self.send_response(status)

        self._cors_headers()

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )

        self.send_header(
            "Content-Length",
            str(len(body))
        )

        self.send_header("Cache-Control", "no-store")

        self.end_headers()

        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        """Handle browser CORS preflight requests."""

        self.send_response(204)

        self._cors_headers()

        self.send_header("Content-Length", "0")

        self.end_headers()

    def _read_json(self) -> dict[str, Any] | None:

        length = int(
            self.headers.get("Content-Length", "0")
        )

        if length <= 0 or length > 64_000:
            return None

        payload = json.loads(
            self.rfile.read(length).decode("utf-8")
        )

        if not isinstance(payload, dict):
            return None

        return payload

    def do_POST(self) -> None:

        global _latest_state, _latest_lyrics_state

        if self.path not in (
            "/playback",
            "/lyrics",
            "/control"
        ):
            self._send_json(404, {"error": "not_found"})
            return

        try:
            payload = self._read_json()

            if payload is None:
                self._send_json(
                    400,
                    {"error": "invalid_payload"}
                )
                return

            if self.path == "/control":

                if payload.get("action") != "play_pause":
                    self._send_json(
                        400,
                        {"error": "unsupported_action"}
                    )
                    return

                try:
                    ok, detail = asyncio.run(
                        toggle_play_pause(
                            payload.get("video_id")
                        )
                    )

                except Exception as error:
                    self._send_json(
                        503,
                        {
                            "ok": False,
                            "error": str(error)
                        }
                    )
                    return

                self._send_json(
                    200 if ok else 409,
                    {
                        "ok": ok,
                        "error": None if ok else detail
                    }
                )
                return

            if self.path == "/playback":

                required = (
                    "currentTime",
                    "paused",
                    "pageUrl"
                )

                if any(
                    key not in payload
                    for key in required
                ):
                    self._send_json(
                        400,
                        {"error": "invalid_payload"}
                    )
                    return

                if not isinstance(
                    payload["currentTime"],
                    (int, float)
                ):
                    self._send_json(
                        400,
                        {"error": "invalid_currentTime"}
                    )
                    return

                # IMPORTANT:
                # Do not reject inactive tabs here.
                # A YouTube Music tab can play audio in the background.
                # The extension background script handles arbitration.

                payload["serverReceivedAt"] = time.time()

                with _state_lock:
                    _latest_state = payload

            elif self.path == "/lyrics":

                payload["serverReceivedAt"] = time.time()

                with _state_lock:
                    _latest_lyrics_state = payload

            self._send_json(200, {"ok": True})

        except (
            ValueError,
            UnicodeDecodeError,
            json.JSONDecodeError
        ):
            self._send_json(
                400,
                {"error": "invalid_json"}
            )

    def do_GET(self) -> None:

        if self.path == "/state":

            with _state_lock:
                state = (
                    dict(_latest_state)
                    if _latest_state
                    else None
                )

        elif self.path == "/lyrics-state":

            with _state_lock:
                state = (
                    dict(_latest_lyrics_state)
                    if _latest_lyrics_state
                    else None
                )

        else:
            self._send_json(
                404,
                {"error": "not_found"}
            )
            return

        self._send_json(
            200,
            {"state": state}
        )


def main() -> None:

    server = ThreadingHTTPServer(
        (HOST, PORT),
        Handler
    )

    print(
        f"Lyrica receiver listening on "
        f"http://{HOST}:{PORT}"
    )

    print("GET  /state")
    print("POST /playback")
    print("GET  /lyrics-state")
    print("POST /lyrics")
    print("POST /control")

    try:
        server.serve_forever(
            poll_interval=0.5
        )

    except KeyboardInterrupt:
        print("\nStopping Lyrica receiver...")

    finally:
        server.server_close()


if __name__ == "__main__":
    main()
