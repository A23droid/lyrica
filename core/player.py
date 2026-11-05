
import asyncio
import sys
from urllib.parse import urlparse, parse_qs

from dbus_next.aio import MessageBus
from dbus_next import BusType


MPRIS_PREFIX = "org.mpris.MediaPlayer2."


def extract_video_id(url):
    if not url:
        return None

    return parse_qs(urlparse(url).query).get("v", [None])[0]


async def get_players():
    bus = await MessageBus(bus_type=BusType.SESSION).connect()

    try:
        introspection = await bus.introspect(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus"
        )

        obj = bus.get_proxy_object(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            introspection
        )

        dbus = obj.get_interface("org.freedesktop.DBus")
        names = await dbus.call_list_names()

        players = []

        for name in names:
            if not name.startswith(MPRIS_PREFIX):
                continue

            try:
                intro = await bus.introspect(
                    name,
                    "/org/mpris/MediaPlayer2"
                )

                player_obj = bus.get_proxy_object(
                    name,
                    "/org/mpris/MediaPlayer2",
                    intro
                )

                properties = player_obj.get_interface(
                    "org.freedesktop.DBus.Properties"
                )

                metadata = await properties.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "Metadata"
                )

                status = await properties.call_get(
                    "org.mpris.MediaPlayer2.Player",
                    "PlaybackStatus"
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
                    "duration_us": data.get("mpris:length")
                })

            except Exception as error:
                print(
                    f"Skipping {name}: {error}",
                    file=sys.stderr
                )

        return players

    finally:
        bus.disconnect()


if __name__ == "__main__":
    async def run():
        import json
        for player in await get_players():
            print(json.dumps(player, indent=2))

    asyncio.run(run())
