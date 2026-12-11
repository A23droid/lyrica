#!/usr/bin/env python3
"""Local HTTP receiver for Lyrica."""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from dbus_next import BusType
from dbus_next.aio import MessageBus


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _parse_port(raw_port: object) -> int:
    if isinstance(raw_port, bool):
        raise ValueError(f"Invalid Lyrica port: {raw_port!r}")
    if isinstance(raw_port, int):
        port = raw_port
    elif isinstance(raw_port, str):
        text = raw_port.strip()
        if not text:
            raise ValueError("Empty Lyrica port")
        port = int(text)
    else:
        raise ValueError(f"Invalid Lyrica port: {raw_port!r}")
    if not 1 <= port <= 65535:
        raise ValueError(f"Lyrica port out of range (1-65535): {port}")
    return port


def _normalize_backend_url(raw_url: str) -> tuple[str, str, int]:
    trimmed = raw_url.strip()
    if not trimmed:
        raise ValueError("Backend URL cannot be empty")
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() != "http":
        raise ValueError(f"Backend URL must use http:// scheme: {raw_url!r}")
    if parsed.username or parsed.password:
        raise ValueError(f"Backend URL must not include credentials: {raw_url!r}")
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ValueError(f"Backend URL must be a base origin without path/query: {raw_url!r}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(f"Backend URL host must be loopback: {raw_url!r}")
    port = _parse_port(parsed.port if parsed.port is not None else DEFAULT_PORT)
    formatted_host = f"[{host}]" if ":" in host else host
    return f"http://{formatted_host}:{port}", host, port


def resolve_backend_config(
    environ: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> tuple[str, int, str]:
    """Resolve (host, port, base_url) from LYRICA_URL, LYRICA_HOST/PORT, XDG config, or defaults."""
    env = os.environ if environ is None else environ

    raw_url = env.get("LYRICA_URL", "").strip()
    if raw_url:
        base_url, host, port = _normalize_backend_url(raw_url)
        return host, port, base_url

    if config_path is None:
        explicit = env.get("LYRICA_CONFIG_FILE", "").strip()
        if explicit:
            config_path = Path(explicit).expanduser()
        else:
            xdg_home = env.get("XDG_CONFIG_HOME", "").strip()
            base = Path(xdg_home).expanduser() if xdg_home else Path.home() / ".config"
            config_path = base / "lyrica" / "config.json"

    file_host: str | None = None
    file_port: int | None = None
    if config_path.is_file():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Failed to read Lyrica config file {config_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"Config file {config_path} must contain a JSON object")
        cfg_url = data.get("backendUrl")
        if isinstance(cfg_url, str) and cfg_url.strip():
            _, file_host, file_port = _normalize_backend_url(cfg_url)
        else:
            if data.get("host") is not None:
                candidate = str(data["host"]).strip().lower()
                if candidate not in ALLOWED_LOOPBACK_HOSTS:
                    raise ValueError(f"Config host must be loopback: {data['host']!r}")
                file_host = candidate
            if data.get("port") is not None:
                file_port = _parse_port(data["port"])

    raw_host = env.get("LYRICA_HOST", "").strip()
    raw_port = env.get("LYRICA_PORT", "").strip()
    if raw_host:
        candidate = raw_host.lower()
        if candidate not in ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(f"LYRICA_HOST must be loopback: {raw_host!r}")
        host = candidate
    else:
        host = file_host or DEFAULT_HOST

    port = _parse_port(raw_port) if raw_port else (file_port if file_port is not None else DEFAULT_PORT)
    formatted_host = f"[{host}]" if ":" in host else host
    return host, port, f"http://{formatted_host}:{port}"


HOST, PORT, _ = resolve_backend_config()

_PATH_VIDEO_ID_RE = re.compile(r"^/(?:shorts|embed|live)/([^/?#]+)")

_state_lock = threading.Lock()
_latest_state: dict[str, Any] | None = None
_latest_lyrics_state: dict[str, Any] | None = None


def extract_video_id(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/", 1)[0]
        return candidate or None
    query_id = parse_qs(parsed.query).get("v", [None])[0]
    if query_id:
        return query_id
    match = _PATH_VIDEO_ID_RE.match(parsed.path)
    return match.group(1) if match else None


def is_extension_origin(origin: str | None) -> bool:
    """Allow requests originating from browser extensions only."""
    return bool(origin and origin.startswith("moz-extension://"))


async def toggle_play_pause(
    video_id: str | None = None,
) -> tuple[bool, str | None]:
    bus = await MessageBus(bus_type=BusType.SESSION).connect()

    try:
        intro = await bus.introspect(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
        )
        obj = bus.get_proxy_object(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            intro,
        )
        dbus = obj.get_interface("org.freedesktop.DBus")
        names = await dbus.call_list_names()

        candidates = []

        for name in names:
            if not name.startswith("org.mpris.MediaPlayer2."):
                continue

            try:
                player_intro = await bus.introspect(name, "/org/mpris/MediaPlayer2")
                player_obj = bus.get_proxy_object(
                    name,
                    "/org/mpris/MediaPlayer2",
                    player_intro,
                )
                props = player_obj.get_interface("org.freedesktop.DBus.Properties")
                metadata = await props.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "Metadata",
                )
                status = await props.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "PlaybackStatus",
                )

                values = {
                    key: value.value
                    for key, value in metadata.value.items()
                }
                url = values.get("xesam:url", "")
                parsed_id = extract_video_id(url)

                if status.value in ("Playing", "Paused"):
                    candidates.append((name, player_obj, parsed_id))

            except Exception:
                continue

        selected = None
        if video_id:
            selected = next(
                (item for item in candidates if item[2] == video_id),
                None,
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

    server_version = "LyricaReceiver/0.4"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin")

        if is_extension_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)

        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Cache-Control",
        )
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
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
        raw_length = self.headers.get("Content-Length", "0")
        if not raw_length.isdigit():
            return None

        length = int(raw_length)
        if length <= 0 or length > 256_000:
            return None

        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(payload, dict):
            return None

        return payload

    def do_POST(self) -> None:
        global _latest_state, _latest_lyrics_state

        if self.path not in ("/playback", "/lyrics", "/control"):
            self._send_json(404, {"error": "not_found"})
            return

        try:
            payload = self._read_json()
            if payload is None:
                self._send_json(400, {"error": "invalid_payload"})
                return

            if self.path == "/control":
                if payload.get("action") != "play_pause":
                    self._send_json(400, {"error": "unsupported_action"})
                    return

                try:
                    ok, detail = asyncio.run(
                        toggle_play_pause(payload.get("video_id"))
                    )
                except Exception as error:
                    self._send_json(
                        503,
                        {"ok": False, "error": str(error)},
                    )
                    return

                self._send_json(
                    200 if ok else 409,
                    {"ok": ok, "error": None if ok else detail},
                )
                return

            if self.path == "/playback":
                required = ("currentTime", "paused", "pageUrl")
                if any(key not in payload for key in required):
                    self._send_json(400, {"error": "invalid_payload"})
                    return

                if not isinstance(payload["currentTime"], (int, float)):
                    self._send_json(400, {"error": "invalid_currentTime"})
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

        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid_json"})

    def do_GET(self) -> None:
        if self.path == "/health":
            addr = getattr(self.server, "server_address", (HOST, PORT))
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "lyrica",
                    "host": addr[0],
                    "port": addr[1],
                },
            )
            return

        if self.path == "/state":
            with _state_lock:
                state = dict(_latest_state) if _latest_state else None
        elif self.path == "/lyrics-state":
            with _state_lock:
                state = dict(_latest_lyrics_state) if _latest_lyrics_state else None
        else:
            self._send_json(404, {"error": "not_found"})
            return

        self._send_json(200, {"state": state})


def main() -> None:
    host, port, base_url = resolve_backend_config()
    server = ThreadingHTTPServer((host, port), Handler)

    print(f"Lyrica receiver listening on {base_url}", flush=True)
    print("GET  /health", flush=True)
    print("GET  /state", flush=True)
    print("POST /playback", flush=True)
    print("GET  /lyrics-state", flush=True)
    print("POST /lyrics", flush=True)
    print("POST /control", flush=True)

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nStopping Lyrica receiver...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
