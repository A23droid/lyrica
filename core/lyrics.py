
import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from difflib import SequenceMatcher

from .cache import get_cached, save_cached


API_URL = "https://lrclib.net/api/search"
USER_AGENT = "Lyrica/0.1.0 (Noctalia Lyrics Plugin)"

TRANSIENT_ERRORS = (429, 500, 502, 503, 504)
MAX_RETRIES = 3


def normalize(text):
    """Normalize text while preserving Unicode letters and numbers."""
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", str(text)).casefold()

    # Remove bracketed metadata such as (Live), [Remastered], etc.
    text = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", text)

    # Preserve letters and numbers from all languages.
    text = "".join(
        char if char.isalnum() else " "
        for char in text
    )

    return " ".join(text.split())


def similarity(a, b):
    """Return normalized text similarity."""
    return SequenceMatcher(
        None,
        normalize(a),
        normalize(b)
    ).ratio()


def make_cache_key(title, artists):
    """Generate a stable cache key."""
    normalized_title = normalize(title)
    normalized_artists = normalize("|".join(artists or []))

    raw_key = f"{normalized_title}|{normalized_artists}"

    return hashlib.sha256(
        raw_key.encode("utf-8")
    ).hexdigest()


def search_lrclib(title, artists):
    """Search LRCLIB for matching tracks."""
    artist = artists[0] if artists else ""

    params = urllib.parse.urlencode({
        "track_name": title,
        "artist_name": artist
    })

    url = f"{API_URL}?{params}"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json"
        }
    )

    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(
                request,
                timeout=10
            ) as response:
                data = json.loads(
                    response.read().decode("utf-8")
                )

                return data if isinstance(data, list) else []

        except urllib.error.HTTPError as error:
            if error.code not in TRANSIENT_ERRORS:
                raise

            if attempt == MAX_RETRIES - 1:
                raise

            retry_after = error.headers.get("Retry-After")

            delay = (
                int(retry_after)
                if retry_after and retry_after.isdigit()
                else 2 ** attempt
            )

            time.sleep(min(delay, 10))

        except (
            urllib.error.URLError,
            TimeoutError
        ):
            if attempt == MAX_RETRIES - 1:
                raise

            time.sleep(2 ** attempt)

    return []


def rank_candidate(
    candidate,
    title,
    artists,
    duration_seconds=None
):
    """Score a candidate using title, artist, duration and sync quality."""
    candidate_title = candidate.get("trackName", "")
    candidate_artist = candidate.get("artistName", "")

    title_score = similarity(
        title,
        candidate_title
    )

    artist_score = max(
        (
            similarity(artist, candidate_artist)
            for artist in (artists or [])
        ),
        default=0
    )

    candidate_duration = candidate.get("duration")
    duration_score = 0

    if duration_seconds and candidate_duration:
        difference = abs(
            duration_seconds - candidate_duration
        )

        duration_score = max(
            0,
            1 - difference / 30
        )

    # Prefer synchronized lyrics when candidates are otherwise similar.
    synced_bonus = (
        0.10 if candidate.get("syncedLyrics") else 0
    )

    return (
        title_score * 0.45
        + artist_score * 0.35
        + duration_score * 0.20
        + synced_bonus
    )


def get_lyrics(title, artists, duration_us=None):
    """Retrieve the best matching lyrics, using the local cache."""
    if not title:
        return None

    artists = artists or []

    duration_seconds = (
        duration_us / 1_000_000
        if duration_us
        else None
    )

    cache_key = make_cache_key(title, artists)

    # Return cached synchronized lyrics immediately.
    cached = get_cached(cache_key)

    if cached and cached.get("syncedLyrics"):
        return cached

    # If the cached result is plain-only, search again.
    try:
        candidates = search_lrclib(title, artists)
    except Exception as error:
        # Preserve a usable cached result if the API is unavailable.
        print(f"[Lyrica] LRCLIB search failed: {error}")

        return cached

    if not candidates:
        return cached

    ranked = sorted(
        candidates,
        key=lambda candidate: rank_candidate(
            candidate,
            title,
            artists,
            duration_seconds
        ),
        reverse=True
    )

    for candidate in ranked:
        synced_lyrics = candidate.get("syncedLyrics")
        plain_lyrics = candidate.get("plainLyrics")

        if not synced_lyrics and not plain_lyrics:
            continue

        result = {
            "track": candidate.get("trackName"),
            "artist": candidate.get("artistName"),
            "album": candidate.get("albumName"),
            "duration": candidate.get("duration"),
            "score": round(
                min(
                    1.0,
                    rank_candidate(
                        candidate,
                        title,
                        artists,
                        duration_seconds
                    )
                ),
                3
            ),
            "syncedLyrics": synced_lyrics,
            "plainLyrics": plain_lyrics
        }

        # Prefer synchronized results. Keep plain lyrics as fallback.
        if synced_lyrics:
            save_cached(cache_key, result)
            return result

        # Don't overwrite an existing plain result with another plain result.
        if not cached:
            cached = result

    if cached:
        save_cached(cache_key, cached)

    return cached


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Look up lyrics from LRCLIB."
    )
    parser.add_argument("title", help="Track title")
    parser.add_argument(
        "--artist",
        action="append",
        default=[],
        help="Artist name; can be supplied more than once",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Track duration in seconds",
    )
    args = parser.parse_args()

    duration_us = (
        int(args.duration * 1_000_000)
        if args.duration is not None
        else None
    )

    result = get_lyrics(args.title, args.artist, duration_us)
    print(json.dumps(result, indent=2, ensure_ascii=False))
