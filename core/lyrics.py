from __future__ import annotations

import email.utils
import hashlib
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

from .cache import get_cached, save_cached
from .metadata import build_search_candidates, is_noise_artist, parse_track_metadata
from .sync import parse_synced_lyrics


API_URL = "https://lrclib.net/api/search"
USER_AGENT = "Lyrica/0.2.0 (Noctalia Lyrics Plugin)"

TRANSIENT_ERRORS = (429, 500, 502, 503, 504)
MAX_RETRIES = 3
MAX_SEARCH_QUERIES = 4
CACHE_SCHEMA_VERSION = 2
PLAIN_RETRY_TTL_SECONDS = 24 * 3600
INSTRUMENTAL_TTL_SECONDS = 7 * 24 * 3600
NOT_FOUND_TTL_SECONDS = 30 * 60

_rate_limit_lock = threading.Lock()
_rate_limit_until = 0.0


def normalize(text: object) -> str:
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


def similarity(a: object, b: object) -> float:
    """Return normalized text similarity in [0.0, 1.0]."""
    na = normalize(a)
    nb = normalize(b)
    if not na and not nb:
        return 1.0
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def make_cache_key(
    title: object,
    artists: list[str] | None,
    duration_seconds: float | None = None,
) -> str:
    """Generate a stable cache key, bucketed by duration when available."""
    normalized_title = normalize(title)
    normalized_artists = normalize("|".join(artists or []))

    raw_key = f"{normalized_title}|{normalized_artists}"
    if duration_seconds and duration_seconds > 0:
        bucket = int(round(float(duration_seconds) / 60.0))
        raw_key = f"{raw_key}|dur:{bucket}"

    return hashlib.sha256(
        raw_key.encode("utf-8")
    ).hexdigest()


def _parse_retry_after(header_value: str | None) -> float:
    if not header_value:
        return 0.0
    value = header_value.strip()
    if value.isdigit():
        return float(int(value))
    try:
        dt = email.utils.parsedate_to_datetime(value)
        return max(0.0, dt.timestamp() - time.time())
    except (TypeError, ValueError):
        return 0.0


def _sleep_cancelable(seconds: float, cancel_event: threading.Event | None) -> bool:
    """Sleep up to `seconds`, returning False if canceled early."""
    if seconds <= 0:
        return not (cancel_event and cancel_event.is_set())
    if cancel_event is not None:
        return not cancel_event.wait(seconds)
    time.sleep(seconds)
    return True


def _request_lrclib(
    params: dict[str, str],
    cancel_event: threading.Event | None = None,
) -> list[dict]:
    global _rate_limit_until

    with _rate_limit_lock:
        cooldown = _rate_limit_until - time.monotonic()
    if cooldown > 0:
        raise RuntimeError(f"LRCLIB rate-limit cooldown active ({cooldown:.1f}s remaining)")

    query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
    url = f"{API_URL}?{query}"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )

    for attempt in range(MAX_RETRIES):
        if cancel_event and cancel_event.is_set():
            return []

        try:
            with urllib.request.urlopen(request, timeout=6) as response:
                data = json.loads(response.read().decode("utf-8"))
                return data if isinstance(data, list) else []

        except urllib.error.HTTPError as error:
            if error.code not in TRANSIENT_ERRORS:
                raise

            retry_after = _parse_retry_after(error.headers.get("Retry-After"))
            delay = retry_after if retry_after > 0 else float(2 ** attempt)

            if error.code == 429 and delay > 10:
                with _rate_limit_lock:
                    _rate_limit_until = max(
                        _rate_limit_until,
                        time.monotonic() + min(delay, 60.0),
                    )
                raise

            if attempt == MAX_RETRIES - 1:
                if error.code == 429:
                    with _rate_limit_lock:
                        _rate_limit_until = max(
                            _rate_limit_until,
                            time.monotonic() + min(max(delay, 5.0), 60.0),
                        )
                raise

            if not _sleep_cancelable(min(delay, 8.0), cancel_event):
                return []

        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == MAX_RETRIES - 1:
                raise
            if not _sleep_cancelable(float(2 ** attempt), cancel_event):
                return []

    return []


def search_lrclib(
    title: str,
    artists: list[str] | None,
    cancel_event: threading.Event | None = None,
) -> list[dict]:
    """Search LRCLIB for matching tracks."""
    artist = artists[0] if artists else ""
    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist
    return _request_lrclib(params, cancel_event=cancel_event)


def _duration_is_plausible(
    duration_seconds: float | None,
    candidate_duration: float | int | None,
) -> bool:
    if not duration_seconds or not candidate_duration:
        return True
    if duration_seconds >= 30 and candidate_duration < 15:
        return False
    difference = abs(duration_seconds - float(candidate_duration))
    max_allowed = max(30.0, min(90.0, 0.15 * duration_seconds))
    return difference <= max_allowed


def _synced_span(synced_lyrics: str | None) -> tuple[float, float] | None:
    if not synced_lyrics:
        return None
    lines = parse_synced_lyrics(synced_lyrics)
    if not lines:
        return None
    return float(lines[0]["time"]), float(lines[-1]["time"])


def _consensus_candidate_ids(candidates: list[dict]) -> set[int]:
    """Identify synced candidates whose (first, last) lyric span matches the majority cluster."""
    spans: list[tuple[int, float, float]] = []
    for idx, cand in enumerate(candidates):
        span = _synced_span(cand.get("syncedLyrics"))
        if span is not None:
            spans.append((idx, span[0], span[1]))

    if len(spans) < 3:
        return set()

    clusters: list[set[int]] = []
    for idx, first_t, last_t in spans:
        members = {
            j
            for j, f2, l2 in spans
            if abs(first_t - f2) <= 20.0 and abs(last_t - l2) <= 20.0
        }
        clusters.append(members)

    best_cluster = max(clusters, key=len)
    if len(best_cluster) < 2:
        return set()
    second_best = max((len(c) for c in clusters if not c.issubset(best_cluster)), default=0)
    if len(best_cluster) > second_best:
        return best_cluster
    return set()


def rank_candidate(
    candidate: dict,
    title: str,
    artists: list[str] | None,
    duration_seconds: float | None = None,
    *,
    album: str | None = None,
    in_consensus: bool = False,
) -> float:
    """Score a candidate in [0.0, 1.0] using title, artist, duration, album, and sync consensus."""
    candidate_title = candidate.get("trackName", "")
    candidate_artist = candidate.get("artistName", "")
    candidate_album = candidate.get("albumName", "")

    title_score = similarity(title, candidate_title)
    raw_q = unicodedata.normalize("NFKC", str(title or "")).casefold().strip()
    raw_c = unicodedata.normalize("NFKC", str(candidate_title or "")).casefold().strip()
    raw_title_fidelity = (
        SequenceMatcher(None, raw_q, raw_c).ratio()
        if raw_q and raw_c
        else title_score
    )

    artist_score = max(
        (similarity(artist, candidate_artist) for artist in (artists or [])),
        default=0.0,
    )

    candidate_duration = candidate.get("duration")
    duration_score = 0.0
    duration_penalty = 0.0

    if duration_seconds and candidate_duration:
        difference = abs(duration_seconds - float(candidate_duration))
        duration_score = (
            0.7 * max(0.0, 1.0 - difference / 15.0)
            + 0.3 * max(0.0, 1.0 - difference / 90.0)
        )
        if not _duration_is_plausible(duration_seconds, candidate_duration):
            duration_penalty = 0.55

    album_score = 0.0
    if album and candidate_album:
        sim_album = similarity(album, candidate_album)
        if sim_album >= 0.55:
            album_score = sim_album

    synced = candidate.get("syncedLyrics")
    synced_bonus = 0.05 if synced else 0.0
    consensus_bonus = 0.05 if (synced and in_consensus) else 0.0

    span_penalty = 0.0
    if synced and candidate_duration:
        span = _synced_span(synced)
        if span and span[1] > float(candidate_duration) + 10.0:
            span_penalty = 0.25

    raw = (
        title_score * 0.35
        + raw_title_fidelity * 0.10
        + artist_score * 0.25
        + duration_score * 0.15
        + album_score * 0.05
        + synced_bonus
        + consensus_bonus
        - duration_penalty
        - span_penalty
    )
    return max(0.0, min(1.0, raw))


def is_candidate_acceptable(
    candidate: dict,
    title: str,
    artists: list[str] | None,
    duration_seconds: float | None = None,
) -> bool:
    """Verify a candidate meets minimum title/artist/duration match quality."""
    candidate_title = candidate.get("trackName", "")
    candidate_artist = candidate.get("artistName", "")
    candidate_duration = candidate.get("duration")

    if not _duration_is_plausible(duration_seconds, candidate_duration):
        return False

    norm_query = normalize(title)
    norm_cand = normalize(candidate_title)
    if not norm_query or not norm_cand:
        return False

    title_score = similarity(title, candidate_title)
    contained = (
        len(norm_query) >= 4
        and (norm_query in norm_cand or norm_cand in norm_query)
    )
    if title_score < 0.48 and not contained:
        return False

    valid_artists = [a for a in (artists or []) if not is_noise_artist(a)]
    if valid_artists:
        artist_score = max(
            similarity(artist, candidate_artist) for artist in valid_artists
        )
        if artist_score < 0.32 and title_score < 0.85:
            return False

    return True


def _build_result(
    candidate: dict,
    score: float,
) -> dict:
    return {
        "cacheVersion": CACHE_SCHEMA_VERSION,
        "track": candidate.get("trackName"),
        "artist": candidate.get("artistName"),
        "album": candidate.get("albumName"),
        "duration": candidate.get("duration"),
        "score": round(score, 3),
        "instrumental": bool(candidate.get("instrumental")),
        "syncedLyrics": candidate.get("syncedLyrics"),
        "plainLyrics": candidate.get("plainLyrics"),
    }


def _cached_entry_usable(cached: dict | None, duration_seconds: float | None) -> bool:
    if not cached:
        return False
    if cached.get("cacheVersion") != CACHE_SCHEMA_VERSION:
        return False
    if cached.get("notFound"):
        return True
    if not _duration_is_plausible(duration_seconds, cached.get("duration")):
        return False
    return bool(cached.get("syncedLyrics") or cached.get("instrumental"))


def get_lyrics(
    title: str,
    artists: list[str] | None,
    duration_us: int | float | None = None,
    cancel_event: threading.Event | None = None,
    album: str | None = None,
) -> dict | None:
    """Retrieve the best matching lyrics or instrumental status, using the local cache."""
    if not title:
        return None

    artists = list(artists or [])
    duration_seconds = duration_us / 1_000_000 if duration_us else None

    parsed_title, parsed_artists = parse_track_metadata(title, artists)
    primary_key = make_cache_key(
        parsed_title or title,
        parsed_artists or artists,
        duration_seconds=duration_seconds,
    )
    raw_key = make_cache_key(title, artists, duration_seconds=duration_seconds)
    search_pairs = build_search_candidates(title, artists)

    cache_keys: list[str] = []
    for key in [primary_key, raw_key] + [
        make_cache_key(ct, ca, duration_seconds=duration_seconds)
        for ct, ca in search_pairs
    ]:
        if key not in cache_keys:
            cache_keys.append(key)

    fallback_plain: dict | None = None
    for key in cache_keys:
        cached = get_cached(key)
        if _cached_entry_usable(cached, duration_seconds):
            if cached.get("notFound"):
                return None
            return cached
        if (
            cached
            and cached.get("cacheVersion") == CACHE_SCHEMA_VERSION
            and cached.get("plainLyrics")
            and _duration_is_plausible(duration_seconds, cached.get("duration"))
            and fallback_plain is None
        ):
            fallback_plain = cached

    best_synced: dict | None = None
    best_synced_score = -1.0
    best_instrumental: dict | None = None
    best_instrumental_score = -1.0
    best_plain: dict | None = None
    best_plain_score = -1.0
    api_failed = False

    queries_run = 0
    for cand_title, cand_artists in search_pairs:
        if queries_run >= MAX_SEARCH_QUERIES:
            break
        if cancel_event and cancel_event.is_set():
            return fallback_plain

        query_variants: list[dict[str, str]] = []
        if cand_artists:
            query_variants.append({
                "track_name": cand_title,
                "artist_name": cand_artists[0],
            })
        else:
            query_variants.append({"track_name": cand_title})

        # Add broad q= search for the first candidate when structured search has no hits.
        if queries_run == 0:
            q_parts = [cand_title] + (cand_artists[:1] if cand_artists else [])
            query_variants.append({"q": " ".join(q_parts)})

        for params in query_variants:
            if queries_run >= MAX_SEARCH_QUERIES:
                break
            if cancel_event and cancel_event.is_set():
                return fallback_plain

            queries_run += 1
            try:
                candidates = _request_lrclib(params, cancel_event=cancel_event)
            except Exception as error:
                print(f"[Lyrica] LRCLIB search failed: {error}", flush=True)
                api_failed = True
                break

            acceptable = [
                (idx, cand)
                for idx, cand in enumerate(candidates)
                if is_candidate_acceptable(
                    cand,
                    cand_title,
                    cand_artists or parsed_artists,
                    duration_seconds,
                )
            ]
            consensus_indices = _consensus_candidate_ids(
                [cand for _, cand in acceptable]
            )

            for pos_idx, (_, candidate) in enumerate(acceptable):
                score = rank_candidate(
                    candidate,
                    cand_title,
                    cand_artists or parsed_artists,
                    duration_seconds,
                    album=album,
                    in_consensus=pos_idx in consensus_indices,
                )
                synced = candidate.get("syncedLyrics")
                plain = candidate.get("plainLyrics")
                instrumental = bool(candidate.get("instrumental"))

                if synced and score > best_synced_score:
                    best_synced_score = score
                    best_synced = _build_result(candidate, score)
                elif instrumental and not synced and not plain and score > best_instrumental_score:
                    best_instrumental_score = score
                    best_instrumental = _build_result(candidate, score)
                elif plain and not synced and score > best_plain_score:
                    best_plain_score = score
                    best_plain = _build_result(candidate, score)

            if (
                (best_synced and best_synced_score >= 0.85)
                or (best_instrumental and best_instrumental_score >= 0.85)
            ):
                break

        if (
            (best_synced and best_synced_score >= 0.85)
            or (best_instrumental and best_instrumental_score >= 0.85)
        ):
            break
        if api_failed:
            break

    if best_synced:
        save_cached(primary_key, best_synced)
        return best_synced

    if best_instrumental:
        save_cached(
            primary_key,
            best_instrumental,
            ttl_seconds=INSTRUMENTAL_TTL_SECONDS,
        )
        return best_instrumental

    if best_plain:
        save_cached(
            primary_key,
            best_plain,
            ttl_seconds=PLAIN_RETRY_TTL_SECONDS,
        )
        return best_plain

    if fallback_plain:
        return fallback_plain

    if not api_failed and not (cancel_event and cancel_event.is_set()):
        save_cached(
            primary_key,
            {"cacheVersion": CACHE_SCHEMA_VERSION, "notFound": True},
            ttl_seconds=NOT_FOUND_TTL_SECONDS,
        )

    return None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Look up lyrics from LRCLIB.")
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
