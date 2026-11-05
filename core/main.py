from __future__ import annotations

import asyncio
import json
import re
import time
import urllib.error
import urllib.request

from .player import get_players
from .lyrics import get_lyrics
from .sync import parse_synced_lyrics, get_lyric_context


POLL_INTERVAL = 0.05
METADATA_INTERVAL = 1.0

RECEIVER_URL = "http://127.0.0.1:8765/state"
LYRICS_URL = "http://127.0.0.1:8765/lyrics"
EXTENSION_MAX_AGE = 5.0


def publish_lyrics(data: dict) -> bool:
    request = urllib.request.Request(
        LYRICS_URL,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=0.5) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


async def emit(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False), flush=True)
    await asyncio.to_thread(publish_lyrics, data)


def get_extension_state() -> dict | None:
    request = urllib.request.Request(
        RECEIVER_URL,
        headers={"Cache-Control": "no-cache"},
    )
    try:
        with urllib.request.urlopen(request, timeout=0.4) as response:
            payload = json.loads(response.read().decode("utf-8"))

        state = payload.get("state") if isinstance(payload, dict) else None
        if not isinstance(state, dict):
            return None

        received_at = state.get("serverReceivedAt")
        if not isinstance(received_at, (int, float)):
            return None
        if time.time() - received_at > EXTENSION_MAX_AGE:
            return None

        return state
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
    ):
        return None


def match_player(players: list[dict], video_id: str | None) -> dict | None:
    """Use MPRIS metadata only when its video ID exactly matches the tab."""
    if not video_id:
        return None
    return next(
        (player for player in players if player.get("video_id") == video_id),
        None,
    )


def clean_track_title(value: object) -> str:
    """Remove YouTube branding accidentally appended to a track title."""
    title = str(value or "").strip()
    title = re.sub(
        r"\s*[|–—-]\s*(?:YouTube Music|YouTube)\s*$",
        "",
        title,
        flags=re.IGNORECASE,
    )
    return title.strip()


def clean_artist_list(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def resolve_metadata(extension_state: dict, player: dict | None):
    """Combine browser DOM metadata with MPRIS metadata."""
    browser_title = clean_track_title(extension_state.get("mediaTitle"))
    player_title = clean_track_title((player or {}).get("title"))

    # Browser title is read from the active YouTube player UI. MPRIS is a
    # fallback because some browser MPRIS implementations expose stale titles.
    generic_titles = {
        "youtube",
        "youtube music",
        "home",
        "home - youtube music",
    }
    if browser_title.casefold() in generic_titles:
        browser_title = ""

    title = browser_title or player_title

    browser_artists = clean_artist_list(extension_state.get("mediaArtist"))
    player_artists = clean_artist_list((player or {}).get("artist"))
    artists = browser_artists or player_artists

    duration = extension_state.get("duration")
    if not isinstance(duration, (int, float)) or duration <= 0:
        duration_us = (player or {}).get("duration_us")
        duration = (
            duration_us / 1_000_000
            if isinstance(duration_us, (int, float)) and duration_us > 0
            else None
        )

    duration_us = int(duration * 1_000_000) if duration else None
    return title, artists, duration_us


async def main() -> None:
    current_track_key = None
    current_lyrics = None
    current_lines = []

    cached_players: list[dict] = []
    current_player = None
    last_metadata_refresh = 0.0
    last_video_id = None
    last_output = None

    while True:
        try:
            extension_state = await asyncio.to_thread(get_extension_state)

            if not extension_state:
                output = {"status": "waiting_for_extension"}
                if output != last_output:
                    await emit(output)
                    last_output = output
                current_track_key = None
                current_lyrics = None
                current_lines = []
                current_player = None
                last_video_id = None
                await asyncio.sleep(POLL_INTERVAL)
                continue

            if extension_state.get("ended"):
                output = {"status": "playback_ended"}
                if output != last_output:
                    await emit(output)
                    last_output = output
                await asyncio.sleep(POLL_INTERVAL)
                continue

            video_id = extension_state.get("videoId")
            now = time.monotonic()

            if (
                now - last_metadata_refresh >= METADATA_INTERVAL
                or video_id != last_video_id
            ):
                try:
                    cached_players = await get_players()
                except Exception as error:
                    print(f"[Lyrica] MPRIS lookup failed: {error}", flush=True)
                    cached_players = []

                current_player = match_player(cached_players, video_id)
                last_metadata_refresh = now
                last_video_id = video_id

            title, artists, duration_us = resolve_metadata(
                extension_state,
                current_player,
            )

            if not title:
                output = {
                    "status": "metadata_unavailable",
                    "video_id": video_id,
                    "page_title": extension_state.get("pageTitle"),
                }
                if output != last_output:
                    await emit(output)
                    last_output = output
                await asyncio.sleep(POLL_INTERVAL)
                continue

            track_key = (video_id, title, tuple(artists))
            if track_key != current_track_key:
                current_track_key = track_key
                print(
                    f"[Lyrica] Track detected: {title} — "
                    f"{', '.join(artists) if artists else 'artist unknown'}",
                    flush=True,
                )
                try:
                    current_lyrics = await asyncio.to_thread(
                        get_lyrics,
                        title,
                        artists,
                        duration_us,
                    )
                except Exception as error:
                    print(f"[Lyrica] Lyrics lookup failed: {error}", flush=True)
                    current_lyrics = None

                synced = (
                    current_lyrics.get("syncedLyrics")
                    if current_lyrics else None
                )
                current_lines = parse_synced_lyrics(synced) if synced else []
                last_output = None

            common = {
                "track": title,
                "artist": artists,
                "video_id": video_id,
                "paused": bool(extension_state.get("paused")),
                "current_time": extension_state.get("currentTime"),
                "duration": extension_state.get("duration"),
            }

            if not current_lyrics:
                output = {
                    "status": "lyrics_not_found",
                    "current_lyric": None,
                    **common,
                }
            elif not current_lyrics.get("syncedLyrics"):
                output = {
                    "status": "plain_lyrics_only",
                    "lyrics": current_lyrics.get("plainLyrics"),
                    "current_lyric": None,
                    **common,
                }
            else:
                position = extension_state.get("currentTime")
                context = (
                    get_lyric_context(current_lines, position)
                    if isinstance(position, (int, float))
                    else {
                        "previous_lyric": None,
                        "current_lyric": None,
                        "next_lyric": None,
                    }
                )
                current_line = context["current_lyric"]

                if current_line is None:
                    lyric_status = "before_first_lyric"
                elif not current_line.strip():
                    lyric_status = "instrumental"
                else:
                    lyric_status = "singing"

                output = {
                    "status": "success",
                    "lyric_status": lyric_status,
                    **context,
                    **common,
                }

            serialized = json.dumps(
                output,
                ensure_ascii=False,
                sort_keys=True,
            )
            if serialized != last_output:
                await emit(output)
                last_output = serialized

        except Exception as error:
            output = {"status": "error", "error": str(error)}
            serialized = json.dumps(output, sort_keys=True)
            if serialized != last_output:
                await emit(output)
                last_output = serialized

        await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
