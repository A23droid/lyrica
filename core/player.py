from __future__ import annotations

import asyncio
import re
import sys
from urllib.parse import parse_qs, urlparse

from dbus_next import BusType
from dbus_next.aio import MessageBus


MPRIS_PREFIX = "org.mpris.MediaPlayer2."
_PATH_VIDEO_ID_RE = re.compile(r"^/(?:shorts|embed|live)/([^/?#]+)")

_bus: MessageBus | None = None
_bus_lock = asyncio.Lock()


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


async def _get_bus() -> MessageBus:
    global _bus
    if _bus is not None and _bus.connected:
        return _bus
    _bus = await MessageBus(bus_type=BusType.SESSION).connect()
    return _bus


async def _reset_bus() -> None:
    global _bus
    if _bus is not None:
        try:
            _bus.disconnect()
        except Exception:
            pass
        _bus = None


async def _query_players(bus: MessageBus) -> list[dict]:
    introspection = await bus.introspect(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
    )
    obj = bus.get_proxy_object(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
        introspection,
    )
    dbus = obj.get_interface("org.freedesktop.DBus")
    names = await dbus.call_list_names()

    players: list[dict] = []

    for name in names:
        if not name.startswith(MPRIS_PREFIX):
            continue

        try:
            intro = await bus.introspect(name, "/org/mpris/MediaPlayer2")
            player_obj = bus.get_proxy_object(name, "/org/mpris/MediaPlayer2", intro)
            properties = player_obj.get_interface("org.freedesktop.DBus.Properties")

            metadata = await properties.call_get(
                "org.mpris.MediaPlayer2.Player",
                "Metadata",
            )
            status = await properties.call_get(
                "org.mpris.MediaPlayer2.Player",
                "PlaybackStatus",
            )

            if status.value not in ("Playing", "Paused"):
                continue

            data = {
                key: value.value
                for key, value in metadata.value.items()
            }
            url = data.get("xesam:url", "")

            players.append({
                "player": name,
                "status": status.value,
                "title": data.get("xesam:title", ""),
                "artist": data.get("xesam:artist", []),
                "album": data.get("xesam:album", ""),
                "url": url,
                "video_id": extract_video_id(url),
                "duration_us": data.get("mpris:length"),
            })

        except Exception as error:
            print(f"Skipping {name}: {error}", file=sys.stderr)

    return players


async def get_players() -> list[dict]:
    async with _bus_lock:
        for attempt in range(2):
            try:
                bus = await _get_bus()
                return await _query_players(bus)
            except Exception:
                await _reset_bus()
                if attempt == 1:
                    raise
    return []


if __name__ == "__main__":
    async def run() -> None:
        import json
        try:
            for player in await get_players():
                print(json.dumps(player, indent=2))
        finally:
            await _reset_bus()

    asyncio.run(run())
