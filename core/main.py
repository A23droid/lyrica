from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import urllib.error
import urllib.request

from .config import resolve_backend_config
from .lyrics import get_lyrics
from .metadata import clean_artist_list, clean_track_title, parse_track_metadata
from .player import get_players
from .sync import get_current_index, get_lyric_context, is_instrumental_line, parse_synced_lyrics
from .transliterate import detect_script, romanize_text


POLL_INTERVAL = 0.05
METADATA_INTERVAL = 1.0
EXTENSION_MAX_AGE = 8.0
MAX_EXTRAPOLATION_SECONDS = 1.5


def get_receiver_base_url() -> str:
    _, _, base_url = resolve_backend_config()
    return base_url


def publish_lyrics(data: dict, base_url: str | None = None) -> bool:
    url = f"{base_url or get_receiver_base_url()}/lyrics"
    request = urllib.request.Request(
        url,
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


async def emit(
    data: dict,
    *,
    log_stdout: bool = True,
    base_url: str | None = None,
) -> None:
    if log_stdout:
        print(json.dumps(data, ensure_ascii=False), flush=True)
    await asyncio.to_thread(publish_lyrics, data, base_url)


def get_extension_state(base_url: str | None = None) -> dict | None:
    url = f"{base_url or get_receiver_base_url()}/state"
    request = urllib.request.Request(
        url,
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
    """Use MPRIS metadata when video ID matches, or safe single-player fallback when absent."""
    if video_id:
        matched = next(
            (player for player in players if player.get("video_id") == video_id),
            None,
        )
        if matched is not None:
            return matched

    # On YouTube Music home mini-player when neither side has ?v=, allow safe single-player fallback.
    if not video_id and len(players) == 1 and not players[0].get("video_id"):
        return players[0]

    return None


def resolve_metadata(
    extension_state: dict,
    player: dict | None,
) -> tuple[str, list[str], str, list[str], int | None]:
    """Combine browser DOM metadata with MPRIS metadata and return (title, artists, raw_title, raw_artists, duration_us)."""
    browser_title = clean_track_title(extension_state.get("mediaTitle"))
    player_title = clean_track_title((player or {}).get("title"))

    generic_titles = {
        "youtube",
        "youtube music",
        "home",
        "home - youtube music",
    }
    if browser_title.casefold() in generic_titles:
        browser_title = ""
    if player_title.casefold() in generic_titles:
        player_title = ""

    raw_title = browser_title or player_title

    browser_artists = clean_artist_list(extension_state.get("mediaArtist"))
    player_artists = clean_artist_list((player or {}).get("artist"))
    raw_artists = browser_artists or player_artists

    title, artists = parse_track_metadata(raw_title, raw_artists)

    duration = extension_state.get("duration")
    if not isinstance(duration, (int, float)) or duration <= 0:
        duration_us = (player or {}).get("duration_us")
        duration = (
            duration_us / 1_000_000
            if isinstance(duration_us, (int, float)) and duration_us > 0
            else None
        )

    duration_us = int(duration * 1_000_000) if duration else None
    return title, artists, raw_title, raw_artists, duration_us


def compute_effective_position(extension_state: dict) -> float | None:
    """Compensate playback position for IPC latency while playing."""
    position = extension_state.get("currentTime")
    if not isinstance(position, (int, float)):
        return None

    pos = float(position)
    paused = bool(extension_state.get("paused"))
    ended = bool(extension_state.get("ended"))
    ad_playing = bool(extension_state.get("adPlaying"))

    if not paused and not ended and not ad_playing:
        received_at = extension_state.get("serverReceivedAt")
        rate = extension_state.get("playbackRate")
        playback_rate = float(rate) if isinstance(rate, (int, float)) and rate > 0 else 1.0
        if isinstance(received_at, (int, float)):
            age = min(max(0.0, time.time() - float(received_at)), MAX_EXTRAPOLATION_SECONDS)
            pos += age * playback_rate

    duration = extension_state.get("duration")
    if isinstance(duration, (int, float)) and duration > 0:
        pos = min(pos, float(duration))

    return max(0.0, pos)


def _prepare_romanization(lines: list[dict[str, object]]) -> tuple[str, list[str | None]]:
    combined = "\n".join(str(line.get("text") or "") for line in lines)
    script = detect_script(combined)
    if script != "latin":
        romanized = [romanize_text(str(line.get("text") or "")) for line in lines]
        return script, romanized
    return script, [None] * len(lines)


def _summary_key(output: dict) -> str:
    """Subset of fields whose changes should be logged to stdout."""
    summary = {
        k: output.get(k)
        for k in (
            "status",
            "lyric_status",
            "track",
            "artist",
            "video_id",
            "paused",
            "current_lyric",
            "romanized_current_lyric",
        )
    }
    return json.dumps(summary, ensure_ascii=False, sort_keys=True)


async def main() -> None:
    base_url = get_receiver_base_url()
    print(f"[Lyrica] Backend URL: {base_url}", flush=True)

    current_track_key = None
    current_lyrics = None
    current_lines: list[dict[str, object]] = []
    romanized_lines: list[str | None] = []
    current_script = "latin"
    romanized_plain: str | None = None
    loading_lyrics = False

    lookup_generation = 0
    lookup_task: asyncio.Task | None = None
    lookup_cancel_event: threading.Event | None = None

    cached_players: list[dict] = []
    current_player = None
    last_metadata_refresh = 0.0
    last_video_id = None
    last_output = None
    last_logged_summary = None

    async def cancel_pending_lookup() -> None:
        nonlocal lookup_task, lookup_cancel_event
        if lookup_cancel_event is not None:
            lookup_cancel_event.set()
        if lookup_task is not None and not lookup_task.done():
            lookup_task.cancel()
            try:
                await lookup_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        lookup_task = None
        lookup_cancel_event = None

    async def start_lookup(
        generation: int,
        raw_title: str,
        raw_artists: list[str],
        duration_us: int | None,
        cancel_event: threading.Event,
        album: str | None = None,
    ) -> dict | None:
        try:
            result = await asyncio.to_thread(
                get_lyrics,
                raw_title,
                raw_artists,
                duration_us,
                cancel_event,
                album,
            )
            return result if generation == lookup_generation else None
        except asyncio.CancelledError:
            raise
        except Exception as error:
            print(f"[Lyrica] Lyrics lookup failed: {error}", flush=True)
            return None

    while True:
        try:
            # Harvest completed background lyrics lookup if ready.
            if lookup_task is not None and lookup_task.done():
                loading_lyrics = False
                try:
                    fetched = lookup_task.result()
                except asyncio.CancelledError:
                    fetched = None
                except Exception as error:
                    print(f"[Lyrica] Lyrics task error: {error}", flush=True)
                    fetched = None
                lookup_task = None
                lookup_cancel_event = None

                current_lyrics = fetched
                synced = current_lyrics.get("syncedLyrics") if current_lyrics else None
                plain = current_lyrics.get("plainLyrics") if current_lyrics else None
                current_lines = parse_synced_lyrics(synced) if synced else []
                if current_lines:
                    current_script, romanized_lines = _prepare_romanization(current_lines)
                    romanized_plain = None
                elif plain:
                    current_script = detect_script(plain)
                    romanized_lines = []
                    romanized_plain = (
                        romanize_text(plain)
                        if current_script != "latin"
                        else None
                    )
                else:
                    current_script = "latin"
                    romanized_lines = []
                    romanized_plain = None
                last_output = None

            extension_state = await asyncio.to_thread(get_extension_state, base_url)

            if not extension_state or extension_state.get("tabClosed"):
                output = {"status": "waiting_for_extension"}
                serialized = json.dumps(output, ensure_ascii=False, sort_keys=True)
                if serialized != last_output:
                    await emit(output, base_url=base_url)
                    last_output = serialized
                await cancel_pending_lookup()
                current_track_key = None
                current_lyrics = None
                current_lines = []
                romanized_lines = []
                romanized_plain = None
                current_script = "latin"
                loading_lyrics = False
                current_player = None
                last_video_id = None
                await asyncio.sleep(POLL_INTERVAL)
                continue

            if extension_state.get("ended"):
                output = {"status": "playback_ended"}
                serialized = json.dumps(output, ensure_ascii=False, sort_keys=True)
                if serialized != last_output:
                    await emit(output, base_url=base_url)
                    last_output = serialized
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

            title, artists, raw_title, raw_artists, duration_us = resolve_metadata(
                extension_state,
                current_player,
            )

            if not title:
                output = {
                    "status": "metadata_unavailable",
                    "video_id": video_id,
                    "page_title": extension_state.get("pageTitle"),
                }
                serialized = json.dumps(output, ensure_ascii=False, sort_keys=True)
                if serialized != last_output:
                    await emit(output, base_url=base_url)
                    last_output = serialized
                await asyncio.sleep(POLL_INTERVAL)
                continue

            track_key = (video_id, title, tuple(artists))
            if track_key != current_track_key:
                await cancel_pending_lookup()
                current_track_key = track_key
                current_lyrics = None
                current_lines = []
                romanized_lines = []
                romanized_plain = None
                current_script = "latin"
                loading_lyrics = True
                lookup_generation += 1
                lookup_cancel_event = threading.Event()

                print(
                    f"[Lyrica] Track detected: {title} — "
                    f"{', '.join(artists) if artists else 'artist unknown'}",
                    flush=True,
                )

                album = (
                    extension_state.get("mediaAlbum")
                    or (current_player or {}).get("album")
                    or None
                )
                lookup_task = asyncio.create_task(
                    start_lookup(
                        lookup_generation,
                        raw_title or title,
                        raw_artists or artists,
                        duration_us,
                        lookup_cancel_event,
                        album,
                    )
                )
                last_output = None

            effective_pos = compute_effective_position(extension_state)
            common = {
                "track": title,
                "artist": artists,
                "video_id": video_id,
                "paused": bool(extension_state.get("paused")),
                "current_time": (
                    round(effective_pos, 3)
                    if effective_pos is not None
                    else extension_state.get("currentTime")
                ),
                "duration": extension_state.get("duration"),
                "script": current_script,
            }

            if extension_state.get("adPlaying"):
                output = {
                    "status": "ad_playing",
                    "current_lyric": None,
                    **common,
                }
            elif loading_lyrics:
                output = {
                    "status": "loading_lyrics",
                    "current_lyric": None,
                    **common,
                }
            elif not current_lyrics:
                output = {
                    "status": "lyrics_not_found",
                    "current_lyric": None,
                    **common,
                }
            elif current_lyrics.get("instrumental") and not current_lyrics.get("syncedLyrics"):
                output = {
                    "status": "instrumental",
                    "lyric_status": "instrumental",
                    "current_lyric": None,
                    **common,
                }
            elif not current_lyrics.get("syncedLyrics"):
                output = {
                    "status": "plain_lyrics_only",
                    "lyrics": current_lyrics.get("plainLyrics"),
                    "romanized_lyrics": romanized_plain,
                    "current_lyric": None,
                    **common,
                }
            else:
                if effective_pos is not None:
                    context = get_lyric_context(current_lines, effective_pos)
                    idx = get_current_index(current_lines, effective_pos)
                    if idx < 0:
                        rom_prev = None
                        rom_curr = None
                        rom_next = romanized_lines[0] if romanized_lines else None
                    else:
                        rom_prev = romanized_lines[idx - 1] if idx > 0 else None
                        rom_curr = romanized_lines[idx]
                        rom_next = (
                            romanized_lines[idx + 1]
                            if idx + 1 < len(romanized_lines)
                            else None
                        )
                else:
                    context = {
                        "previous_lyric": None,
                        "current_lyric": None,
                        "next_lyric": None,
                    }
                    rom_prev = None
                    rom_curr = None
                    rom_next = None

                current_line = context["current_lyric"]

                if current_line is None:
                    lyric_status = "before_first_lyric"
                elif is_instrumental_line(current_line):
                    lyric_status = "instrumental"
                else:
                    lyric_status = "singing"

                output = {
                    "status": "success",
                    "lyric_status": lyric_status,
                    **context,
                    "romanized_previous_lyric": rom_prev,
                    "romanized_current_lyric": rom_curr,
                    "romanized_next_lyric": rom_next,
                    **common,
                }

            serialized = json.dumps(
                output,
                ensure_ascii=False,
                sort_keys=True,
            )
            if serialized != last_output:
                summary = _summary_key(output)
                should_log = summary != last_logged_summary
                await emit(output, log_stdout=should_log, base_url=base_url)
                last_output = serialized
                last_logged_summary = summary

        except Exception as error:
            output = {"status": "error", "error": str(error)}
            serialized = json.dumps(output, sort_keys=True)
            if serialized != last_output:
                await emit(output, base_url=base_url)
                last_output = serialized

        await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
